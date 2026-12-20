"""Integration tests for RISKOPS workflows, cross-module links and the audit trail."""
from __future__ import annotations

import hashlib

import pytest

from core import workflows as wf
from core.metrics import get_metrics
from core.scoring import add_days, policy_review_state, today_iso
from database import db


def _all_yes() -> dict[str, str]:
    return {q["question_id"]: "Yes" for q in db.query("SELECT question_id FROM questionnaire_questions ORDER BY question_id")}


# ===========================================================================
# Seed and dashboard metrics
# ===========================================================================
def test_seed_baseline_counts(users):
    assert db.scalar("SELECT COUNT(*) FROM risks") == 16
    assert db.scalar("SELECT COUNT(*) FROM controls") == 93
    assert db.scalar("SELECT COUNT(*) FROM evidence") == 73
    assert db.scalar("SELECT COUNT(*) FROM vendors") == 11
    assert db.scalar("SELECT COUNT(*) FROM vendor_findings") == 6
    assert db.scalar("SELECT COUNT(*) FROM policies") == 10
    assert db.scalar("SELECT COUNT(*) FROM audits") == 4
    assert db.scalar("SELECT COUNT(*) FROM audit_findings") == 11
    assert db.scalar("SELECT COUNT(*) FROM remediation_actions") == 31
    assert db.scalar("SELECT COUNT(*) FROM policy_versions") == 8
    statuses = {r["status"]: r["n"] for r in db.query("SELECT status, COUNT(*) AS n FROM controls GROUP BY status")}
    assert statuses == {"Implemented": 51, "Partially Implemented": 31, "Not Implemented": 4, "Not Applicable": 7}
    assert db.scalar("SELECT COUNT(*) FROM risks WHERE risk_id='R-001' AND inherent_score=25") == 1
    assert db.scalar("SELECT COUNT(*) FROM risks WHERE risk_id='R-002' AND inherent_score=16") == 1
    assert db.scalar("SELECT COUNT(*) FROM risks WHERE risk_id='R-003' AND inherent_score=20") == 1
    assert db.scalar("SELECT COUNT(*) FROM risks WHERE risk_id='R-004' AND inherent_score=12") == 1
    pending_vendors = db.query("SELECT vendor_id FROM vendors WHERE acceptance_status='Pending' ORDER BY vendor_id")
    assert [v["vendor_id"] for v in pending_vendors] == ["V-004", "V-008"]
    assert db.query_one("SELECT status FROM audit_findings WHERE finding_ref='F-108'")["status"] == "Ready for Verification"
    assert db.query_one("SELECT status FROM audit_findings WHERE finding_ref='F-100'")["status"] == "Closed"
    assert db.query_one("SELECT acceptance_status FROM risks WHERE risk_id='R-009'")["acceptance_status"] == "Pending"


def test_dashboard_metrics_are_consistent(users):
    m = get_metrics()
    assert m["total_risks"] == 16
    assert m["residual_critical_high"] == 4
    assert m["outside_appetite"] == 4
    assert m["applicable_controls"] == 86
    assert m["implemented"] == 51
    assert m["partial"] == 31
    assert m["not_implemented"] == 4
    assert m["compliance_coverage"] == 59.3
    assert m["implemented_with_evidence"] == 43
    assert m["evidence_coverage"] == 84.3
    assert len(m["evidence_gap_list"]) == 8
    assert len(m["control_gap_list"]) == 35
    assert m["open_findings"] == 10
    assert m["major_open_findings"] == 3
    assert m["overdue_findings"] == 3
    assert m["overdue_actions"] == 6
    assert m["open_actions"] == 27
    assert m["completed_actions"] == 4
    assert len(m["pending_vendor_acceptance"]) == 2
    assert len(m["pending_risk_acceptance"]) == 1
    assert m["high_risk_vendor_count"] == 2
    assert len(m["overdue_policy_reviews"]) == 1
    assert len(m["due_soon_policy_reviews"]) == 1
    assert m["posture"]["label"] == "Needs Improvement"
    assert 50 <= m["posture"]["score"] < 70


