"""Streamlit smoke tests and one end-to-end UI approval flow."""
from __future__ import annotations

from datetime import date

from streamlit.testing.v1 import AppTest

from database import db

NAV = [
    "01 · Executive Dashboard", "02 · Risk Assessment", "03 · Compliance Management", "04 · Vendor Risk",
    "05 · Internal Audit", "06 · Policies", "07 · Remediation Tracking",
]


def _go(at: AppTest, nav: str) -> AppTest:
    next(radio for radio in at.radio if radio.label == "Workspace").set_value(nav)
    return at.run()


def _button(at: AppTest, label: str):
    matches = [button for button in at.button if button.label == label]
    assert matches, f"Button '{label}' not found. Buttons: {[b.label for b in at.button]}"
    return matches[0]


def test_all_seven_pages_render_without_exceptions(users):
    at = AppTest.from_file("app.py", default_timeout=90).run()
    assert not at.exception, [str(e.value) for e in at.exception]
    for nav in NAV:
        _go(at, nav)
        assert not at.exception, f"{nav}: {[str(e.value) for e in at.exception]}"
        assert len(at.tabs) >= 3


def test_ciso_can_approve_vendor_risk_acceptance_in_ui(users):
    at = AppTest.from_file("app.py", default_timeout=90).run()
    # Switch to the CISO persona in the sidebar.
    next(s for s in at.selectbox if s.label == "Act as").set_value("Priya Raman")
    at.run()
    assert not at.exception
    _go(at, "04 · Vendor Risk")
    assert not at.exception
    # Select the vendor with a pending risk acceptance.
    next(s for s in at.selectbox if s.label == "Inspect a vendor").set_value("V-004 — Lumen Analytics Pvt. Ltd.")
    at.run()
    assert not at.exception
    assert any(button.label == "Approve conditional" for button in at.button)
    note = next(t for t in at.text_area if t.label == "Decision rationale")
    note.set_value("SSO is enforced and no production write access exists; accept for six months with reassessment.")
    _button(at, "Approve conditional").click()
    at.run()
    assert not at.exception, [str(e.value) for e in at.exception]
    vendor = db.query_one("SELECT * FROM vendors WHERE vendor_id='V-004'")
    assert vendor["acceptance_status"] == "Approved"
    assert vendor["onboarding_status"] == "Conditional"
    assert vendor["approved_by"] == "Priya Raman"
    assert any("approved" in success.value.lower() for success in at.success)


def test_analyst_cannot_see_vendor_approval_button(users):
    at = AppTest.from_file("app.py", default_timeout=90).run()
    _go(at, "04 · Vendor Risk")
    next(s for s in at.selectbox if s.label == "Inspect a vendor").set_value("V-004 — Lumen Analytics Pvt. Ltd.")
    at.run()
    assert not at.exception
    labels = [button.label for button in at.button]
    assert "Approve conditional" not in labels and "Reject request" not in labels
    assert any("Awaiting CISO decision" in md.value for md in at.markdown)


def test_ciso_can_approve_risk_acceptance_in_ui(users):
    at = AppTest.from_file("app.py", default_timeout=90).run()
    next(s for s in at.selectbox if s.label == "Act as").set_value("Priya Raman")
    at.run()
    _go(at, "02 · Risk Assessment")
    assert not at.exception
    title = db.query_one("SELECT title FROM risks WHERE risk_id='R-009'")["title"]
    next(s for s in at.selectbox if s.key == "risk_select").set_value(f"R-009 — {title}")
    at.run()
    assert not at.exception
    next(t for t in at.text_area if t.key == "risk_acc_note_R-009").set_value(
        "Compensating controls and monthly review accepted for 90 days."
    )
    _button(at, "Approve acceptance").click()
    at.run()
    assert not at.exception, [str(e.value) for e in at.exception]
    risk = db.query_one("SELECT * FROM risks WHERE risk_id='R-009'")
    assert risk["status"] == "Accepted" and risk["acceptance_status"] == "Approved"
    assert risk["approved_by"] == "Priya Raman" and risk["approved_at"]
    assert any("approved" in success.value.lower() for success in at.success)


