"""Lightweight role model for the Nexora GRC demo.

There are no passwords: the sidebar lets the user act as one of four personas.
The rules show segregation of duties (who may approve, audit or remediate).
"""
from __future__ import annotations

from typing import Any

import streamlit as st

DEFAULT_PERSONA = "Aarav Mehta"

PERMISSIONS: dict[str, set[str]] = {
    "CISO": {
        "manage_risks", "manage_controls", "manage_vendors", "manage_policies",
        "manage_remediation", "manage_evidence", "manage_audits", "verify_findings",
        "approve_risk", "approve_policy", "approve_vendor",
    },
    "GRC Analyst": {
        "manage_risks", "manage_controls", "manage_vendors", "manage_policies",
        "manage_remediation", "manage_evidence",
    },
    "Risk Owner": {"edit_own_risk", "update_own_actions"},
    "Internal Auditor": {"manage_audits", "verify_findings"},
}


def current_user() -> dict[str, Any]:
    """Return the active persona from session state."""
    from database import db

    name = st.session_state.get("persona", DEFAULT_PERSONA)
    user = db.query_one("SELECT * FROM users WHERE name = ?", (name,))
    if user is None:
        user = db.query_one("SELECT * FROM users WHERE is_persona = 1 ORDER BY id LIMIT 1")
    return user or {"name": name, "role": "GRC Analyst", "title": "GRC Analyst", "department": "GRC"}


def can(permission: str, owner: str | None = None, user: dict[str, Any] | None = None) -> bool:
    """Check a permission. Owner-scoped permissions need a matching owner name."""
    user = user or current_user()
    role = user.get("role", "")
    if permission in ("edit_own_risk", "update_own_actions"):
        return role == "Risk Owner" and owner == user.get("name")
    return permission in PERMISSIONS.get(role, set())