# ===========================================================================
# Risks
# ===========================================================================
def _new_risk_data(**overrides):
    data = {
        "title": "Exposed API key in public repository", "description": "A production API key could be misused.",
        "category": "Cloud Security", "asset": "Payment gateway integration", "owner": "Neha Kapoor",
        "department": "IT Operations", "likelihood": 4, "impact": 4, "residual_likelihood": 2, "residual_impact": 3,
        "risk_response": "Mitigate", "treatment_summary": "Move the key to the secrets manager and rotate it.",
        "target_date": add_days(30), "review_date": add_days(90),
    }
    data.update(overrides)
    return data


def test_add_risk_scores_and_permissions(users):
    with pytest.raises(PermissionError):
        wf.add_risk(_new_risk_data(), user=users["auditor"])
    with pytest.raises(PermissionError):
        wf.add_risk(_new_risk_data(), user=users["owner"])
    new_id = wf.add_risk(_new_risk_data(), user=users["analyst"])
    assert new_id == "R-017"
    row = db.query_one("SELECT * FROM risks WHERE risk_id=?", (new_id,))
    assert row["inherent_score"] == 16 and row["inherent_level"] == "Critical"
    assert row["residual_score"] == 6 and row["residual_level"] == "Medium"
    assert row["status"] == "Open" and row["acceptance_status"] == "Not Requested"
    with pytest.raises(ValueError, match="Residual score"):
        wf.add_risk(_new_risk_data(likelihood=2, impact=2, residual_likelihood=4, residual_impact=4), user=users["analyst"])
    with pytest.raises(ValueError):
        wf.add_risk(_new_risk_data(category="Not a category"), user=users["analyst"])
    with pytest.raises(ValueError):
        wf.add_risk(_new_risk_data(title=""), user=users["analyst"])
    log = db.query_one("SELECT * FROM audit_log WHERE action='Risk created' ORDER BY id DESC LIMIT 1")
    assert log["entity_ref"] == new_id and log["user_name"] == "Aarav Mehta"


def test_update_risk_owner_scope_and_rules(users):
    # Neha owns R-003 and can edit it as Risk Owner.
    wf.update_risk("R-003", {"residual_likelihood": 3, "residual_impact": 3, "status": "In Treatment"}, user=users["owner"])
    assert db.query_one("SELECT residual_score FROM risks WHERE risk_id='R-003'")["residual_score"] == 9
    # Neha does not own R-002 (Zoya does), and auditors cannot edit risks.
    with pytest.raises(PermissionError):
        wf.update_risk("R-002", {"title": "Changed by wrong owner"}, user=users["owner"])
    with pytest.raises(PermissionError):
        wf.update_risk("R-003", {"title": "Changed by auditor"}, user=users["auditor"])
    # A risk cannot be marked Accepted without CISO approval.
    with pytest.raises(ValueError, match="Accepted"):
        wf.update_risk("R-003", {"status": "Accepted"}, user=users["analyst"])
    # Residual cannot exceed inherent.
    with pytest.raises(ValueError, match="Residual score"):
        wf.update_risk("R-003", {"residual_likelihood": 5, "residual_impact": 5}, user=users["analyst"])


