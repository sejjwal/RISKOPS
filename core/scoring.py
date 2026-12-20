"""Pure GRC scoring and date rules.

No database or Streamlit imports here, so every rule is easy to test.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Iterable, Mapping

# ---------------------------------------------------------------------------
# Risk scoring (5 x 5 matrix)
# ---------------------------------------------------------------------------
RISK_LEVELS = ("Low", "Medium", "High", "Critical")
RISK_APPETITE_THRESHOLD = 10  # Residual High or Critical needs CISO approval.

RISK_CATEGORIES = [
    "Data Security",
    "Third-Party",
    "Access Management",
    "Resilience",
    "Cyber Threat",
    "Cloud Security",
    "Insider Threat",
    "Vulnerability Management",
    "Compliance",
    "Asset Management",
    "Fraud",
    "Detection & Monitoring",
    "People / Operational",
]
RISK_RESPONSES = ["Mitigate", "Transfer", "Avoid", "Accept"]
RISK_STATUSES = ["Open", "In Treatment", "Monitoring", "Accepted", "Closed"]
ACCEPTANCE_STATUSES = ["Not Requested", "Pending", "Approved", "Rejected"]


def _check_scale(value: int, name: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or not 1 <= value <= 5:
        raise ValueError(f"{name} must be a whole number from 1 to 5.")
    return value


def risk_score(likelihood: int, impact: int) -> int:
    """Return likelihood x impact on a 1-5 scale."""
    return _check_scale(likelihood, "Likelihood") * _check_scale(impact, "Impact")


def risk_level(score: int) -> str:
    """Map a numeric score to the Nexora risk band."""
    if score < 1 or score > 25:
        raise ValueError("Risk score must be between 1 and 25.")
    if score <= 4:
        return "Low"
    if score <= 9:
        return "Medium"
    if score <= 14:
        return "High"
    return "Critical"


def rate_risk(likelihood: int, impact: int) -> tuple[int, str]:
    score = risk_score(likelihood, impact)
    return score, risk_level(score)


def validate_residual(
    inherent_likelihood: int,
    inherent_impact: int,
    residual_likelihood: int,
    residual_impact: int,
) -> None:
    """Residual risk cannot be higher than inherent risk."""
    inherent = risk_score(inherent_likelihood, inherent_impact)
    residual = risk_score(residual_likelihood, residual_impact)
    if residual > inherent:
        raise ValueError(
            f"Residual score ({residual}) cannot be higher than inherent score ({inherent})."
        )


def outside_appetite(risk: Mapping) -> bool:
    """True when residual risk is High/Critical and not formally accepted."""
    score = int(risk["residual_score"])
    accepted = risk.get("status") == "Accepted" and risk.get("acceptance_status") == "Approved"
    return score >= RISK_APPETITE_THRESHOLD and not accepted


def risk_level_counts(risks: Iterable[Mapping], field: str = "residual_level") -> dict[str, int]:
    counts = {level: 0 for level in RISK_LEVELS}
    for risk in risks:
        level = risk.get(field)
        if level in counts:
            counts[level] += 1
    return counts


# ---------------------------------------------------------------------------
# Vendor scoring
# ---------------------------------------------------------------------------
VENDOR_RATINGS = ("Low", "Medium", "High", "Critical")
VENDOR_RATING_THRESHOLDS = {"Low": 25, "Medium": 45, "High": 65}  # Critical is 65+
VENDOR_STATUSES = ["Prospect", "Due Diligence", "Approved", "Conditional", "Rejected", "Offboarded"]
VENDOR_ACCEPTANCE_STATUSES = ["Not Required", "Pending", "Approved", "Rejected"]
DATA_ACCESS_OPTIONS = [
    "None",
    "Internal only",
    "Employee PII",
    "Customer PII",
    "Confidential",
    "Regulated / Financial",
]
CRITICALITY_OPTIONS = ["Low", "Medium", "High", "Critical"]
RESPONSE_OPTIONS = ["Yes", "Partial", "No", "N/A"]
RESPONSE_POINTS = {"Yes": 1.0, "Partial": 0.5, "No": 0.0}

# Business criticality x data access sensitivity -> inherent vendor risk.
_INHERENT_MATRIX = {
    "Low": {"None": "Low", "Internal only": "Low", "Employee PII": "Medium", "Customer PII": "Medium", "Confidential": "Medium", "Regulated / Financial": "Medium"},
    "Medium": {"None": "Low", "Internal only": "Low", "Employee PII": "Medium", "Customer PII": "Medium", "Confidential": "Medium", "Regulated / Financial": "High"},
    "High": {"None": "Low", "Internal only": "Medium", "Employee PII": "Medium", "Customer PII": "High", "Confidential": "High", "Regulated / Financial": "High"},
    "Critical": {"None": "Medium", "Internal only": "Medium", "Employee PII": "High", "Customer PII": "High", "Confidential": "High", "Regulated / Financial": "Critical"},
}


def inherent_vendor_risk(criticality: str, data_access: str) -> str:
    """Derive inherent vendor risk from criticality and data sensitivity."""
    try:
        return _INHERENT_MATRIX[criticality][data_access]
    except KeyError as exc:
        raise ValueError("Unknown vendor criticality or data access type.") from exc


def vendor_rating(risk_score_value: float) -> str:
    """Convert a 0-100 vendor risk score (higher = riskier) to a rating."""
    if risk_score_value < 0 or risk_score_value > 100:
        raise ValueError("Vendor risk score must be between 0 and 100.")
    if risk_score_value < VENDOR_RATING_THRESHOLDS["Low"]:
        return "Low"
    if risk_score_value < VENDOR_RATING_THRESHOLDS["Medium"]:
        return "Medium"
    if risk_score_value < VENDOR_RATING_THRESHOLDS["High"]:
        return "High"
    return "Critical"


def score_questionnaire(
    questions: Iterable[Mapping],
    responses: Mapping[str, str],
) -> dict:
    """Score a vendor security questionnaire.

    Each question has a weight. Yes = 100%, Partial = 50%, No = 0%.
    N/A answers are excluded from the denominator. The result contains a
    security score (higher is better) and a risk score (higher is worse).
    """
    total_weight = 0.0
    earned = 0.0
    answered = 0
    for question in questions:
        qid = question["question_id"]
        answer = responses.get(qid)
        if answer is None:
            continue
        if answer not in RESPONSE_OPTIONS:
            raise ValueError(f"Invalid response '{answer}' for {qid}.")
        answered += 1
        if answer == "N/A":
            continue
        weight = float(question["weight"])
        total_weight += weight
        earned += weight * RESPONSE_POINTS[answer]
    if answered == 0:
        raise ValueError("Answer at least one questionnaire item before scoring.")
    if total_weight == 0:
        raise ValueError("At least one applicable (non-N/A) answer is required.")
    security = round(100.0 * earned / total_weight, 2)
    risk = round(100.0 - security, 2)
    return {
        "security_score": security,
        "risk_score": risk,
        "risk_rating": vendor_rating(risk),
        "answered": answered,
        "applicable_weight": total_weight,
    }


# ---------------------------------------------------------------------------
# Date and status helpers
# ---------------------------------------------------------------------------
def today_iso() -> str:
    return date.today().isoformat()


def now_ts() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def parse_date(value: str | date | None) -> date | None:
    if value in (None, ""):
        return None
    if isinstance(value, date):
        return value
    return datetime.strptime(str(value)[:10], "%Y-%m-%d").date()


def days_until(value: str | date | None, today: date | None = None) -> int | None:
    """Days from today to a date. Negative means overdue."""
    parsed = parse_date(value)
    if parsed is None:
        return None
    return (parsed - (today or date.today())).days


def add_days(days: int, base: date | None = None) -> str:
    return ((base or date.today()) + timedelta(days=days)).isoformat()


def is_overdue(due_date: str | date | None, status: str, today: date | None = None) -> bool:
    """Open work is overdue when its due date is before today."""
    if status in ("Done", "Closed", "Cancelled"):
        return False
    remaining = days_until(due_date, today)
    return remaining is not None and remaining < 0


def is_due_soon(due_date: str | date | None, status: str, days: int = 7, today: date | None = None) -> bool:
    if status in ("Done", "Closed", "Cancelled"):
        return False
    remaining = days_until(due_date, today)
    return remaining is not None and 0 <= remaining <= days


def action_overdue_days(action: Mapping, today: date | None = None) -> int:
    if not is_overdue(action.get("due_date"), action.get("status", "Open"), today):
        return 0
    return abs(days_until(action["due_date"], today) or 0)


def policy_review_state(next_review_date: str | date | None, status: str, today: date | None = None) -> str:
    """Return Overdue, Due soon, Current, Pending approval or Retired."""
    if status == "Retired":
        return "Retired"
    if status in ("Draft", "In Review"):
        return "Pending approval"
    remaining = days_until(next_review_date, today)
    if remaining is None:
        return "Not scheduled"
    if remaining < 0:
        return "Overdue"
    if remaining <= 30:
        return "Due soon"
    return "Current"


def next_version(version: str) -> str:
    """Bump a major.minor version (1.0 -> 2.0, 2.1 -> 3.0)."""
    try:
        major = int(str(version).split(".")[0])
    except (ValueError, IndexError):
        major = 1
    return f"{major + 1}.0"


def severity_from_classification(classification: str) -> str:
    return {
        "Major NC": "Critical",
        "Minor NC": "High",
        "Observation": "Medium",
        "OFI": "Low",
    }.get(classification, "Medium")


def priority_from_severity(severity: str) -> str:
    return {"Critical": "Critical", "High": "High", "Medium": "Medium", "Low": "Low"}.get(severity, "Medium")


def pct(numerator: float, denominator: float) -> float:
    if not denominator:
        return 0.0
    return round(100.0 * numerator / denominator, 1)