def test_ciso_can_approve_policy_in_ui(users):
    at = AppTest.from_file("app.py", default_timeout=90).run()
    next(s for s in at.selectbox if s.label == "Act as").set_value("Priya Raman")
    at.run()
    _go(at, "06 · Policies")
    assert not at.exception
    policy = db.query_one("SELECT * FROM policies WHERE policy_ref='P-008'")
    next(s for s in at.selectbox if s.key == "policy_select").set_value(
        f"P-008 — {policy['title']} (v{policy['version']})"
    )
    at.run()
    assert not at.exception
    _button(at, "Approve and publish policy").click()
    at.run()
    assert not at.exception, [str(e.value) for e in at.exception]
    policy = db.query_one("SELECT * FROM policies WHERE policy_ref='P-008'")
    assert policy["status"] == "Approved" and policy["approved_by"] == "Priya Raman"
    assert policy["effective_date"] == date.today().isoformat()
    assert db.scalar(
        "SELECT COUNT(*) FROM policy_versions WHERE policy_ref='P-008' AND status='Approved'"
    ) >= 1
    assert any("approved" in success.value.lower() for success in at.success)


def test_analyst_completes_remediation_action_in_ui(users):
    at = AppTest.from_file("app.py", default_timeout=90).run()
    _go(at, "07 · Remediation Tracking")
    assert not at.exception
    action = db.query_one("SELECT * FROM remediation_actions WHERE action_ref='A-014'")
    next(s for s in at.selectbox if s.key == "action_select").set_value(
        f"A-014 — {action['title']}"
    )
    at.run()
    assert not at.exception
    next(s for s in at.selectbox if s.key == "ua_status_A-014").set_value("Done")
    next(s for s in at.slider if s.key == "ua_progress_A-014").set_value(100)
    next(t for t in at.text_area if t.key == "ua_note_A-014").set_value(
        "Restoration test completed and documented."
    )
    next(t for t in at.text_area if t.key == "ua_evidence_A-014").set_value(
        "Restore test report and RTO measurement filed with Internal Audit."
    )
    _button(at, "Update action").click()
    at.run()
    assert not at.exception, [str(e.value) for e in at.exception]
    action = db.query_one("SELECT * FROM remediation_actions WHERE action_ref='A-014'")
    assert action["status"] == "Done" and action["progress"] == 100
    assert action["completed_at"] == date.today().isoformat()
    finding = db.query_one("SELECT * FROM audit_findings WHERE finding_ref='F-102'")
    assert finding["status"] == "Ready for Verification"
    assert any("updated" in success.value.lower() for success in at.success)


def test_auditor_verifies_and_closes_finding_in_ui(users):
    at = AppTest.from_file("app.py", default_timeout=90).run()
    _go(at, "05 · Internal Audit")
    assert not at.exception
    finding = db.query_one("SELECT * FROM audit_findings WHERE finding_ref='F-108'")
    next(s for s in at.selectbox if s.key == "audit_finding_select").set_value(
        f"F-108 — {finding['title']}"
    )
    at.run()
    assert not at.exception
    # The analyst cannot verify findings; the auditor sees the verification controls.
    assert not any(button.label == "Verify evidence and close finding" for button in at.button)
    next(s for s in at.selectbox if s.label == "Act as").set_value("Rohan Iyer")
    at.run()
    finding = db.query_one("SELECT * FROM audit_findings WHERE finding_ref='F-108'")
    next(s for s in at.selectbox if s.key == "audit_finding_select").set_value(
        f"F-108 — {finding['title']}"
    )
    at.run()
    assert not at.exception
    next(t for t in at.text_area if t.key == "closure_note_F-108").set_value(
        "Reviewed the corrective action evidence and confirmed the control now operates."
    )
    _button(at, "Verify evidence and close finding").click()
    at.run()
    assert not at.exception, [str(e.value) for e in at.exception]
    finding = db.query_one("SELECT * FROM audit_findings WHERE finding_ref='F-108'")
    assert finding["status"] == "Closed" and finding["closed_date"] == date.today().isoformat()
    assert finding["closure_note"]
    done_actions = db.query(
        "SELECT * FROM remediation_actions WHERE source_type='Audit' AND source_ref='F-108' AND status='Closed'"
    )
    assert done_actions
    assert any("closed" in success.value.lower() for success in at.success)