def test_risk_acceptance_workflow(users):
    with pytest.raises(ValueError, match="treatment summary"):
        new_id = wf.add_risk(_new_risk_data(treatment_summary=""), user=users["analyst"])
        wf.request_risk_acceptance(new_id, user=users["analyst"])
    wf.request_risk_acceptance("R-001", user=users["analyst"])
    assert db.query_one("SELECT acceptance_status FROM risks WHERE risk_id='R-001'")["acceptance_status"] == "Pending"
    with pytest.raises(PermissionError):
        wf.decide_risk_acceptance("R-001", "approve", "Analyst cannot approve", user=users["analyst"])
    with pytest.raises(ValueError, match="rationale"):
        wf.decide_risk_acceptance("R-001", "approve", "", user=users["ciso"])
    outside_before = get_metrics()["outside_appetite"]
    wf.decide_risk_acceptance("R-001", "approve", "Compensating controls accepted for 90 days.", user=users["ciso"])
    row = db.query_one("SELECT * FROM risks WHERE risk_id='R-001'")
    assert row["status"] == "Accepted" and row["acceptance_status"] == "Approved"
    assert row["approved_by"] == "Priya Raman" and row["approved_at"]
    assert get_metrics()["outside_appetite"] == outside_before - 1
    # Reopening for treatment clears the old approval.
    wf.update_risk("R-001", {"status": "In Treatment"}, user=users["analyst"])
    row = db.query_one("SELECT * FROM risks WHERE risk_id='R-001'")
    assert row["acceptance_status"] == "Not Requested" and row["approved_by"] is None
    # Rejecting the seeded pending risk acceptance returns it to treatment.
    wf.decide_risk_acceptance("R-009", "reject", "Not enough compensating controls.", user=users["ciso"])
    assert db.query_one("SELECT acceptance_status FROM risks WHERE risk_id='R-009'")["acceptance_status"] == "Rejected"


# ===========================================================================
# Vendors
# ===========================================================================
def test_vendor_assessment_scoring_approval_and_reassessment(users):
    result = wf.save_vendor_assessment("V-006", _all_yes(), {}, user=users["analyst"])
    assert result["security_score"] == 100.0 and result["risk_score"] == 0.0 and result["risk_rating"] == "Low"
    assert result["onboarding_status"] == "Due Diligence"
    assert result["reassessment_date"] == add_days(365)
    row = db.query_one("SELECT * FROM vendors WHERE vendor_id='V-006'")
    assert row["assessment_date"] == today_iso()
    assert db.scalar("SELECT COUNT(*) FROM vendor_questionnaires WHERE vendor_ref='V-006'") == 16
    wf.approve_vendor("V-006", user=users["analyst"])
    assert db.query_one("SELECT onboarding_status FROM vendors WHERE vendor_id='V-006'")["onboarding_status"] == "Approved"
    with pytest.raises(PermissionError):
        wf.save_vendor_assessment("V-006", _all_yes(), {}, user=users["auditor"])

    # High/Critical residual risk needs CISO acceptance and uses a 180-day reassessment.
    all_no = {qid: "No" for qid in _all_yes()}
    high = wf.save_vendor_assessment("V-011", all_no, {}, user=users["analyst"])
    assert high["risk_rating"] == "Critical" and high["risk_score"] == 100.0
    assert high["reassessment_date"] == add_days(180)
    with pytest.raises(ValueError, match="CISO risk acceptance"):
        wf.approve_vendor("V-011", user=users["analyst"])
    with pytest.raises(ValueError, match="justification"):
        wf.request_vendor_acceptance("V-011", "", user=users["analyst"])
    wf.request_vendor_acceptance("V-011", "Pilot only with no customer data and SSO enforced.", user=users["analyst"])
    with pytest.raises(PermissionError):
        wf.decide_vendor_acceptance("V-011", "approve", "Analyst cannot approve", user=users["analyst"])
    wf.decide_vendor_acceptance("V-011", "approve", "Time-bound acceptance for the pilot.", user=users["ciso"])
    row = db.query_one("SELECT * FROM vendors WHERE vendor_id='V-011'")
    assert row["onboarding_status"] == "Conditional" and row["acceptance_status"] == "Approved"
    assert row["approved_by"] == "Priya Raman"
    # Rejecting the seeded V-004 request moves it to Rejected; it can be re-requested later.
    wf.decide_vendor_acceptance("V-004", "reject", "MFA gap is not acceptable.", user=users["ciso"])
    assert db.query_one("SELECT onboarding_status FROM vendors WHERE vendor_id='V-004'")["onboarding_status"] == "Rejected"
    wf.request_vendor_acceptance("V-004", "Vendor committed to MFA by month end; SSO enforced.", user=users["analyst"])
    assert db.query_one("SELECT acceptance_status FROM vendors WHERE vendor_id='V-004'")["acceptance_status"] == "Pending"
    with pytest.raises(ValueError, match="already pending"):
        wf.request_vendor_acceptance("V-004", "Duplicate request", user=users["analyst"])


