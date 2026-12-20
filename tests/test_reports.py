"""PDF report generation tests."""
from __future__ import annotations

import pytest

from reports.pdf_reports import (
    REPORTS,
    build_internal_audit_report,
    build_management_summary,
    build_risk_treatment_plan,
    build_vendor_security_assessment,
    generate_report,
    write_sample_reports,
)


@pytest.mark.parametrize("item", REPORTS, ids=[item["key"] for item in REPORTS])
def test_every_report_builds_a_pdf(users, item):
    data = generate_report(item["key"])
    assert data[:5] == b"%PDF-"
    assert len(data) > 6000
    assert b"%%EOF" in data[-2048:]


def test_report_scoped_variants(users):
    single_vendor = build_vendor_security_assessment(vendor_ref="V-004")
    assert single_vendor[:5] == b"%PDF-" and len(single_vendor) > 4000
    single_audit = build_internal_audit_report(audit_ref="AUD-002")
    assert single_audit[:5] == b"%PDF-" and len(single_audit) > 5000
    default_audit = build_internal_audit_report()
    assert default_audit[:5] == b"%PDF-"
    with pytest.raises(ValueError, match="was not found"):
        build_vendor_security_assessment(vendor_ref="V-999")
    with pytest.raises(ValueError, match="was not found"):
        build_internal_audit_report(audit_ref="AUD-999")


def test_unknown_report_key(users):
    with pytest.raises(ValueError, match="Unknown report key"):
        generate_report("not_a_report")


def test_write_sample_reports(users, tmp_path):
    written = write_sample_reports(tmp_path / "deliverables")
    assert len(written) == 7
    assert len({path.name for path in written}) == 7
    for path in written:
        assert path.exists() and path.stat().st_size > 6000
        assert path.read_bytes()[:5] == b"%PDF-"


def test_reports_reflect_live_changes(users):
    """Approving the pending risk acceptance changes the management summary size/content."""
    from core import workflows as wf

    before = build_management_summary()
    wf.decide_risk_acceptance("R-009", "approve", "Compensating controls and SLA credits accepted.", user=users["ciso"])
    after = build_management_summary()
    assert after[:5] == b"%PDF-" and after != before
    treatment = build_risk_treatment_plan()
    assert treatment[:5] == b"%PDF-"
