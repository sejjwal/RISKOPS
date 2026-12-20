"""RISKOPS | Enterprise GRC & Risk Management Platform.

Run locally:  streamlit run app.py
The demo database is created and seeded automatically on first run.
"""
from __future__ import annotations

import streamlit as st

from core import ui
from core.auth import DEFAULT_PERSONA
from database import db

st.set_page_config(
    page_title="RISKOPS | Nexora GRC",
    page_icon="◈",
    layout="wide",
    initial_sidebar_state="expanded",
)

NAV_ITEMS = [
    "01 · Executive Dashboard",
    "02 · Risk Assessment",
    "03 · Compliance Management",
    "04 · Vendor Risk",
    "05 · Internal Audit",
    "06 · Policies",
    "07 · Remediation Tracking",
]

PERSONA_HELP = {
    "CISO": "Approves risk acceptance, vendor risk, policies and audit closure verification. Full edit access.",
    "GRC Analyst": "Runs the GRC programme: risks, controls, evidence, vendor assessments, policies and remediation. No approval authority.",
    "Risk Owner": "Accountable for IT infrastructure risks. Can edit risks she owns and update actions assigned to her.",
    "Internal Auditor": "Plans audits, raises findings and verifies closure evidence. Cannot edit risks, controls, vendors, policies or actions.",
}


def _init_state() -> None:
    if "persona" not in st.session_state:
        st.session_state["persona"] = DEFAULT_PERSONA
    if "persona_select" not in st.session_state:
        st.session_state["persona_select"] = st.session_state["persona"]
    if "nav" not in st.session_state:
        st.session_state["nav"] = NAV_ITEMS[0]


def _sidebar() -> str:
    with st.sidebar:
        st.markdown(
            '<div class="side-brand"><div class="side-mark">◈</div><div>'
            '<div class="side-name">RISKOPS</div><div class="side-sub">Enterprise GRC</div></div></div>'
            '<div class="side-company"><b>Nexora Technologies Pvt. Ltd.</b><br>'
            "250 employees · Cloud-hosted · ISO/IEC 27001 readiness</div>",
            unsafe_allow_html=True,
        )
        st.markdown('<div class="side-label">Workspaces</div>', unsafe_allow_html=True)
        page = st.radio("Workspace", NAV_ITEMS, key="nav", label_visibility="collapsed")

        st.markdown('<div class="side-label">Persona &amp; access</div>', unsafe_allow_html=True)
        personas = db.query("SELECT name, role, title FROM users WHERE is_persona = 1 ORDER BY id")
        by_name = {row["name"]: row for row in personas}
        names = [row["name"] for row in personas]
        if st.session_state.get("persona_select") not in names:
            st.session_state["persona_select"] = names[0] if names else DEFAULT_PERSONA
        selected = st.selectbox(
            "Act as", names, key="persona_select",
            format_func=lambda name: f"{name} · {by_name.get(name, {}).get('role', '')}",
            label_visibility="collapsed",
        )
        st.session_state["persona"] = selected
        persona = by_name.get(selected, {})
        st.session_state["persona_role"] = persona.get("role", "GRC Analyst")
        st.markdown(
            f'<div class="side-foot"><b style="color:#E2E8F0;">{ui.esc(persona.get("title") or "")}</b><br>'
            f'{ui.esc(PERSONA_HELP.get(persona.get("role", ""), ""))}</div>',
            unsafe_allow_html=True,
        )

        st.markdown(
            '<div class="side-label">Demo environment</div>'
            '<div class="side-foot">Fictional company and data. SQLite database, Python, Streamlit, Pandas, Plotly and ReportLab.<br>'
            "RISKOPS v1.0 · 7 integrated modules</div>",
            unsafe_allow_html=True,
        )
    return page


def _dispatch(page: str) -> None:
    from modules import (
        audit_management,
        compliance,
        dashboard,
        policy_management,
        remediation,
        risk_assessment,
        vendor_management,
    )

    routes = {
        NAV_ITEMS[0]: dashboard.render,
        NAV_ITEMS[1]: risk_assessment.render,
        NAV_ITEMS[2]: compliance.render,
        NAV_ITEMS[3]: vendor_management.render,
        NAV_ITEMS[4]: audit_management.render,
        NAV_ITEMS[5]: policy_management.render,
        NAV_ITEMS[6]: remediation.render,
    }
    routes.get(page, dashboard.render)()


def main() -> None:
    ui.inject_css()
    try:
        db.ensure_db_ready()
    except Exception as exc:  # surface seed/database problems clearly
        st.error(f"RISKOPS could not initialise the database: {exc}")
        st.stop()
    _init_state()
    page = _sidebar()
    ui.consume_flash()
    _dispatch(page)


if __name__ == "__main__":
    main()