def test_vendor_creation_and_finding_action_integration(users):
    vendor_id = wf.create_vendor({
        "name": "Test Vendor Pvt. Ltd.", "category": "Analytics", "service_description": "Test analytics",
        "data_access": "Customer PII", "criticality": "High", "country": "India",
    }, user=users["analyst"])
    assert vendor_id == "V-012"
    vendor = db.query_one("SELECT * FROM vendors WHERE vendor_id=?", (vendor_id,))
    assert vendor["inherent_risk"] == "High" and vendor["onboarding_status"] == "Prospect"
    with pytest.raises(PermissionError):
        wf.create_vendor({"name": "X", "category": "Y", "data_access": "None", "criticality": "Low"}, user=users["auditor"])

    finding_ref, action_ref = wf.add_vendor_finding({
        "vendor_ref": vendor_id, "title": "No incident response plan evidence", "description": "Plan not provided.",
        "recommendation": "Provide the tested IR plan.", "severity": "High", "owner": "Zoya Khan", "due_date": add_days(10),
    }, user=users["analyst"])
    assert finding_ref == "F-007" and action_ref == "A-032"
    finding = db.query_one("SELECT * FROM vendor_findings WHERE finding_id=?", (finding_ref,))
    assert finding["status"] == "In Remediation"
    action = db.query_one("SELECT * FROM remediation_actions WHERE action_ref=?", (action_ref,))
    assert action["source_type"] == "Vendor" and action["source_ref"] == finding_ref and action["priority"] == "High"

    with pytest.raises(ValueError, match="completion evidence"):
        wf.update_action(action_ref, "Done", 100, "Finished", "", user=users["analyst"])
    synced = wf.update_action(action_ref, "Done", 100, "Vendor provided the plan", "IR plan and test report filed as evidence", user=users["analyst"])
    assert synced and finding_ref in synced
    finding = db.query_one("SELECT * FROM vendor_findings WHERE finding_id=?", (finding_ref,))
    assert finding["status"] == "Closed" and finding["closed_date"] == today_iso()
    action = db.query_one("SELECT * FROM remediation_actions WHERE action_ref=?", (action_ref,))
    assert action["status"] == "Done" and action["progress"] == 100 and action["completed_at"] == today_iso()


# ===========================================================================
# Controls, evidence and gaps
# ===========================================================================
def test_control_update_validation_and_permissions(users):
    with pytest.raises(PermissionError):
        wf.update_control("A.8.16", {"status": "Implemented", "maturity": 4}, user=users["auditor"])
    with pytest.raises(ValueError, match="maturity of at least 3"):
        wf.update_control("A.8.16", {"status": "Implemented", "maturity": 2, "gap_notes": ""}, user=users["analyst"])
    with pytest.raises(ValueError, match="Describe the gap"):
        wf.update_control("A.8.16", {"status": "Partially Implemented", "maturity": 3, "gap_notes": ""}, user=users["analyst"])
    wf.update_control("A.8.16", {
        "status": "Partially Implemented", "maturity": 3, "gap_notes": "SIEM pilot covers identity alerts only.",
        "owner": "Vikram Desai", "evidence_ref": None,
    }, user=users["analyst"])
    row = db.query_one("SELECT * FROM controls WHERE control_id='A.8.16'")
    assert row["status"] == "Partially Implemented" and row["maturity"] == 3
    with pytest.raises(ValueError, match="Not Applicable"):
        wf.update_control("A.7.6", {"status": "Implemented", "maturity": 4}, user=users["analyst"])


