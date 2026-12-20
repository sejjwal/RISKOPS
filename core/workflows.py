"""Business workflows for RISKOPS.

Every state change goes through this module so that validation, role checks,
cross-module links and the audit trail stay consistent.
"""
from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any

from core.auth import can, current_user
from core.scoring import (
    DATA_ACCESS_OPTIONS,
    CRITICALITY_OPTIONS,
    RESPONSE_OPTIONS,
    RISK_CATEGORIES,
    RISK_RESPONSES,
    RISK_STATUSES,
    add_days,
    inherent_vendor_risk,
    next_version,
    priority_from_severity,
    rate_risk,
    score_questionnaire,
    severity_from_classification,
    today_iso,
    validate_residual,
    now_ts,
)
from database import db

ACTION_STATUSES = ["Open", "In Progress", "Blocked", "Done", "Closed", "Cancelled"]
CONTROL_STATUSES = ["Implemented", "Partially Implemented", "Not Implemented", "Not Applicable"]
AUDIT_STATUSES = ["Planned", "Fieldwork", "Reporting", "Completed", "Cancelled"]
FINDING_CLASSIFICATIONS = ["Major NC", "Minor NC", "Observation", "OFI"]
SOURCE_TYPES = ["Risk", "Control", "Audit", "Vendor", "Policy", "Manual"]
SOURCE_TYPE_LABEL = {
    "Risk": "Risk", "Control": "Control", "Audit": "Audit finding", "Vendor": "Vendor finding",
    "Policy": "Policy", "Manual": "Manual",
}


def _actor(user: dict[str, Any] | None) -> dict[str, Any]:
    return user or current_user()


def _require(user: dict[str, Any], permission: str, owner: str | None = None) -> None:
    if not can(permission, owner=owner, user=user):
        raise PermissionError(f"{user.get('name', 'This persona')} is not allowed to perform this action.")


def _log(user: dict[str, Any], action: str, entity_type: str, entity_ref: str | None, details: Any = None) -> None:
    db.log_action(action, entity_type, entity_ref, details, user_name=user["name"], role=user["role"])


def _clean(value: Any) -> str:
    return str(value).strip() if value is not None else ""


def _optional(value: Any) -> str | None:
    text = _clean(value)
    return text or None


# ===========================================================================
# RISK MANAGEMENT
# ===========================================================================
def add_risk(data: dict[str, Any], user: dict[str, Any] | None = None) -> str:
    """Create a new risk with computed inherent and residual scores."""
    user = _actor(user)
    _require(user, "manage_risks")
    title = _clean(data.get("title"))
    owner = _clean(data.get("owner"))
    category = _clean(data.get("category"))
    if not title or not owner or not category:
        raise ValueError("Title, category and risk owner are required.")
    if category not in RISK_CATEGORIES:
        raise ValueError("Choose a valid risk category.")
    likelihood, impact = int(data["likelihood"]), int(data["impact"])
    res_l, res_i = int(data["residual_likelihood"]), int(data["residual_impact"])
    validate_residual(likelihood, impact, res_l, res_i)
    inherent_score, inherent_level = rate_risk(likelihood, impact)
    residual_score, residual_level = rate_risk(res_l, res_i)
    response = _clean(data.get("risk_response") or "Mitigate")
    if response not in RISK_RESPONSES:
        raise ValueError("Choose a valid risk response.")
    risk_id = db.next_ref("R", "risks", "risk_id")
    now = now_ts()
    db.execute(
        """INSERT INTO risks
           (risk_id, title, description, category, asset, owner, department, likelihood, impact,
            inherent_score, inherent_level, residual_likelihood, residual_impact, residual_score,
            residual_level, risk_response, treatment_summary, target_date, review_date, status,
            acceptance_status, approved_by, approved_at, created_at, updated_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Not Requested', NULL, NULL, ?, ?)""",
        (
            risk_id, title, _optional(data.get("description")), category, _optional(data.get("asset")), owner,
            _optional(data.get("department")), likelihood, impact, inherent_score, inherent_level, res_l, res_i,
            residual_score, residual_level, response, _optional(data.get("treatment_summary")),
            _optional(data.get("target_date")), _optional(data.get("review_date")), "Open", now, now,
        ),
    )
    _log(user, "Risk created", "Risk", risk_id, {
        "title": title, "inherent": f"{inherent_score} {inherent_level}",
        "residual": f"{residual_score} {residual_level}", "owner": owner,
    })
    return risk_id


def update_risk(risk_id: str, updates: dict[str, Any], user: dict[str, Any] | None = None) -> None:
    """Update an assessment or treatment fields. Approval fields are never edited here."""
    user = _actor(user)
    risk = db.query_one("SELECT * FROM risks WHERE risk_id = ?", (risk_id,))
    if risk is None:
        raise ValueError(f"Risk {risk_id} was not found.")
    if not (can("manage_risks", user=user) or can("edit_own_risk", owner=risk["owner"], user=user)):
        raise PermissionError(f"{user['name']} cannot edit {risk_id}.")
    merged = {**risk, **{k: v for k, v in updates.items() if k in {
        "title", "description", "category", "asset", "owner", "department", "likelihood", "impact",
        "residual_likelihood", "residual_impact", "risk_response", "treatment_summary", "target_date",
        "review_date", "status",
    }}}
    for field in ("title", "owner", "category"):
        if not _clean(merged.get(field)):
            raise ValueError(f"{field.title()} is required.")
    if merged["category"] not in RISK_CATEGORIES:
        raise ValueError("Choose a valid risk category.")
    if merged["status"] not in RISK_STATUSES:
        raise ValueError("Choose a valid risk status.")
    if merged["risk_response"] not in RISK_RESPONSES:
        raise ValueError("Choose a valid risk response.")
    if merged["status"] == "Accepted" and risk["acceptance_status"] != "Approved":
        raise ValueError("A risk can only be Accepted after the CISO approves a risk acceptance request.")
    likelihood, impact = int(merged["likelihood"]), int(merged["impact"])
    res_l, res_i = int(merged["residual_likelihood"]), int(merged["residual_impact"])
    validate_residual(likelihood, impact, res_l, res_i)
    inherent_score, inherent_level = rate_risk(likelihood, impact)
    residual_score, residual_level = rate_risk(res_l, res_i)

    acceptance_status, approved_by, approved_at = risk["acceptance_status"], risk["approved_by"], risk["approved_at"]
    if risk["acceptance_status"] == "Approved" and merged["status"] in ("Open", "In Treatment", "Monitoring"):
        # Reopening an accepted risk clears the old approval.
        acceptance_status, approved_by, approved_at = "Not Requested", None, None

    db.execute(
        """UPDATE risks SET title=?, description=?, category=?, asset=?, owner=?, department=?,
           likelihood=?, impact=?, inherent_score=?, inherent_level=?, residual_likelihood=?, residual_impact=?,
           residual_score=?, residual_level=?, risk_response=?, treatment_summary=?, target_date=?, review_date=?,
           status=?, acceptance_status=?, approved_by=?, approved_at=?, updated_at=? WHERE risk_id=?""",
        (
            _clean(merged["title"]), _optional(merged["description"]), merged["category"], _optional(merged["asset"]),
            _clean(merged["owner"]), _optional(merged["department"]), likelihood, impact, inherent_score,
            inherent_level, res_l, res_i, residual_score, residual_level, merged["risk_response"],
            _optional(merged["treatment_summary"]), _optional(merged["target_date"]), _optional(merged["review_date"]),
            merged["status"], acceptance_status, approved_by, approved_at, now_ts(), risk_id,
        ),
    )
    changed = sorted(k for k in merged if risk.get(k) != merged[k])
    _log(user, "Risk updated", "Risk", risk_id, {
        "changed": changed, "residual": f"{residual_score} {residual_level}", "status": merged["status"],
    })


