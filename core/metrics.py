"""Shared KPI and posture calculations for dashboards and PDF reports."""
from __future__ import annotations

from datetime import date

from core.scoring import (
    days_until,
    is_due_soon,
    is_overdue,
    outside_appetite,
    pct,
    policy_review_state,
    risk_level_counts,
    today_iso,
)
from database import db

OPEN_ACTION_EXCLUDED = ("Done", "Closed", "Cancelled")


def get_metrics(today: date | None = None) -> dict:
    today = today or date.today()
    risks = db.query("SELECT * FROM risks ORDER BY risk_id")
    controls = db.query("SELECT * FROM controls ORDER BY control_id")
    actions = db.query("SELECT * FROM remediation_actions ORDER BY action_ref")
    findings = db.query("SELECT * FROM audit_findings ORDER BY finding_ref")
    audits = db.query("SELECT * FROM audits ORDER BY audit_ref")
    vendors = db.query("SELECT * FROM vendors ORDER BY vendor_id")
    vendor_findings = db.query("SELECT * FROM vendor_findings ORDER BY finding_id")
    policies = db.query("SELECT * FROM policies ORDER BY policy_ref")
    evidence = db.query("SELECT * FROM evidence ORDER BY evidence_ref")

    applicable = [c for c in controls if c["applicable"] == 1]
    implemented = [c for c in applicable if c["status"] == "Implemented"]
    partial = [c for c in applicable if c["status"] == "Partially Implemented"]
    not_implemented = [c for c in applicable if c["status"] == "Not Implemented"]
    not_applicable = [c for c in controls if c["applicable"] == 0]
    implemented_with_evidence = [c for c in implemented if c.get("evidence_ref")]
    control_gaps = partial + not_implemented
    evidence_gaps = [c for c in implemented if not c.get("evidence_ref")]

    open_actions = [a for a in actions if a["status"] not in OPEN_ACTION_EXCLUDED]
    overdue_actions = [a for a in open_actions if is_overdue(a["due_date"], a["status"], today)]
    due_soon_actions = [a for a in open_actions if is_due_soon(a["due_date"], a["status"], 7, today)]
    completed_actions = [a for a in actions if a["status"] in ("Done", "Closed")]

    open_findings = [f for f in findings if f["status"] != "Closed"]
    overdue_findings = [
        f for f in open_findings
        if f["due_date"] and (days_until(f["due_date"], today) or 0) < 0
    ]
    major_open = [f for f in open_findings if f["classification"] == "Major NC"]

    active_vendors = [v for v in vendors if v["onboarding_status"] != "Offboarded"]
    high_risk_vendors = [
        v for v in active_vendors
        if v["onboarding_status"] not in ("Prospect", "Rejected") and v["risk_rating"] in ("High", "Critical")
    ]
    pending_vendor_acceptance = [v for v in vendors if v["acceptance_status"] == "Pending"]
    open_vendor_findings = [f for f in vendor_findings if f["status"] != "Closed"]
    vendor_reassessment_due = []
    for vendor in active_vendors:
        if vendor["onboarding_status"] in ("Prospect", "Rejected") or not vendor.get("reassessment_date"):
            continue
        remaining = days_until(vendor["reassessment_date"], today)
        if remaining is not None and remaining <= 30:
            vendor_reassessment_due.append(vendor)

    approved_policies = [p for p in policies if p["status"] == "Approved"]
    policy_states = {p["policy_ref"]: policy_review_state(p.get("next_review_date"), p["status"], today) for p in policies}
    overdue_policy_reviews = [p for p in policies if policy_states[p["policy_ref"]] == "Overdue"]
    due_soon_policy_reviews = [p for p in policies if policy_states[p["policy_ref"]] == "Due soon"]
    pending_policy_approvals = [p for p in policies if p["status"] == "In Review"]
    pending_risk_acceptance = [r for r in risks if r["acceptance_status"] == "Pending"]

    residual_counts = risk_level_counts(risks, "residual_level")
    inherent_counts = risk_level_counts(risks, "inherent_level")
    outside = [r for r in risks if outside_appetite(r)]

    metrics = {
        "today": today,
        "as_of": today_iso(),
        "risks": risks,
        "total_risks": len(risks),
        "residual_counts": residual_counts,
        "inherent_counts": inherent_counts,
        "residual_critical_high": residual_counts["Critical"] + residual_counts["High"],
        "inherent_critical_high": inherent_counts["Critical"] + inherent_counts["High"],
        "outside_appetite": len(outside),
        "outside_appetite_list": outside,
        "risks_in_treatment": len([r for r in risks if r["status"] == "In Treatment"]),
        "risks_accepted": len([r for r in risks if r["status"] == "Accepted"]),
        "pending_risk_acceptance": pending_risk_acceptance,
        "reviews_due_risks": [
            r for r in risks if r["status"] not in ("Closed",) and r.get("review_date") and (days_until(r["review_date"], today) or 0) <= 30
        ],
        "controls": controls,
        "total_controls": len(controls),
        "applicable_controls": len(applicable),
        "implemented": len(implemented),
        "partial": len(partial),
        "not_implemented": len(not_implemented),
        "not_applicable": len(not_applicable),
        "implemented_with_evidence": len(implemented_with_evidence),
        "compliance_coverage": pct(len(implemented), len(applicable)),
        "evidence_coverage": pct(len(implemented_with_evidence), len(implemented)),
        "control_gap_list": control_gaps,
        "evidence_gap_list": evidence_gaps,
        "evidence_items": len(evidence),
        "vendors": vendors,
        "total_vendors": len(vendors),
        "active_vendors": len(active_vendors),
        "approved_vendors": len([v for v in vendors if v["onboarding_status"] == "Approved"]),
        "conditional_vendors": len([v for v in vendors if v["onboarding_status"] == "Conditional"]),
        "high_risk_vendors": high_risk_vendors,
        "high_risk_vendor_count": len(high_risk_vendors),
        "pending_vendor_acceptance": pending_vendor_acceptance,
        "vendor_reassessment_due": vendor_reassessment_due,
        "vendor_finding_list": vendor_findings,
        "open_vendor_findings": len(open_vendor_findings),
        "audits": audits,
        "findings": findings,
        "total_findings": len(findings),
        "open_findings": len(open_findings),
        "open_finding_list": open_findings,
        "overdue_findings": len(overdue_findings),
        "overdue_finding_list": overdue_findings,
        "major_open_findings": len(major_open),
        "findings_by_status": {
            status: len([f for f in findings if f["status"] == status])
            for status in ("Open", "In Remediation", "Ready for Verification", "Closed")
        },
        "findings_by_classification": {
            cls: len([f for f in findings if f["classification"] == cls])
            for cls in ("Major NC", "Minor NC", "Observation", "OFI")
        },
        "audits_active": len([a for a in audits if a["status"] in ("Fieldwork", "Reporting")]),
        "audits_planned": len([a for a in audits if a["status"] == "Planned"]),
        "audits_completed": len([a for a in audits if a["status"] == "Completed"]),
        "actions": actions,
        "total_actions": len(actions),
        "open_actions": len(open_actions),
        "open_action_list": open_actions,
        "overdue_actions": len(overdue_actions),
        "overdue_action_list": overdue_actions,
        "due_soon_actions": len(due_soon_actions),
        "due_soon_action_list": due_soon_actions,
        "completed_actions": len(completed_actions),
        "avg_open_progress": round(sum(a["progress"] for a in open_actions) / len(open_actions), 1) if open_actions else 0.0,
        "policies": policies,
        "total_policies": len(policies),
        "approved_policies": len(approved_policies),
        "pending_policy_approvals": pending_policy_approvals,
        "overdue_policy_reviews": overdue_policy_reviews,
        "due_soon_policy_reviews": due_soon_policy_reviews,
        "policy_states": policy_states,
        "draft_policies": len([p for p in policies if p["status"] == "Draft"]),
    }
    metrics["posture"] = posture_score(metrics)
    return metrics