def test_evidence_upload_hash_and_control_link(users):
    ref = wf.add_evidence(
        {"title": "NTP configuration export", "control_ref": "A.8.17", "collected_by": "Aarav Mehta",
         "collected_date": today_iso(), "description": "Export showing clock synchronisation."},
        user=users["analyst"], file_bytes=b"hello evidence", file_name="../my file.txt",
    )
    assert ref == "E-074"
    evidence = db.query_one("SELECT * FROM evidence WHERE evidence_ref='E-074'")
    assert evidence["file_name"] == "E-074_my_file.txt"
    assert evidence["file_hash"] == hashlib.sha256(b"hello evidence").hexdigest()
    stored = db.get_evidence_dir() / evidence["file_name"]
    assert stored.exists() and stored.read_bytes() == b"hello evidence"
    control = db.query_one("SELECT * FROM controls WHERE control_id='A.8.17'")
    assert control["evidence_ref"] == "E-074" and control["last_tested"] == today_iso()
    with pytest.raises(PermissionError):
        wf.add_evidence({"title": "No permission"}, user=users["auditor"])
    with pytest.raises(ValueError, match="does not exist"):
        wf.add_evidence({"title": "Bad link", "control_ref": "A.99.99"}, user=users["analyst"])


def test_gap_action_creation_and_duplicate_rule(users):
    action_ref = wf.create_gap_action("A.8.12", "Neha Kapoor", "High", add_days(20), "Deploy DLP for email and cloud.", user=users["analyst"])
    assert action_ref == "A-032"
    action = db.query_one("SELECT * FROM remediation_actions WHERE action_ref=?", (action_ref,))
    assert action["source_type"] == "Control" and action["source_ref"] == "A.8.12"
    assert "Close compliance gap for A.8.12" in action["title"]
    with pytest.raises(ValueError, match="already exists"):
        wf.create_gap_action("A.8.12", "Neha Kapoor", "High", add_days(20), user=users["analyst"])
    with pytest.raises(ValueError, match="already exists"):
        wf.create_gap_action("A.8.16", "Vikram Desai", "High", add_days(20), user=users["analyst"])
    with pytest.raises(ValueError, match="Not Applicable"):
        wf.create_gap_action("A.7.6", "Meera Shah", "Low", add_days(20), user=users["analyst"])
    with pytest.raises(PermissionError):
        wf.create_gap_action("A.8.11", "Arjun Rao", "High", add_days(20), user=users["auditor"])