def request_risk_acceptance(risk_id: str, user: dict[str, Any] | None = None) -> None:
    user = _actor(user)
    risk = db.query_one("SELECT * FROM risks WHERE risk_id = ?", (risk_id,))
    if risk is None:
        raise ValueError(f"Risk {risk_id} was not found.")
    if not (can("manage_risks", user=user) or can("edit_own_risk", owner=risk["owner"], user=user)):
        raise PermissionError(f"{user['name']} cannot request acceptance for {risk_id}.")
    if risk["status"] in ("Accepted", "Closed"):
        raise ValueError("Accepted or closed risks do not need a new acceptance request.")
    if risk["acceptance_status"] == "Pending":
        raise ValueError("A risk acceptance request is already pending CISO decision.")
    if not _clean(risk.get("treatment_summary")):
        raise ValueError("Document the treatment summary before requesting risk acceptance.")
    db.execute(
        "UPDATE risks SET acceptance_status='Pending', approved_by=NULL, approved_at=NULL, updated_at=? WHERE risk_id=?",
        (now_ts(), risk_id),
    )
    _log(user, "Risk acceptance requested", "Risk", risk_id, {
        "residual_score": risk["residual_score"], "residual_level": risk["residual_level"],
    })


def decide_risk_acceptance(risk_id: str, decision: str, note: str, user: dict[str, Any] | None = None) -> None:
    user = _actor(user)
    _require(user, "approve_risk")
    if decision not in ("approve", "reject"):
        raise ValueError("Decision must be approve or reject.")
    if not _clean(note):
        raise ValueError("Record a decision rationale.")
    risk = db.query_one("SELECT * FROM risks WHERE risk_id = ?", (risk_id,))
    if risk is None or risk["acceptance_status"] != "Pending":
        raise ValueError("This risk has no pending acceptance request.")
    now = now_ts()
    if decision == "approve":
        db.execute(
            "UPDATE risks SET acceptance_status='Approved', status='Accepted', approved_by=?, approved_at=?, updated_at=? WHERE risk_id=?",
            (user["name"], now, now, risk_id),
        )
        _log(user, "Risk acceptance approved", "Risk", risk_id, {"residual_score": risk["residual_score"], "note": note})
    else:
        new_status = "In Treatment" if risk["status"] == "Accepted" else risk["status"]
        db.execute(
            "UPDATE risks SET acceptance_status='Rejected', status=?, approved_by=?, approved_at=?, updated_at=? WHERE risk_id=?",
            (new_status, user["name"], now, now, risk_id),
        )
        _log(user, "Risk acceptance rejected", "Risk", risk_id, {"note": note})


# ===========================================================================
# COMPLIANCE CONTROLS AND EVIDENCE
# ===========================================================================
def update_control(control_id: str, data: dict[str, Any], user: dict[str, Any] | None = None) -> None:
    user = _actor(user)
    _require(user, "manage_controls")
    control = db.query_one("SELECT * FROM controls WHERE control_id = ?", (control_id,))
    if control is None:
        raise ValueError(f"Control {control_id} was not found.")
    status = _clean(data.get("status") or control["status"])
    if status not in CONTROL_STATUSES:
        raise ValueError("Choose a valid control status.")
    if control["applicable"] == 0 and status != "Not Applicable":
        raise ValueError("A control marked Not Applicable must keep the Not Applicable status unless applicability is formally changed.")
    if control["applicable"] == 1 and status == "Not Applicable":
        raise ValueError("An applicable control cannot be set to Not Applicable from this screen. Update the Statement of Applicability separately.")
    maturity = int(data.get("maturity", control["maturity"]))
    if not 0 <= maturity <= 5:
        raise ValueError("Maturity must be between 0 and 5.")
    evidence_ref = _optional(data.get("evidence_ref", control["evidence_ref"]))
    if evidence_ref and db.query_one("SELECT 1 FROM evidence WHERE evidence_ref = ?", (evidence_ref,)) is None:
        raise ValueError(f"Evidence {evidence_ref} does not exist.")
    owner = _optional(data.get("owner", control["owner"]))
    gap_notes = _optional(data.get("gap_notes", control["gap_notes"]))
    soa = _optional(data.get("soa_justification", control["soa_justification"])) or ""
    last_tested = _optional(data.get("last_tested", control["last_tested"]))
    if status in ("Partially Implemented", "Not Implemented") and not gap_notes:
        raise ValueError("Describe the gap before saving a partial or unimplemented control.")
    if status == "Implemented" and maturity < 3:
        raise ValueError("An implemented control must have a maturity of at least 3.")
    db.execute(
        """UPDATE controls SET status=?, maturity=?, owner=?, evidence_ref=?, last_tested=?, gap_notes=?,
           soa_justification=?, updated_at=? WHERE control_id=?""",
        (status, maturity, owner, evidence_ref, last_tested, gap_notes, soa, now_ts(), control_id),
    )
    _log(user, "Control updated", "Control", control_id, {
        "old_status": control["status"], "new_status": status, "maturity": maturity, "evidence_ref": evidence_ref,
    })


