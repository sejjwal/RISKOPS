"""Unit tests for pure scoring and date rules."""
from __future__ import annotations

from datetime import date

import pytest

from core.scoring import (
    action_overdue_days,
    add_days,
    days_until,
    inherent_vendor_risk,
    is_due_soon,
    is_overdue,
    next_version,
    outside_appetite,
    pct,
    policy_review_state,
    rate_risk,
    risk_level,
    risk_score,
    score_questionnaire,
    severity_from_classification,
    validate_residual,
    vendor_rating,
)


class TestRiskScoring:
    @pytest.mark.parametrize("likelihood,impact,score,level", [
        (5, 5, 25, "Critical"), (4, 5, 20, "Critical"), (3, 5, 15, "Critical"),
        (4, 4, 16, "Critical"), (3, 4, 12, "High"), (2, 5, 10, "High"),
        (3, 3, 9, "Medium"), (2, 3, 6, "Medium"), (1, 5, 5, "Medium"),
        (2, 2, 4, "Low"), (1, 4, 4, "Low"), (1, 1, 1, "Low"),
    ])
    def test_matrix_bands(self, likelihood, impact, score, level):
        assert risk_score(likelihood, impact) == score
        assert risk_level(score) == level
        assert rate_risk(likelihood, impact) == (score, level)

    @pytest.mark.parametrize("likelihood,impact", [(0, 3), (6, 3), (True, 3), (3, 2.5)])
    def test_rejects_invalid_scores(self, likelihood, impact):
        with pytest.raises(ValueError):
            risk_score(likelihood, impact)

    def test_residual_cannot_exceed_inherent(self):
        validate_residual(4, 5, 3, 3)  # 20 -> 9, allowed
        with pytest.raises(ValueError, match="Residual score"):
            validate_residual(3, 3, 4, 4)  # 9 -> 16, not allowed

    def test_outside_appetite(self):
        assert outside_appetite({"residual_score": 12, "status": "In Treatment", "acceptance_status": "Not Requested"}) is True
        assert outside_appetite({"residual_score": 16, "status": "Accepted", "acceptance_status": "Pending"}) is True
        assert outside_appetite({"residual_score": 16, "status": "Accepted", "acceptance_status": "Approved"}) is False
        assert outside_appetite({"residual_score": 9, "status": "In Treatment", "acceptance_status": "Not Requested"}) is False


class TestVendorScoring:
    QUESTIONS = [
        {"question_id": "Q1", "weight": 3}, {"question_id": "Q2", "weight": 2},
        {"question_id": "Q3", "weight": 3}, {"question_id": "Q4", "weight": 2},
    ]

    def test_weighted_questionnaire(self):
        # weights: 3+2+3+2=10. Yes(3) + Partial(1) + No(0) + N/A(excluded) = 4/8 = 50%
        result = score_questionnaire(self.QUESTIONS, {"Q1": "Yes", "Q2": "Partial", "Q3": "No", "Q4": "N/A"})
        assert result["security_score"] == 50.0
        assert result["risk_score"] == 50.0
        assert result["risk_rating"] == "High"
        assert result["answered"] == 4
        assert result["applicable_weight"] == 8.0

    def test_all_yes_is_low_risk(self):
        result = score_questionnaire(self.QUESTIONS, {q["question_id"]: "Yes" for q in self.QUESTIONS})
        assert result["security_score"] == 100.0
        assert result["risk_score"] == 0.0
        assert result["risk_rating"] == "Low"

    def test_all_no_is_critical(self):
        result = score_questionnaire(self.QUESTIONS, {q["question_id"]: "No" for q in self.QUESTIONS})
        assert result["risk_score"] == 100.0
        assert result["risk_rating"] == "Critical"

    def test_requires_an_applicable_answer(self):
        with pytest.raises(ValueError):
            score_questionnaire(self.QUESTIONS, {})
        with pytest.raises(ValueError):
            score_questionnaire(self.QUESTIONS, {q["question_id"]: "N/A" for q in self.QUESTIONS})
        with pytest.raises(ValueError):
            score_questionnaire(self.QUESTIONS, {"Q1": "Maybe"})

    @pytest.mark.parametrize("score,rating", [
        (0, "Low"), (24.99, "Low"), (25, "Medium"), (44.99, "Medium"),
        (45, "High"), (64.99, "High"), (65, "Critical"), (100, "Critical"),
    ])
    def test_vendor_rating_bands(self, score, rating):
        assert vendor_rating(score) == rating

    def test_vendor_rating_bounds(self):
        with pytest.raises(ValueError):
            vendor_rating(-1)
        with pytest.raises(ValueError):
            vendor_rating(100.1)

    @pytest.mark.parametrize("criticality,data_access,expected", [
        ("Critical", "Regulated / Financial", "Critical"),
        ("Critical", "Customer PII", "High"),
        ("High", "Customer PII", "High"),
        ("High", "Internal only", "Medium"),
        ("Medium", "Regulated / Financial", "High"),
        ("Low", "None", "Low"),
    ])
    def test_inherent_vendor_risk_matrix(self, criticality, data_access, expected):
        assert inherent_vendor_risk(criticality, data_access) == expected

    def test_inherent_vendor_risk_rejects_unknown(self):
        with pytest.raises(ValueError):
            inherent_vendor_risk("Critical", "Top secret")


class TestDateAndStatusRules:
    def test_days_until_and_overdue(self):
        today = date(2026, 12, 19)
        assert days_until("2026-12-29", today) == 10
        assert days_until("2026-12-09", today) == -10
        assert days_until(None, today) is None
        assert is_overdue("2026-12-18", "In Progress", today) is True
        assert is_overdue("2026-12-18", "Done", today) is False
        assert is_overdue("2026-12-18", "Cancelled", today) is False
        assert is_overdue("2026-12-19", "In Progress", today) is False

    def test_due_soon_window(self):
        today = date(2026, 12, 19)
        assert is_due_soon("2026-12-26", "Open", 7, today) is True
        assert is_due_soon("2026-12-27", "Open", 7, today) is False
        assert is_due_soon("2026-12-18", "Open", 7, today) is False
        assert is_due_soon("2026-12-26", "Done", 7, today) is False

    def test_action_overdue_days(self):
        today = date(2026, 12, 19)
        assert action_overdue_days({"due_date": "2026-12-14", "status": "In Progress"}, today) == 5
        assert action_overdue_days({"due_date": "2026-12-24", "status": "In Progress"}, today) == 0
        assert action_overdue_days({"due_date": "2026-12-14", "status": "Closed"}, today) == 0

    def test_policy_review_state(self):
        today = date(2026, 12, 19)
        assert policy_review_state("2026-12-01", "Approved", today) == "Overdue"
        assert policy_review_state("2026-12-19", "Approved", today) == "Due soon"
        assert policy_review_state(add_days(30, today), "Approved", today) == "Due soon"
        assert policy_review_state(add_days(31, today), "Approved", today) == "Current"
        assert policy_review_state(None, "Draft", today) == "Pending approval"
        assert policy_review_state(None, "In Review", today) == "Pending approval"
        assert policy_review_state("2026-11-01", "Retired", today) == "Retired"

    def test_version_and_classification_helpers(self):
        assert next_version("1.0") == "2.0"
        assert next_version("2.3") == "3.0"
        assert severity_from_classification("Major NC") == "Critical"
        assert severity_from_classification("Minor NC") == "High"
        assert severity_from_classification("Observation") == "Medium"
        assert severity_from_classification("OFI") == "Low"
        assert pct(51, 86) == 59.3
        assert pct(1, 0) == 0.0