# ===========================================================================
# Internal audit
# ===========================================================================
def test_audit_lifecycle_finding_verification_and_action_closure(users):
    audit_ref = wf.create_audit({
        "title": "Data Retention Audit", "scope": "Customer records in production and backups.",
        "criteria": "Privacy policy and ISO/IEC 27001:2022 A.8.10.", "objective": "Confirm retention limits are enforced.",
        "methodology": "Sample testing and configuration review.", "lead_auditor": "Rohan Iyer",
        "auditee": "Ishaan Verma", "planned_start": add_days(7), "planned_end": add_days(21),
    }, user=users["auditor"])
    assert audit_ref == "AUD-005"
    with pytest.raises(PermissionError):
        wf.create_audit({"title": "x", "scope": "x", "criteria": "x", "lead_auditor": "Rohan Iyer",
                         "planned_start": add_days(1), "planned_end": add_days(2)}, user=users["analyst"])
    with pytest.raises(ValueError, match="Planned end"):
        wf.create_audit({"title": "x", "scope": "x", "criteria": "x", "lead_auditor": "Rohan Iyer",
                         "planned_start": add_days(5), "planned_end": add_days(1)}, user=users["auditor"])
    finding_data = {
        "audit_ref": audit_ref, "title": "Expired customer records retained beyond policy", "description": "Sample found records older than the retention period.",
        "criterion_ref": "A.8.10", "classification": "Minor NC", "root_cause": "Retention rule not configured for archived accounts.",
        "evidence_ref": "Sample of 25 accounts; retention configuration export.", "owner": "Neha Kapoor", "due_date": add_days(14),
    }
    with pytest.raises(ValueError, match="Fieldwork or Reporting"):
        wf.add_audit_finding(finding_data, user=users["auditor"])
    with pytest.raises(ValueError, match="conclusion"):
        wf.update_audit_status(audit_ref, "Completed", "", user=users["auditor"])
    wf.update_audit_status(audit_ref, "Fieldwork", "", user=users["auditor"])
    finding_ref = wf.add_audit_finding(finding_data, user=users["auditor"], create_action_now=True)
    assert finding_ref == "F-111"
    finding = db.query_one("SELECT * FROM audit_findings WHERE finding_ref=?", (finding_ref,))
    assert finding["status"] == "In Remediation" and finding["severity"] == "High" and finding["classification"] == "Minor NC"
    actions = db.query("SELECT * FROM remediation_actions WHERE source_type='Audit' AND source_ref=?", (finding_ref,))
    assert len(actions) == 1
    action_ref = actions[0]["action_ref"]
    assert action_ref == "A-032" and actions[0]["priority"] == "High"

    # A second corrective action can be added while the finding is open.
    second_action = wf.add_corrective_action(finding_ref, {"title": "Configure automated retention deletion", "description": "Automate deletion for archived accounts."}, user=users["auditor"])
    assert second_action == "A-033"

    with pytest.raises(ValueError, match="Choose Done"):
        wf.update_action(action_ref, "In Progress", 100, "Finished", "Evidence attached", user=users["analyst"])
    synced = wf.update_action(action_ref, "Done", 100, "Reviewed 25 accounts", "Retention configuration export and deletion log attached", user=users["analyst"])
    assert synced and finding_ref in synced
    assert db.query_one("SELECT status FROM audit_findings WHERE finding_ref=?", (finding_ref,))["status"] == "Ready for Verification"

    with pytest.raises(PermissionError):
        wf.verify_finding_closure(finding_ref, "Verified by GRC", user=users["analyst"])
    with pytest.raises(ValueError, match="rationale"):
        wf.verify_finding_closure(finding_ref, "", user=users["auditor"])
    wf.verify_finding_closure(finding_ref, "Verified the deletion log and configuration export; control now operates.", user=users["auditor"])
    finding = db.query_one("SELECT * FROM audit_findings WHERE finding_ref=?", (finding_ref,))
    assert finding["status"] == "Closed" and finding["closed_date"] == today_iso() and finding["closure_note"]
    assert db.query_one("SELECT status FROM remediation_actions WHERE action_ref=?", (action_ref,))["status"] == "Closed"
    with pytest.raises(ValueError, match="locked"):
        wf.update_action(action_ref, "In Progress", 50, "Reopening not allowed", user=users["analyst"])
    # The second action is still open and can continue.
    assert db.query_one("SELECT status FROM remediation_actions WHERE action_ref=?", (second_action,))["status"] == "Open"

    wf.update_audit_status(audit_ref, "Completed", "Limited assurance: one minor nonconformity raised and tracked to closure.", user=users["auditor"])
    audit = db.query_one("SELECT * FROM audits WHERE audit_ref=?", (audit_ref,))
    assert audit["status"] == "Completed" and audit["actual_end"] == today_iso()
    with pytest.raises(PermissionError):
        wf.update_audit_status(audit_ref, "Reporting", "Reopen", user=users["analyst"])