def add_evidence(
    data: dict[str, Any],
    user: dict[str, Any] | None = None,
    file_bytes: bytes | None = None,
    file_name: str | None = None,
) -> str:
    """Register an evidence item and optionally store the uploaded file with a SHA-256 hash."""
    user = _actor(user)
    _require(user, "manage_evidence")
    title = _clean(data.get("title"))
    collected_by = _clean(data.get("collected_by") or user["name"])
    if not title:
        raise ValueError("Evidence title is required.")
    control_ref = _optional(data.get("control_ref"))
    if control_ref and db.query_one("SELECT 1 FROM controls WHERE control_id = ?", (control_ref,)) is None:
        raise ValueError(f"Control {control_ref} does not exist.")
    collected_date = _clean(data.get("collected_date") or today_iso())
    evidence_ref = db.next_ref("E", "evidence", "evidence_ref")
    stored_path, stored_name, file_hash = None, None, None
    if file_bytes is not None:
        if not file_name:
            raise ValueError("A file name is required when uploading a file.")
        safe_name = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(file_name).name) or "evidence.bin"
        stored_name = f"{evidence_ref}_{safe_name}"
        target = db.get_evidence_dir() / stored_name
        target.write_bytes(file_bytes)
        file_hash = hashlib.sha256(file_bytes).hexdigest()
        try:
            stored_path = str(target.relative_to(db.ROOT))
        except ValueError:
            stored_path = str(target)
    db.execute(
        """INSERT INTO evidence
           (evidence_ref, title, description, control_ref, source, collected_by, collected_date,
            file_name, file_path, file_hash, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            evidence_ref, title, _optional(data.get("description")), control_ref,
            _clean(data.get("source") or "Manual upload"), collected_by, collected_date,
            stored_name, stored_path, file_hash, now_ts(),
        ),
    )
    if control_ref:
        db.execute(
            "UPDATE controls SET evidence_ref=?, last_tested=?, updated_at=? WHERE control_id=?",
            (evidence_ref, collected_date, now_ts(), control_ref),
        )
    _log(user, "Evidence registered", "Evidence", evidence_ref, {
        "title": title, "control_ref": control_ref, "file_name": stored_name,
    })
    return evidence_ref


def create_gap_action(
    control_id: str,
    owner: str,
    priority: str,
    due_date: str,
    note: str = "",
    user: dict[str, Any] | None = None,
) -> str:
    """Create a remediation action for a compliance gap (one open action per control)."""
    user = _actor(user)
    _require(user, "manage_remediation")
    control = db.query_one("SELECT * FROM controls WHERE control_id = ?", (control_id,))
    if control is None:
        raise ValueError(f"Control {control_id} was not found.")
    if control["applicable"] == 0:
        raise ValueError("Not Applicable controls do not need a gap remediation action.")
    existing = db.query_one(
        "SELECT action_ref FROM remediation_actions WHERE source_type='Control' AND source_ref=? AND status NOT IN ('Done','Closed','Cancelled')",
        (control_id,),
    )
    if existing:
        raise ValueError(f"An open remediation action already exists for {control_id} ({existing['action_ref']}).")
    if priority not in ("Critical", "High", "Medium", "Low"):
        raise ValueError("Choose a valid priority.")
    title = f"Close compliance gap for {control_id}: {control['title']}"
    description = _clean(note) or control.get("gap_notes") or "Close the gap recorded in the compliance assessment."
    action_ref = _create_action_unchecked(
        {
            "title": title, "description": description, "source_type": "Control", "source_ref": control_id,
            "owner": owner, "priority": priority, "due_date": due_date, "status": "Open", "progress": 0,
        },
        user=user,
    )
    return action_ref


# ===========================================================================
# VENDOR RISK MANAGEMENT
# ===========================================================================
def create_vendor(data: dict[str, Any], user: dict[str, Any] | None = None) -> str:
    user = _actor(user)
    _require(user, "manage_vendors")
    name = _clean(data.get("name"))
    category = _clean(data.get("category"))
    if not name or not category:
        raise ValueError("Vendor name and category are required.")
    data_access = _clean(data.get("data_access"))
    criticality = _clean(data.get("criticality"))
    if data_access not in DATA_ACCESS_OPTIONS:
        raise ValueError("Choose a valid data access type.")
    if criticality not in CRITICALITY_OPTIONS:
        raise ValueError("Choose a valid criticality.")
    inherent = inherent_vendor_risk(criticality, data_access)
    vendor_id = db.next_ref("V", "vendors", "vendor_id")
    now = now_ts()
    db.execute(
        """INSERT INTO vendors
           (vendor_id, name, category, service_description, data_access, criticality, country, contact_name,
            contact_email, inherent_risk, onboarding_status, acceptance_status, notes, created_at, updated_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Prospect', 'Not Required', ?, ?, ?)""",
        (
            vendor_id, name, category, _optional(data.get("service_description")), data_access, criticality,
            _optional(data.get("country")), _optional(data.get("contact_name")), _optional(data.get("contact_email")),
            inherent, _optional(data.get("notes")), now, now,
        ),
    )
    _log(user, "Vendor created", "Vendor", vendor_id, {"name": name, "inherent_risk": inherent})
    return vendor_id


def save_vendor_assessment(
    vendor_ref: str,
    responses: dict[str, str],
    comments: dict[str, str] | None = None,
    user: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Score and store the security questionnaire, then set the reassessment date."""
    user = _actor(user)
    _require(user, "manage_vendors")
    vendor = db.query_one("SELECT * FROM vendors WHERE vendor_id = ?", (vendor_ref,))
    if vendor is None:
        raise ValueError(f"Vendor {vendor_ref} was not found.")
    if vendor["onboarding_status"] == "Offboarded":
        raise ValueError("An offboarded vendor cannot receive a new security assessment.")
    questions = db.query("SELECT * FROM questionnaire_questions ORDER BY question_id")
    result = score_questionnaire(questions, responses)
    comments = comments or {}
    today = today_iso()
    reassess_days = 180 if result["risk_rating"] in ("High", "Critical") else 365
    reassessment = add_days(reassess_days)
    now = now_ts()

    status = vendor["onboarding_status"]
    if status in ("Prospect", "Rejected"):
        status = "Due Diligence"
    acceptance_status = vendor["acceptance_status"]
    if result["risk_rating"] in ("High", "Critical") and status in ("Prospect", "Due Diligence"):
        if acceptance_status not in ("Pending", "Approved"):
            acceptance_status = "Not Required"

    for question in questions:
        qid = question["question_id"]
        answer = responses.get(qid)
        if answer not in RESPONSE_OPTIONS:
            raise ValueError(f"Answer all questionnaire items. Missing or invalid answer for {qid}.")
        db.execute(
            """INSERT INTO vendor_questionnaires (vendor_ref, question_id, response, comments, assessed_date)
               VALUES (?, ?, ?, ?, ?)
               ON CONFLICT(vendor_ref, question_id) DO UPDATE SET
                   response=excluded.response, comments=excluded.comments, assessed_date=excluded.assessed_date""",
            (vendor_ref, qid, answer, _optional(comments.get(qid)), today),
        )
    db.execute(
        """UPDATE vendors SET security_score=?, risk_score=?, risk_rating=?, assessment_date=?,
           reassessment_date=?, onboarding_status=?, acceptance_status=?, updated_at=? WHERE vendor_id=?""",
        (
            result["security_score"], result["risk_score"], result["risk_rating"], today, reassessment,
            status, acceptance_status, now, vendor_ref,
        ),
    )
    _log(user, "Vendor assessment saved", "Vendor", vendor_ref, {
        "security_score": result["security_score"], "risk_score": result["risk_score"],
        "risk_rating": result["risk_rating"], "reassessment_date": reassessment,
    })
    return {**result, "reassessment_date": reassessment, "onboarding_status": status}


def request_vendor_acceptance(vendor_ref: str, justification: str, user: dict[str, Any] | None = None) -> None:
    user = _actor(user)
    _require(user, "manage_vendors")
    vendor = db.query_one("SELECT * FROM vendors WHERE vendor_id = ?", (vendor_ref,))
    if vendor is None:
        raise ValueError(f"Vendor {vendor_ref} was not found.")
    if not vendor.get("risk_rating"):
        raise ValueError("Complete the security questionnaire before requesting risk acceptance.")
    if vendor["risk_rating"] not in ("High", "Critical"):
        raise ValueError("Risk acceptance is only required for High or Critical residual vendor risk.")
    if vendor["onboarding_status"] == "Offboarded":
        raise ValueError("An offboarded vendor cannot receive a risk acceptance request.")
    if vendor["acceptance_status"] == "Pending":
        raise ValueError("A risk acceptance request for this vendor is already pending CISO decision.")
    if vendor["acceptance_status"] == "Approved" and vendor["onboarding_status"] == "Conditional":
        raise ValueError("This vendor already has an approved risk acceptance and Conditional status.")
    if not _clean(justification):
        raise ValueError("Document the business justification and compensating controls.")
    db.execute(
        "UPDATE vendors SET acceptance_status='Pending', acceptance_justification=?, approved_by=NULL, approved_at=NULL, updated_at=? WHERE vendor_id=?",
        (_clean(justification), now_ts(), vendor_ref),
    )
    _log(user, "Vendor risk acceptance requested", "Vendor", vendor_ref, {
        "risk_rating": vendor["risk_rating"], "risk_score": vendor["risk_score"],
    })


def decide_vendor_acceptance(vendor_ref: str, decision: str, note: str, user: dict[str, Any] | None = None) -> None:
    user = _actor(user)
    _require(user, "approve_vendor")
    if decision not in ("approve", "reject"):
        raise ValueError("Decision must be approve or reject.")
    if not _clean(note):
        raise ValueError("Record a decision rationale.")
    vendor = db.query_one("SELECT * FROM vendors WHERE vendor_id = ?", (vendor_ref,))
    if vendor is None or vendor["acceptance_status"] != "Pending":
        raise ValueError("This vendor has no pending risk acceptance request.")
    now = now_ts()
    if decision == "approve":
        db.execute(
            """UPDATE vendors SET acceptance_status='Approved', onboarding_status='Conditional',
               approved_by=?, approved_at=?, updated_at=? WHERE vendor_id=?""",
            (user["name"], now, now, vendor_ref),
        )
        _log(user, "Vendor risk acceptance approved", "Vendor", vendor_ref, {
            "risk_rating": vendor["risk_rating"], "note": note,
        })
    else:
        db.execute(
            """UPDATE vendors SET acceptance_status='Rejected', onboarding_status='Rejected',
               approved_by=?, approved_at=?, updated_at=? WHERE vendor_id=?""",
            (user["name"], now, now, vendor_ref),
        )
        _log(user, "Vendor risk acceptance rejected", "Vendor", vendor_ref, {"note": note})


def approve_vendor(vendor_ref: str, user: dict[str, Any] | None = None) -> None:
    """Approve a low or medium residual risk vendor after assessment."""
    user = _actor(user)
    _require(user, "manage_vendors")
    vendor = db.query_one("SELECT * FROM vendors WHERE vendor_id = ?", (vendor_ref,))
    if vendor is None:
        raise ValueError(f"Vendor {vendor_ref} was not found.")
    if not vendor.get("risk_rating"):
        raise ValueError("Complete the security questionnaire before approving the vendor.")
    if vendor["risk_rating"] in ("High", "Critical"):
        raise ValueError("High or Critical residual risk needs CISO risk acceptance (conditional approval).")
    if vendor["onboarding_status"] == "Offboarded":
        raise ValueError("An offboarded vendor cannot be approved.")
    db.execute(
        """UPDATE vendors SET onboarding_status='Approved', acceptance_status='Not Required',
           approved_by=?, approved_at=?, updated_at=? WHERE vendor_id=?""",
        (user["name"], now_ts(), now_ts(), vendor_ref),
    )
    _log(user, "Vendor approved", "Vendor", vendor_ref, {"risk_rating": vendor["risk_rating"]})


def reject_vendor(vendor_ref: str, note: str, user: dict[str, Any] | None = None) -> None:
    user = _actor(user)
    _require(user, "manage_vendors")
    vendor = db.query_one("SELECT * FROM vendors WHERE vendor_id = ?", (vendor_ref,))
    if vendor is None:
        raise ValueError(f"Vendor {vendor_ref} was not found.")
    if vendor["onboarding_status"] == "Offboarded":
        raise ValueError("An offboarded vendor cannot be rejected.")
    if not _clean(note):
        raise ValueError("Record a reason for rejecting the vendor.")
    db.execute(
        """UPDATE vendors SET onboarding_status='Rejected', acceptance_status='Not Required',
           acceptance_justification=?, updated_at=? WHERE vendor_id=?""",
        (_clean(note), now_ts(), vendor_ref),
    )
    _log(user, "Vendor rejected", "Vendor", vendor_ref, {"note": note})


def offboard_vendor(vendor_ref: str, note: str, user: dict[str, Any] | None = None) -> None:
    user = _actor(user)
    _require(user, "manage_vendors")
    vendor = db.query_one("SELECT * FROM vendors WHERE vendor_id = ?", (vendor_ref,))
    if vendor is None:
        raise ValueError(f"Vendor {vendor_ref} was not found.")
    if not _clean(note):
        raise ValueError("Record the offboarding evidence or reason.")
    db.execute(
        "UPDATE vendors SET onboarding_status='Offboarded', reassessment_date=NULL, notes=?, updated_at=? WHERE vendor_id=?",
        (_clean(note), now_ts(), vendor_ref),
    )
    _log(user, "Vendor offboarded", "Vendor", vendor_ref, {"note": note})


def add_vendor_finding(data: dict[str, Any], user: dict[str, Any] | None = None) -> tuple[str, str]:
    """Raise a vendor finding and create its linked remediation action."""
    user = _actor(user)
    _require(user, "manage_vendors")
    vendor_ref = _clean(data.get("vendor_ref"))
    title = _clean(data.get("title"))
    severity = _clean(data.get("severity"))
    owner = _clean(data.get("owner"))
    due_date = _clean(data.get("due_date"))
    if not vendor_ref or not title or not owner or not due_date:
        raise ValueError("Vendor, title, owner and due date are required.")
    if severity not in ("Critical", "High", "Medium", "Low"):
        raise ValueError("Choose a valid severity.")
    vendor = db.query_one("SELECT * FROM vendors WHERE vendor_id = ?", (vendor_ref,))
    if vendor is None:
        raise ValueError(f"Vendor {vendor_ref} was not found.")
    if vendor["onboarding_status"] == "Offboarded":
        raise ValueError("New findings cannot be raised against an offboarded vendor.")
    finding_ref = db.next_ref("F", "vendor_findings", "finding_id")
    now = now_ts()
    db.execute(
        """INSERT INTO vendor_findings
           (finding_id, vendor_ref, title, description, recommendation, severity, status, owner, due_date,
            closed_date, created_at, updated_at)
           VALUES (?, ?, ?, ?, ?, ?, 'In Remediation', ?, ?, NULL, ?, ?)""",
        (
            finding_ref, vendor_ref, title, _optional(data.get("description")),
            _optional(data.get("recommendation")), severity, owner, due_date, now, now,
        ),
    )
    action_ref = _create_action_unchecked(
        {
            "title": f"Remediate vendor finding {finding_ref}: {title}",
            "description": _clean(data.get("recommendation")) or _clean(data.get("description")),
            "source_type": "Vendor", "source_ref": finding_ref, "owner": owner,
            "priority": priority_from_severity(severity), "due_date": due_date, "status": "Open", "progress": 0,
        },
        user=user,
    )
    _log(user, "Vendor finding raised", "Vendor finding", finding_ref, {
        "vendor_ref": vendor_ref, "title": title, "severity": severity, "action_ref": action_ref,
    })
    return finding_ref, action_ref


# ===========================================================================
# INTERNAL AUDIT
# ===========================================================================
def create_audit(data: dict[str, Any], user: dict[str, Any] | None = None) -> str:
    user = _actor(user)
    _require(user, "manage_audits")
    title = _clean(data.get("title"))
    scope = _clean(data.get("scope"))
    criteria = _clean(data.get("criteria"))
    lead = _clean(data.get("lead_auditor"))
    planned_start = _clean(data.get("planned_start"))
    planned_end = _clean(data.get("planned_end"))
    if not all([title, scope, criteria, lead, planned_start, planned_end]):
        raise ValueError("Title, scope, criteria, lead auditor, planned start and planned end are required.")
    if planned_end < planned_start:
        raise ValueError("Planned end date cannot be before the planned start date.")
    audit_ref = db.next_ref("AUD", "audits", "audit_ref")
    now = now_ts()
    db.execute(
        """INSERT INTO audits
           (audit_ref, title, scope, criteria, objective, methodology, lead_auditor, auditee,
            planned_start, planned_end, actual_end, status, conclusion, created_at, updated_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, 'Planned', NULL, ?, ?)""",
        (
            audit_ref, title, scope, criteria, _optional(data.get("objective")), _optional(data.get("methodology")),
            lead, _optional(data.get("auditee")), planned_start, planned_end, now, now,
        ),
    )
    _log(user, "Audit planned", "Audit", audit_ref, {"title": title, "planned_start": planned_start, "planned_end": planned_end})
    return audit_ref


def update_audit_status(audit_ref: str, new_status: str, conclusion: str = "", user: dict[str, Any] | None = None) -> None:
    user = _actor(user)
    _require(user, "manage_audits")
    audit = db.query_one("SELECT * FROM audits WHERE audit_ref = ?", (audit_ref,))
    if audit is None:
        raise ValueError(f"Audit {audit_ref} was not found.")
    if new_status not in AUDIT_STATUSES:
        raise ValueError("Choose a valid audit status.")
    if audit["status"] == "Completed" and new_status != "Completed":
        raise ValueError("A completed audit cannot be reopened from this screen.")
    if new_status == "Completed" and not _clean(conclusion or audit.get("conclusion")):
        raise ValueError("Record the audit conclusion before completing the audit.")
    actual_end = audit["actual_end"]
    if new_status == "Completed" and not actual_end:
        actual_end = today_iso()
    db.execute(
        "UPDATE audits SET status=?, conclusion=?, actual_end=?, updated_at=? WHERE audit_ref=?",
        (new_status, _optional(conclusion) or audit["conclusion"], actual_end, now_ts(), audit_ref),
    )
    _log(user, "Audit status changed", "Audit", audit_ref, {"old_status": audit["status"], "new_status": new_status})


def add_audit_finding(
    data: dict[str, Any],
    user: dict[str, Any] | None = None,
    create_action_now: bool = False,
) -> str:
    """Raise an audit finding. Optionally create its first corrective action."""
    user = _actor(user)
    _require(user, "manage_audits")
    audit_ref = _clean(data.get("audit_ref"))
    title = _clean(data.get("title"))
    classification = _clean(data.get("classification"))
    owner = _clean(data.get("owner"))
    due_date = _clean(data.get("due_date"))
    if not all([audit_ref, title, classification, owner, due_date]):
        raise ValueError("Audit, title, classification, owner and due date are required.")
    if classification not in FINDING_CLASSIFICATIONS:
        raise ValueError("Choose a valid finding classification.")
    audit = db.query_one("SELECT * FROM audits WHERE audit_ref = ?", (audit_ref,))
    if audit is None:
        raise ValueError(f"Audit {audit_ref} was not found.")
    if audit["status"] not in ("Fieldwork", "Reporting"):
        raise ValueError("Findings can only be raised while an audit is in Fieldwork or Reporting.")
    severity = severity_from_classification(classification)
    finding_ref = db.next_ref("F", "audit_findings", "finding_ref")
    now = now_ts()
    status = "In Remediation" if create_action_now else "Open"
    db.execute(
        """INSERT INTO audit_findings
           (finding_ref, audit_ref, title, description, criterion_ref, classification, severity, root_cause,
            evidence_ref, status, owner, due_date, closed_date, closure_note, created_at, updated_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, NULL, ?, ?)""",
        (
            finding_ref, audit_ref, title, _optional(data.get("description")), _optional(data.get("criterion_ref")),
            classification, severity, _optional(data.get("root_cause")), _optional(data.get("evidence_ref")),
            status, owner, due_date, now, now,
        ),
    )
    action_ref = None
    if create_action_now:
        action_title = _clean(data.get("action_title")) or f"Remediate audit finding {finding_ref}: {title}"
        action_ref = _create_action_unchecked(
            {
                "title": action_title,
                "description": _clean(data.get("action_description")) or _clean(data.get("description")),
                "source_type": "Audit", "source_ref": finding_ref, "owner": owner,
                "priority": priority_from_severity(severity), "due_date": due_date,
                "status": "Open", "progress": 0,
            },
            user=user,
        )
    _log(user, "Audit finding raised", "Audit finding", finding_ref, {
        "audit_ref": audit_ref, "title": title, "classification": classification, "severity": severity,
        "action_ref": action_ref,
    })
    return finding_ref


def add_corrective_action(finding_ref: str, data: dict[str, Any], user: dict[str, Any] | None = None) -> str:
    """Create a corrective action linked to an audit finding."""
    user = _actor(user)
    if not (can("manage_remediation", user=user) or can("manage_audits", user=user)):
        raise PermissionError(f"{user['name']} cannot create corrective actions.")
    finding = db.query_one("SELECT * FROM audit_findings WHERE finding_ref = ?", (finding_ref,))
    if finding is None:
        raise ValueError(f"Finding {finding_ref} was not found.")
    if finding["status"] == "Closed":
        raise ValueError("A closed finding cannot receive a new corrective action.")
    title = _clean(data.get("title"))
    owner = _clean(data.get("owner") or finding.get("owner"))
    due_date = _clean(data.get("due_date") or finding.get("due_date"))
    if not title or not owner or not due_date:
        raise ValueError("Corrective action title, owner and due date are required.")
    priority = _clean(data.get("priority") or priority_from_severity(finding["severity"]))
    action_ref = _create_action_unchecked(
        {
            "title": title, "description": _clean(data.get("description")),
            "source_type": "Audit", "source_ref": finding_ref, "owner": owner, "priority": priority,
            "due_date": due_date, "status": "Open", "progress": 0,
        },
        user=user,
    )
    if finding["status"] == "Open":
        db.execute("UPDATE audit_findings SET status='In Remediation', updated_at=? WHERE finding_ref=?", (now_ts(), finding_ref))
    _log(user, "Corrective action created", "Audit finding", finding_ref, {"action_ref": action_ref, "title": title})
    return action_ref


def verify_finding_closure(finding_ref: str, closure_note: str, user: dict[str, Any] | None = None) -> None:
    """Auditor verifies remediation evidence and closes the finding and its Done actions."""
    user = _actor(user)
    _require(user, "verify_findings")
    if not _clean(closure_note):
        raise ValueError("Record the verification evidence and closure rationale.")
    finding = db.query_one("SELECT * FROM audit_findings WHERE finding_ref = ?", (finding_ref,))
    if finding is None:
        raise ValueError(f"Finding {finding_ref} was not found.")
    if finding["status"] != "Ready for Verification":
        raise ValueError("Only findings marked Ready for Verification can be closed by the auditor.")
    now = now_ts()
    db.execute(
        "UPDATE audit_findings SET status='Closed', closed_date=?, closure_note=?, updated_at=? WHERE finding_ref=?",
        (today_iso(), _clean(closure_note), now, finding_ref),
    )
    linked = db.query(
        "SELECT action_ref FROM remediation_actions WHERE source_type='Audit' AND source_ref=? AND status='Done'",
        (finding_ref,),
    )
    for action in linked:
        db.execute(
            "UPDATE remediation_actions SET status='Closed', progress=100, updated_at=? WHERE action_ref=?",
            (now, action["action_ref"]),
        )
        db.execute(
            "INSERT INTO remediation_updates (action_ref, note, progress, status, updated_by, created_at) VALUES (?, ?, 100, 'Closed', ?, ?)",
            (action["action_ref"], f"Closed after audit verification of {finding_ref} by {user['name']}.", user["name"], now),
        )
    _log(user, "Finding verified and closed", "Audit finding", finding_ref, {
        "audit_ref": finding["audit_ref"], "note": closure_note, "actions_closed": [a["action_ref"] for a in linked],
    })


# ===========================================================================
# POLICY MANAGEMENT
# ===========================================================================
def _current_policy(policy_ref: str) -> dict[str, Any]:
    policy = db.query_one("SELECT * FROM policies WHERE policy_ref = ? ORDER BY id DESC LIMIT 1", (policy_ref,))
    if policy is None:
        raise ValueError(f"Policy {policy_ref} was not found.")
    return policy


def _snapshot_policy(policy: dict[str, Any]) -> None:
    db.execute(
        """INSERT INTO policy_versions
           (policy_ref, version, title, content, change_summary, status, approved_by, approved_at, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
           ON CONFLICT(policy_ref, version) DO UPDATE SET
               title=excluded.title, content=excluded.content, change_summary=excluded.change_summary,
               status=excluded.status, approved_by=excluded.approved_by, approved_at=excluded.approved_at""",
        (
            policy["policy_ref"], policy["version"], policy["title"], policy["content"], policy["change_summary"],
            policy["status"], policy["approved_by"], policy["approved_at"], now_ts(),
        ),
    )


def create_policy(data: dict[str, Any], user: dict[str, Any] | None = None) -> str:
    user = _actor(user)
    _require(user, "manage_policies")
    title = _clean(data.get("title"))
    category = _clean(data.get("category"))
    owner = _clean(data.get("owner"))
    content = _clean(data.get("content"))
    if not all([title, category, owner, content]):
        raise ValueError("Title, category, owner and policy content are required.")
    policy_ref = db.next_ref("P", "policies", "policy_ref")
    now = now_ts()
    db.execute(
        """INSERT INTO policies
           (policy_ref, title, category, owner, version, status, classification, content, change_summary,
            effective_date, next_review_date, approved_by, approved_at, created_at, updated_at)
           VALUES (?, ?, ?, ?, '1.0', 'Draft', ?, ?, ?, NULL, NULL, NULL, NULL, ?, ?)""",
        (
            policy_ref, title, category, owner, _clean(data.get("classification") or "Internal"), content,
            _clean(data.get("change_summary") or "Initial draft."), now, now,
        ),
    )
    _log(user, "Policy drafted", "Policy", policy_ref, {"title": title, "version": "1.0"})
    return policy_ref


def submit_policy_for_review(policy_ref: str, user: dict[str, Any] | None = None) -> None:
    user = _actor(user)
    _require(user, "manage_policies")
    policy = _current_policy(policy_ref)
    if policy["status"] != "Draft":
        raise ValueError("Only a Draft policy can be submitted for review.")
    if not _clean(policy.get("content")):
        raise ValueError("Policy content is required before review.")
    db.execute("UPDATE policies SET status='In Review', updated_at=? WHERE id=?", (now_ts(), policy["id"]))
    _log(user, "Policy submitted for review", "Policy", policy_ref, {"version": policy["version"]})


def return_policy_to_draft(policy_ref: str, note: str, user: dict[str, Any] | None = None) -> None:
    user = _actor(user)
    _require(user, "approve_policy")
    if not _clean(note):
        raise ValueError("Record why the policy is returned to draft.")
    policy = _current_policy(policy_ref)
    if policy["status"] != "In Review":
        raise ValueError("Only a policy In Review can be returned to draft.")
    db.execute(
        "UPDATE policies SET status='Draft', change_summary=?, updated_at=? WHERE id=?",
        (_clean(note), now_ts(), policy["id"]),
    )
    _log(user, "Policy returned to draft", "Policy", policy_ref, {"version": policy["version"], "note": note})


def approve_policy(policy_ref: str, user: dict[str, Any] | None = None) -> None:
    user = _actor(user)
    _require(user, "approve_policy")
    policy = _current_policy(policy_ref)
    if policy["status"] != "In Review":
        raise ValueError("Only a policy In Review can be approved.")
    now = now_ts()
    effective = today_iso()
    review = add_days(365)
    db.execute(
        """UPDATE policies SET status='Approved', effective_date=?, next_review_date=?, approved_by=?, approved_at=?,
           updated_at=? WHERE id=?""",
        (effective, review, user["name"], now, now, policy["id"]),
    )
    updated = _current_policy(policy_ref)
    _snapshot_policy(updated)
    _log(user, "Policy approved", "Policy", policy_ref, {
        "version": updated["version"], "effective_date": effective, "next_review_date": review,
    })


def new_policy_revision(
    policy_ref: str,
    change_summary: str,
    content: str | None = None,
    user: dict[str, Any] | None = None,
) -> str:
    """Archive the approved version and open a new major draft revision."""
    user = _actor(user)
    _require(user, "manage_policies")
    if not _clean(change_summary):
        raise ValueError("Describe the reason for the new revision.")
    policy = _current_policy(policy_ref)
    if policy["status"] != "Approved":
        raise ValueError("A new revision can only start from an Approved policy.")
    _snapshot_policy(policy)
    new_version = next_version(policy["version"])
    db.execute(
        """UPDATE policies SET version=?, status='Draft', content=?, change_summary=?, effective_date=NULL,
           next_review_date=NULL, approved_by=NULL, approved_at=NULL, updated_at=? WHERE id=?""",
        (new_version, _clean(content) or policy["content"], _clean(change_summary), now_ts(), policy["id"]),
    )
    _log(user, "Policy revision opened", "Policy", policy_ref, {
        "previous_version": policy["version"], "new_version": new_version, "reason": change_summary,
    })
    return new_version


def record_policy_review(policy_ref: str, note: str, user: dict[str, Any] | None = None) -> None:
    """Record a periodic review with no content change and move the review date forward."""
    user = _actor(user)
    _require(user, "manage_policies")
    if not _clean(note):
        raise ValueError("Record the review outcome.")
    policy = _current_policy(policy_ref)
    if policy["status"] != "Approved":
        raise ValueError("Only an Approved policy can receive a periodic review.")
    next_review = add_days(365)
    db.execute(
        "UPDATE policies SET next_review_date=?, change_summary=?, updated_at=? WHERE id=?",
        (next_review, f"Periodic review completed with no content changes: {_clean(note)}", now_ts(), policy["id"]),
    )
    _log(user, "Policy review recorded", "Policy", policy_ref, {
        "version": policy["version"], "next_review_date": next_review, "note": note,
    })


# ===========================================================================
# REMEDIATION TRACKING
# ===========================================================================
def _source_exists(source_type: str, source_ref: str) -> None:
    checks = {
        "Risk": ("risks", "risk_id"),
        "Control": ("controls", "control_id"),
        "Audit": ("audit_findings", "finding_ref"),
        "Vendor": ("vendor_findings", "finding_id"),
        "Policy": ("policies", "policy_ref"),
    }
    if source_type == "Manual":
        return
    if source_type not in checks:
        raise ValueError("Choose a valid source type.")
    table, column = checks[source_type]
    if db.query_one(f"SELECT 1 FROM {table} WHERE {column} = ?", (source_ref,)) is None:
        raise ValueError(f"Source {source_type} {source_ref} does not exist.")


def _create_action_unchecked(data: dict[str, Any], user: dict[str, Any] | None = None) -> str:
    """Insert an action after the calling workflow has checked permission."""
    user = _actor(user)
    title = _clean(data.get("title"))
    owner = _clean(data.get("owner"))
    source_type = _clean(data.get("source_type") or "Manual")
    source_ref = _clean(data.get("source_ref") or "Manual")
    due_date = _clean(data.get("due_date"))
    priority = _clean(data.get("priority") or "Medium")
    status = _clean(data.get("status") or "Open")
    if not title or not owner or not due_date:
        raise ValueError("Title, owner and due date are required.")
    if source_type not in SOURCE_TYPES:
        raise ValueError("Choose a valid source type.")
    if source_type != "Manual" and not source_ref:
        raise ValueError("Enter the source record reference.")
    _source_exists(source_type, source_ref)
    if priority not in ("Critical", "High", "Medium", "Low"):
        raise ValueError("Choose a valid priority.")
    if status not in ("Open", "In Progress", "Blocked"):
        raise ValueError("A new action must start as Open, In Progress or Blocked.")
    progress = int(data.get("progress") or 0)
    if status == "Open":
        progress = 0
    if not 0 <= progress <= 99:
        raise ValueError("Progress for an open action must be between 0 and 99.")
    action_ref = db.next_ref("A", "remediation_actions", "action_ref")
    now = now_ts()
    db.execute(
        """INSERT INTO remediation_actions
           (action_ref, title, description, source_type, source_ref, owner, priority, due_date, status,
            progress, completion_evidence, created_at, updated_at, completed_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, ?, ?, NULL)""",
        (
            action_ref, title, _optional(data.get("description")), source_type, source_ref, owner, priority,
            due_date, status, progress, now, now,
        ),
    )
    db.execute(
        "INSERT INTO remediation_updates (action_ref, note, progress, status, updated_by, created_at) VALUES (?, ?, ?, ?, ?, ?)",
        (action_ref, "Action created.", progress, status, user["name"], now),
    )
    _log(user, "Remediation action created", "Remediation", action_ref, {
        "source": f"{source_type} {source_ref}", "owner": owner, "priority": priority, "due_date": due_date,
    })
    return action_ref


def create_action(data: dict[str, Any], user: dict[str, Any] | None = None) -> str:
    """Create a remediation action. GRC, the CISO and other action creators need manage_remediation."""
    user = _actor(user)
    _require(user, "manage_remediation")
    return _create_action_unchecked(data, user)


def _sync_source_on_done(action: dict[str, Any]) -> str | None:
    """Propagate completion to the linked source record. Returns a short note."""
    today = today_iso()
    now = now_ts()
    source_type, source_ref = action["source_type"], action["source_ref"]
    if source_type == "Vendor":
        finding = db.query_one("SELECT * FROM vendor_findings WHERE finding_id = ?", (source_ref,))
        if finding and finding["status"] != "Closed":
            db.execute(
                "UPDATE vendor_findings SET status='Closed', closed_date=?, updated_at=? WHERE finding_id=?",
                (today, now, source_ref),
            )
            return f"Vendor finding {source_ref} closed."
    elif source_type == "Audit":
        finding = db.query_one("SELECT * FROM audit_findings WHERE finding_ref = ?", (source_ref,))
        if finding and finding["status"] in ("Open", "In Remediation"):
            db.execute(
                "UPDATE audit_findings SET status='Ready for Verification', updated_at=? WHERE finding_ref=?",
                (now, source_ref),
            )
            return f"Audit finding {source_ref} is Ready for Verification."
    return None


def _revert_source_on_reopen(action: dict[str, Any]) -> str | None:
    """Move an auto-advanced source record back when a Done action is reopened."""
    now = now_ts()
    if action["source_type"] == "Audit":
        finding = db.query_one("SELECT * FROM audit_findings WHERE finding_ref = ?", (action["source_ref"],))
        if finding and finding["status"] == "Ready for Verification":
            db.execute(
                "UPDATE audit_findings SET status='In Remediation', updated_at=? WHERE finding_ref=?",
                (now, action["source_ref"]),
            )
            return f"Audit finding {action['source_ref']} returned to In Remediation."
    elif action["source_type"] == "Vendor":
        finding = db.query_one("SELECT * FROM vendor_findings WHERE finding_id = ?", (action["source_ref"],))
        if finding and finding["status"] == "Closed":
            db.execute(
                "UPDATE vendor_findings SET status='In Remediation', closed_date=NULL, updated_at=? WHERE finding_id=?",
                (now, action["source_ref"]),
            )
            return f"Vendor finding {action['source_ref']} reopened as In Remediation."
    return None


def update_action(
    action_ref: str,
    status: str,
    progress: int,
    note: str,
    evidence: str = "",
    user: dict[str, Any] | None = None,
) -> str | None:
    """Update progress, status and closure evidence for an action."""
    user = _actor(user)
    action = db.query_one("SELECT * FROM remediation_actions WHERE action_ref = ?", (action_ref,))
    if action is None:
        raise ValueError(f"Action {action_ref} was not found.")
    if not (can("manage_remediation", user=user) or can("update_own_actions", owner=action["owner"], user=user)):
        raise PermissionError(f"{user['name']} cannot update {action_ref}. Only the action owner, GRC or the CISO can update it.")
    if action["status"] == "Closed":
        raise ValueError("Closed actions are locked. Audit-verified closures cannot be edited.")
    if status not in ACTION_STATUSES:
        raise ValueError("Choose a valid action status.")
    if status == "Closed":
        raise ValueError("An action becomes Closed only after audit verification or seed history. Use Done to submit completion evidence.")
    progress = int(progress)
    if not 0 <= progress <= 100:
        raise ValueError("Progress must be between 0 and 100.")
    note = _clean(note)
    evidence_text = _clean(evidence) or _clean(action.get("completion_evidence"))
    if status == "Blocked" and not note:
        raise ValueError("A note is required when an action is Blocked.")
    if status == "Done":
        if progress != 100:
            raise ValueError("Progress must be 100% when an action is marked Done.")
        if not evidence_text:
            raise ValueError("Record completion evidence before marking an action Done.")
    elif progress == 100:
        raise ValueError("Choose Done when progress reaches 100%.")
    if progress < 100 and status != "Done":
        note = note or f"Status set to {status} ({progress}%)."

    now = now_ts()
    completed_at = action["completed_at"]
    synced_note = None
    if status == "Done":
        completed_at = completed_at or today_iso()
        synced_note = _sync_source_on_done(action)
    elif status in ("Open", "In Progress", "Blocked"):
        completed_at = None
        if action["status"] == "Done":
            synced_note = _revert_source_on_reopen(action)

    db.execute(
        """UPDATE remediation_actions SET status=?, progress=?, completion_evidence=?, updated_at=?, completed_at=?
           WHERE action_ref=?""",
        (status, progress, _optional(evidence_text), now, completed_at, action_ref),
    )
    update_note = note or f"Status set to {status} ({progress}%)."
    if synced_note:
        update_note = f"{update_note} {synced_note}".strip()
        _log(user, "Source record updated", "Remediation", action_ref, {"sync": synced_note})
    db.execute(
        "INSERT INTO remediation_updates (action_ref, note, progress, status, updated_by, created_at) VALUES (?, ?, ?, ?, ?, ?)",
        (action_ref, update_note, progress, status, user["name"], now),
    )
    _log(user, "Remediation action updated", "Remediation", action_ref, {
        "old_status": action["status"], "new_status": status, "progress": progress, "sync": synced_note,
    })
    return synced_note