def posture_score(m: dict) -> dict:
    """Simple, transparent executive posture indicator for the demo.

    It is a communication aid, not a certified index. The deductions are shown
    in the Management Summary so the reader can see what drives the result.
    """
    deductions = {
        "Residual High/Critical risks": min(24, m["residual_critical_high"] * 2),
        "Compliance coverage gap": round(min(18, (100 - m["compliance_coverage"]) * 0.35), 1),
        "Overdue remediation actions": min(15, m["overdue_actions"] * 1.5),
        "Open major audit findings": min(12, m["major_open_findings"] * 3),
        "Overdue audit findings": min(6, m["overdue_findings"] * 1),
        "Pending vendor risk acceptances": min(5, len(m["pending_vendor_acceptance"]) * 1),
    }
    score = round(max(0.0, 100.0 - sum(deductions.values())), 1)
    if score >= 85:
        label, tone = "Strong", "good"
    elif score >= 70:
        label, tone = "Moderate", "warn"
    elif score >= 50:
        label, tone = "Needs Improvement", "warn"
    else:
        label, tone = "Significant Gaps", "bad"
    return {"score": score, "label": label, "tone": tone, "deductions": deductions}


def coverage_by_theme(controls: list[dict] | None = None) -> list[dict]:
    controls = controls or db.query("SELECT * FROM controls ORDER BY theme, control_id")
    themes = ["Organizational", "People", "Physical", "Technological"]
    result = []
    for theme in themes:
        rows = [c for c in controls if c["theme"] == theme and c["applicable"] == 1]
        implemented = [c for c in rows if c["status"] == "Implemented"]
        partial = [c for c in rows if c["status"] == "Partially Implemented"]
        not_impl = [c for c in rows if c["status"] == "Not Implemented"]
        result.append({
            "theme": theme, "applicable": len(rows), "implemented": len(implemented),
            "partial": len(partial), "not_implemented": len(not_impl),
            "coverage": pct(len(implemented), len(rows)),
        })
    return result


def coverage_by_nist_function(controls: list[dict] | None = None) -> list[dict]:
    controls = controls or db.query("SELECT * FROM controls ORDER BY nist_function, control_id")
    names = {"GV": "Govern", "ID": "Identify", "PR": "Protect", "DE": "Detect", "RS": "Respond", "RC": "Recover"}
    result = []
    for code, name in names.items():
        rows = [c for c in controls if c["nist_function"] == code and c["applicable"] == 1]
        implemented = [c for c in rows if c["status"] == "Implemented"]
        result.append({
            "code": code, "name": name, "applicable": len(rows), "implemented": len(implemented),
            "coverage": pct(len(implemented), len(rows)),
        })
    return result


def action_by_source(actions: list[dict] | None = None) -> dict[str, int]:
    actions = actions or db.query("SELECT * FROM remediation_actions")
    result: dict[str, int] = {}
    for action in actions:
        if action["status"] in OPEN_ACTION_EXCLUDED:
            continue
        result[action["source_type"]] = result.get(action["source_type"], 0) + 1
    return result


def recent_activity(limit: int = 8) -> list[dict]:
    return db.query("SELECT * FROM audit_log ORDER BY timestamp DESC, id DESC LIMIT ?", (limit,))