# ===========================================================================
# Policies
# ===========================================================================
def test_policy_lifecycle_versioning_and_review(users):
    policy_ref = wf.create_policy({
        "title": "Clean Desk Policy", "category": "Security", "owner": "Meera Shah", "classification": "Internal",
        "change_summary": "Initial draft.", "content": "## 1. Purpose\nKeep sensitive information secure when desks are unattended.",
    }, user=users["analyst"])
    assert policy_ref == "P-011"
    assert db.query_one("SELECT * FROM policies WHERE policy_ref='P-011'")["status"] == "Draft"
    with pytest.raises(ValueError, match="In Review"):
        wf.approve_policy(policy_ref, user=users["ciso"])
    wf.submit_policy_for_review(policy_ref, user=users["analyst"])
    assert db.query_one("SELECT status FROM policies WHERE policy_ref='P-011'")["status"] == "In Review"
    with pytest.raises(PermissionError):
        wf.approve_policy(policy_ref, user=users["analyst"])
    wf.approve_policy(policy_ref, user=users["ciso"])
    approved = db.query_one("SELECT * FROM policies WHERE policy_ref='P-011'")
    assert approved["status"] == "Approved" and approved["effective_date"] == today_iso()
    assert approved["next_review_date"] == add_days(365) and approved["approved_by"] == "Priya Raman"
    versions = db.query("SELECT * FROM policy_versions WHERE policy_ref='P-011' ORDER BY id")
    assert [(v["version"], v["status"]) for v in versions] == [("1.0", "Approved")]

    # New revision archives v1.0 and opens v2.0 as a draft.
    with pytest.raises(ValueError, match="reason"):
        wf.new_policy_revision(policy_ref, "", user=users["analyst"])
    new_version = wf.new_policy_revision(policy_ref, "Add clear screen requirements.", "## 1. Purpose\nUpdated content.", user=users["analyst"])
    assert new_version == "2.0"
    current = db.query_one("SELECT * FROM policies WHERE policy_ref='P-011'")
    assert current["status"] == "Draft" and current["version"] == "2.0" and current["content"].startswith("## 1. Purpose\nUpdated")
    assert current["effective_date"] is None and current["next_review_date"] is None and current["approved_by"] is None
    versions = db.query("SELECT * FROM policy_versions WHERE policy_ref='P-011' ORDER BY id")
    assert [(v["version"], v["status"]) for v in versions] == [("1.0", "Approved")]
    with pytest.raises(ValueError, match="In Review"):
        wf.approve_policy(policy_ref, user=users["ciso"])  # draft not yet submitted
    wf.submit_policy_for_review(policy_ref, user=users["analyst"])
    wf.approve_policy(policy_ref, user=users["ciso"])
    versions = db.query("SELECT * FROM policy_versions WHERE policy_ref='P-011' ORDER BY id")
    assert [(v["version"], v["status"]) for v in versions] == [("1.0", "Approved"), ("2.0", "Approved")]

    # Periodic review of an overdue policy moves the review date forward.
    overdue = db.query_one("SELECT * FROM policies WHERE policy_ref='P-004'")
    assert policy_review_state(overdue["next_review_date"], overdue["status"]) == "Overdue"
    with pytest.raises(ValueError, match="outcome"):
        wf.record_policy_review("P-004", "", user=users["analyst"])
    wf.record_policy_review("P-004", "Reviewed with risk owners; no content changes.", user=users["analyst"])
    reviewed = db.query_one("SELECT * FROM policies WHERE policy_ref='P-004'")
    assert reviewed["next_review_date"] == add_days(365)
    assert "Periodic review completed" in reviewed["change_summary"]

    # Return to draft requires the CISO and a note.
    with pytest.raises(PermissionError):
        wf.return_policy_to_draft("P-008", "Fix scope", user=users["analyst"])
    with pytest.raises(ValueError, match="why"):
        wf.return_policy_to_draft("P-008", "", user=users["ciso"])
    wf.return_policy_to_draft("P-008", "Clarify reassessment frequency for Critical vendors.", user=users["ciso"])
    assert db.query_one("SELECT status FROM policies WHERE policy_ref='P-008'")["status"] == "Draft"
    wf.submit_policy_for_review("P-008", user=users["analyst"])
    assert db.query_one("SELECT status FROM policies WHERE policy_ref='P-008'")["status"] == "In Review"


# ===========================================================================
# Remediation and audit trail
# ===========================================================================
def test_manual_action_validation_owner_updates_and_closure(users):
    with pytest.raises(ValueError, match="does not exist"):
        wf.create_action({"title": "Bad link", "owner": "Neha Kapoor", "due_date": add_days(5), "source_type": "Risk", "source_ref": "R-999"}, user=users["analyst"])
    with pytest.raises(ValueError, match="between 0 and 99"):
        wf.create_action({"title": "Bad progress", "owner": "Neha Kapoor", "due_date": add_days(5), "status": "In Progress", "progress": 100}, user=users["analyst"])
    action_ref = wf.create_action({"title": "Document the access review procedure", "description": "Write the procedure and train reviewers.", "owner": "Neha Kapoor", "priority": "Medium", "due_date": add_days(5), "source_type": "Manual", "status": "Open"}, user=users["analyst"])
    assert action_ref == "A-032"
    action = db.query_one("SELECT * FROM remediation_actions WHERE action_ref=?", (action_ref,))
    assert action["status"] == "Open" and action["progress"] == 0 and action["source_ref"] == "Manual"

    with pytest.raises(PermissionError):
        wf.update_action(action_ref, "In Progress", 20, "Started", user=users["auditor"])
    with pytest.raises(PermissionError):
        wf.update_action("A-002", "In Progress", 30, "Not my action", user=users["owner"])  # owned by Zoya Khan
    wf.update_action(action_ref, "In Progress", 30, "Drafted the procedure.", user=users["owner"])
    with pytest.raises(ValueError, match="Blocked"):
        wf.update_action(action_ref, "Blocked", 40, "", user=users["owner"])
    wf.update_action(action_ref, "Blocked", 40, "Waiting for legal review.", user=users["owner"])
    with pytest.raises(ValueError, match="100%"):
        wf.update_action(action_ref, "Done", 90, "Almost done", "Draft attached", user=users["owner"])
    with pytest.raises(ValueError, match="completion evidence"):
        wf.update_action(action_ref, "Done", 100, "Done", "", user=users["owner"])
    wf.update_action(action_ref, "Done", 100, "Procedure published and reviewers trained.", "Procedure v1.0 and training attendance sheet filed.", user=users["owner"])
    action = db.query_one("SELECT * FROM remediation_actions WHERE action_ref=?", (action_ref,))
    assert action["status"] == "Done" and action["progress"] == 100 and action["completed_at"] == today_iso()
    assert action["completion_evidence"].startswith("Procedure v1.0")
    notes = db.query("SELECT * FROM remediation_updates WHERE action_ref=? ORDER BY id", (action_ref,))
    assert len(notes) == 4 and notes[-1]["status"] == "Done" and notes[-1]["updated_by"] == "Neha Kapoor"
    with pytest.raises(ValueError, match="Closed only"):
        wf.update_action(action_ref, "Closed", 100, "Try to close directly", "evidence", user=users["analyst"])


def test_owner_can_mark_audit_action_done_and_sync_finding(users):
    # A-014 is owned by Neha Kapoor (Risk Owner) and linked to audit finding F-102.
    synced = wf.update_action("A-014", "Done", 100, "Restoration test completed and documented.", "Restore test report and RTO measurement filed with Internal Audit.", user=users["owner"])
    assert synced and "F-102" in synced
    finding = db.query_one("SELECT * FROM audit_findings WHERE finding_ref='F-102'")
    assert finding["status"] == "Ready for Verification" and finding["closed_date"] is None
    # Reopening the action moves it back and clears completion date.
    wf.update_action("A-014", "In Progress", 80, "Auditor asked for one more sample.", user=users["owner"])
    action = db.query_one("SELECT * FROM remediation_actions WHERE action_ref='A-014'")
    assert action["status"] == "In Progress" and action["completed_at"] is None
    finding = db.query_one("SELECT * FROM audit_findings WHERE finding_ref='F-102'")
    assert finding["status"] == "In Remediation"


def test_audit_trail_records_mutations(users):
    before = db.scalar("SELECT COUNT(*) FROM audit_log")
    new_id = wf.add_risk(_new_risk_data(), user=users["analyst"])
    after = db.scalar("SELECT COUNT(*) FROM audit_log")
    assert after >= before + 1
    entry = db.query_one("SELECT * FROM audit_log ORDER BY id DESC LIMIT 1")
    assert entry["action"] == "Risk created" and entry["entity_type"] == "Risk" and entry["entity_ref"] == new_id
    assert entry["user_name"] == "Aarav Mehta" and entry["role"] == "GRC Analyst" and "Exposed API key" in entry["details"]
