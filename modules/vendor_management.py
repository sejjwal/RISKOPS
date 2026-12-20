"""04 - Vendor Risk Management: onboarding, weighted security questionnaire, findings and risk acceptance."""
from __future__ import annotations

from datetime import date, timedelta

import pandas as pd
import streamlit as st

from core import ui
from core import workflows as wf
from core.auth import can, current_user
from core.metrics import get_metrics
from core.scoring import (
    CRITICALITY_OPTIONS,
    DATA_ACCESS_OPTIONS,
    RESPONSE_OPTIONS,
    VENDOR_STATUSES,
    days_until,
    inherent_vendor_risk,
)
from database import db

ACTIVE_EXCLUDED = ("Offboarded",)
RATING_TONE = {"Critical": "red", "High": "amber", "Medium": "amber", "Low": "green"}


def _score(value) -> str:
    return "Not assessed" if value is None else f"{float(value):.1f}%"


def _vendor_options(vendors: list[dict], include_offboarded: bool = True) -> list[str]:
    return [f"{v['vendor_id']} — {v['name']}" for v in vendors if include_offboarded or v["onboarding_status"] not in ACTIVE_EXCLUDED]


def _current_vendor(vendors: list[dict], selected_label: str | None) -> dict | None:
    if not selected_label:
        return None
    vendor_id = selected_label.split(" — ", 1)[0]
    return next((v for v in vendors if v["vendor_id"] == vendor_id), None)


def _render_register_detail(vendor: dict, answers: list[dict], vendor_findings: list[dict], users: list[dict], user: dict) -> None:
    vendor_actions: dict[str, dict] = {}
    for row in db.query("SELECT * FROM remediation_actions WHERE source_type='Vendor' ORDER BY action_ref"):
        vendor_actions.setdefault(row["source_ref"], row)
    with st.container(border=True):
        badges = [
            ui.badge(f"Inherent: {vendor['inherent_risk']}", ui.level_tone(vendor["inherent_risk"])),
            ui.status_badge(vendor["onboarding_status"]),
            ui.acceptance_badge(vendor["acceptance_status"]),
        ]
        if vendor.get("risk_rating"):
            badges.append(ui.badge(f"Residual: {vendor['risk_rating']}", ui.level_tone(vendor["risk_rating"])))
        else:
            badges.append(ui.badge("Not assessed", "grey"))
        ui.detail_title(
            f"{vendor['vendor_id']} — {vendor['name']}",
            meta=f"{vendor['category']}  ·  {vendor.get('country') or 'Country not recorded'}  ·  Contact: {vendor.get('contact_name') or '—'} ({vendor.get('contact_email') or '—'})",
            badges=badges,
        )
        left, right = st.columns([1.5, 1.0], gap="large")
        with left:
            st.markdown(f"**Service description**  \n{vendor.get('service_description') or 'No description recorded.'}")
            ui.kv_grid([
                ("Data access", vendor["data_access"]),
                ("Business criticality", vendor["criticality"]),
                ("Inherent risk", vendor["inherent_risk"]),
                ("Onboarding status", vendor["onboarding_status"]),
                ("Last assessed", vendor.get("assessment_date") or "Not assessed"),
                ("Next reassessment", vendor.get("reassessment_date") or "Not scheduled"),
                ("Approved by", vendor.get("approved_by") or "—"),
                ("Approved at", str(vendor.get("approved_at") or "—")[:10]),
            ])
            st.markdown("**Relationship notes**")
            st.caption(vendor.get("notes") or "No relationship notes recorded.")
            if vendor.get("acceptance_justification"):
                tone = "warn" if vendor["acceptance_status"] == "Pending" else ("good" if vendor["acceptance_status"] == "Approved" else "bad")
                ui.callout(f"Risk acceptance position — {vendor['acceptance_status']}", vendor["acceptance_justification"], tone)
        with right:
            c1, c2 = st.columns(2)
            with c1:
                st.markdown(ui.metric_card("Inherent risk", vendor["inherent_risk"], f"{vendor['criticality']} criticality × {vendor['data_access']}", RATING_TONE.get(vendor["inherent_risk"], "grey")), unsafe_allow_html=True)
            with c2:
                rating = vendor.get("risk_rating") or "Not assessed"
                st.markdown(ui.metric_card(
                    "Residual vendor risk", _score(vendor.get("risk_score")),
                    f"{rating} rating · Security score {_score(vendor.get('security_score'))}",
                    RATING_TONE.get(rating, "grey"),
                ), unsafe_allow_html=True)
            if not vendor.get("risk_rating"):
                ui.callout("Assessment not started", "Complete the 16-question security assessment in the Onboarding assessment tab before making an onboarding decision.", "warn")
            elif vendor["onboarding_status"] == "Offboarded":
                ui.callout("Vendor offboarded", "Access has been removed and the vendor is retained for audit history. No new assessment or approval is allowed.", "neutral")
            elif vendor["acceptance_status"] == "Pending":
                if can("approve_vendor", user=user):
                    ui.callout("CISO decision required", "Approve sets the vendor to Conditional. Reject sets the vendor to Rejected.", "warn")
                    note = st.text_area("Decision rationale", key=f"vendor_acc_note_{vendor['vendor_id']}", placeholder="Record the basis for the decision...", height=75)
                    b1, b2 = st.columns(2)
                    if b1.button("Approve conditional", type="primary", key=f"vendor_acc_approve_{vendor['vendor_id']}", use_container_width=True):
                        ui.try_action(wf.decide_vendor_acceptance, f"Risk acceptance approved for {vendor['vendor_id']}. Vendor set to Conditional.", vendor["vendor_id"], "approve", note, user=user)
                    if b2.button("Reject request", key=f"vendor_acc_reject_{vendor['vendor_id']}", use_container_width=True):
                        ui.try_action(wf.decide_vendor_acceptance, f"Risk acceptance rejected for {vendor['vendor_id']}.", vendor["vendor_id"], "reject", note, user=user)
                else:
                    ui.callout("Awaiting CISO decision", "A risk acceptance request is pending. Sign in as Priya Raman (CISO) to approve or reject it.", "warn")
            elif can("manage_vendors", user=user):
                if vendor["risk_rating"] in ("Low", "Medium") and vendor["onboarding_status"] in ("Prospect", "Due Diligence", "Rejected"):
                    ui.callout("Within approval authority", f"Residual risk is {vendor['risk_rating']} and within Nexora's risk appetite. The GRC team or CISO can approve this vendor.", "good")
                    if st.button("Approve vendor", type="primary", key=f"vendor_approve_{vendor['vendor_id']}", use_container_width=True):
                        ui.try_action(wf.approve_vendor, f"{vendor['vendor_id']} approved.", vendor["vendor_id"], user=user)
                elif vendor["risk_rating"] in ("High", "Critical") and vendor["acceptance_status"] != "Approved":
                    ui.callout("CISO risk acceptance required", f"Residual risk is {vendor['risk_rating']} ({_score(vendor['risk_score'])}). Document the business justification and compensating controls, then request a CISO decision.", "warn")
                    justification = st.text_area(
                        "Business justification and compensating controls",
                        value=vendor.get("acceptance_justification") or "",
                        key=f"vendor_just_{vendor['vendor_id']}", height=85,
                        placeholder="Why is the vendor needed? What reduces the risk while the vendor remediates?",
                    )
                    if st.button("Request CISO risk acceptance", key=f"vendor_req_{vendor['vendor_id']}", use_container_width=True):
                        ui.try_action(wf.request_vendor_acceptance, f"Risk acceptance requested for {vendor['vendor_id']}.", vendor["vendor_id"], justification, user=user)
                elif vendor["acceptance_status"] == "Approved" and vendor["onboarding_status"] == "Conditional":
                    ui.callout("Conditional approval", f"Risk accepted by {vendor.get('approved_by') or 'CISO'} on {str(vendor.get('approved_at') or '')[:10]}. Reassess in line with the residual rating and track open findings to closure.", "good")
            elif vendor["onboarding_status"] == "Approved" and vendor["risk_rating"] in ("High", "Critical"):
                ui.callout("Action needed", "This approved vendor now has High or Critical residual risk. The GRC team must request CISO risk acceptance.", "bad")
            else:
                ui.callout("Read-only persona", f"{user['name']} ({user['title']}) cannot make onboarding decisions. Use Aarav Mehta (GRC Analyst) for assessment and approval within appetite, or Priya Raman (CISO) for risk acceptance.", "neutral")

            if can("manage_vendors", user=user) and vendor["onboarding_status"] not in ACTIVE_EXCLUDED and vendor["acceptance_status"] != "Pending":
                with st.expander("Reject, offboard or reassess this vendor"):
                    if vendor["onboarding_status"] != "Approved" or vendor["risk_rating"] in ("High", "Critical"):
                        with st.form(f"reject_vendor_{vendor['vendor_id']}"):
                            st.markdown("**Reject vendor**")
                            reject_note = st.text_area("Reason for rejection", height=72, key=f"reject_note_{vendor['vendor_id']}")
                            if st.form_submit_button("Reject vendor"):
                                ui.try_action(wf.reject_vendor, f"{vendor['vendor_id']} rejected.", vendor["vendor_id"], reject_note, user=user)
                    with st.form(f"offboard_vendor_{vendor['vendor_id']}"):
                        st.markdown("**Offboard vendor**")
                        offboard_note = st.text_area("Offboarding evidence or reason", height=72, key=f"offboard_note_{vendor['vendor_id']}", placeholder="Access removed, data deleted, deletion certificate received...")
                        if st.form_submit_button("Mark as offboarded"):
                            ui.try_action(wf.offboard_vendor, f"{vendor['vendor_id']} marked as offboarded.", vendor["vendor_id"], offboard_note, user=user)

        st.markdown('<div class="divider"></div>', unsafe_allow_html=True)
        q_left, q_right = st.columns([1.25, 1.0], gap="large")
        with q_left:
            ui.section_head("Security questionnaire responses", f"{len(answers)} of 16 questions answered")
            if answers:
                score_rows = [
                    [a["question_id"], a["category"], a["question"], a["weight"], a["response"]]
                    for a in answers
                ]
                adf = pd.DataFrame(score_rows, columns=["Q", "Category", "Question", "Weight", "Response"])
                st.dataframe(adf, hide_index=True, use_container_width=True, height=min(390, 44 + 35 * len(adf)), column_config={"Question": st.column_config.TextColumn(width="large")})
            else:
                ui.empty_state("No questionnaire responses yet. Start the assessment in the Onboarding assessment tab.")
        with q_right:
            ui.section_head("Vendor findings", f"{len(vendor_findings)} finding(s)")
            if vendor_findings:
                for finding in vendor_findings:
                    action = vendor_actions.get(finding["finding_id"])
                    with st.container(border=True):
                        ui.detail_title(
                            f"{finding['finding_id']} — {finding['title']}",
                            meta=f"Owner {finding.get('owner') or '—'} · Due {finding.get('due_date') or '—'}",
                            badges=[ui.badge(finding["severity"], ui.level_tone(finding["severity"])), ui.status_badge(finding["status"])],
                        )
                        st.caption(finding.get("recommendation") or finding.get("description") or "")
                        if action:
                            st.markdown(f"Linked action **{action['action_ref']}** · {action['status']} · {action['progress']}% · due {action.get('due_date') or '—'}", unsafe_allow_html=True)
            else:
                ui.empty_state("No findings are recorded for this vendor.")


def _render_assessment_tab(vendors: list[dict], user: dict) -> None:
    questions = db.query("SELECT * FROM questionnaire_questions ORDER BY question_id")
    active_vendors = [v for v in vendors if v["onboarding_status"] not in ACTIVE_EXCLUDED]
    if not active_vendors:
        ui.empty_state("No active vendors are available for assessment.")
        return
    options = _vendor_options(active_vendors, include_offboarded=False)
    if st.session_state.get("assess_vendor_select") not in options:
        default = next((o for o in options if "V-006" in o), options[0])
        st.session_state["assess_vendor_select"] = default
    selected_label = st.selectbox("Select a vendor to assess or reassess", options, key="assess_vendor_select")
    vendor = _current_vendor(vendors, selected_label)
    if not vendor:
        return
    existing_rows = db.query("SELECT * FROM vendor_questionnaires WHERE vendor_ref=? ORDER BY question_id", (vendor["vendor_id"],))
    existing = {row["question_id"]: row for row in existing_rows}
    counts = {opt: len([r for r in existing_rows if r["response"] == opt]) for opt in RESPONSE_OPTIONS}

    left, right = st.columns([1.65, 0.85], gap="large")
    with right:
        with st.container(border=True):
            ui.section_head("Current assessment")
            if vendor.get("risk_rating"):
                st.markdown(ui.metric_card("Security score", _score(vendor["security_score"]), "Weighted score, higher is better", "teal"), unsafe_allow_html=True)
                st.markdown(ui.metric_card("Risk score", _score(vendor["risk_score"]), f"{vendor['risk_rating']} residual vendor risk", RATING_TONE.get(vendor["risk_rating"], "grey")), unsafe_allow_html=True)
                st.caption(f"Answered: {len(existing_rows)} · Yes {counts['Yes']} · Partial {counts['Partial']} · No {counts['No']} · N/A {counts['N/A']}")
                st.caption(f"Last assessed {vendor.get('assessment_date') or '—'} · Next reassessment {vendor.get('reassessment_date') or '—'}")
                remaining = days_until(vendor.get("reassessment_date"))
                if remaining is not None:
                    st.caption("Reassessment overdue." if remaining < 0 else f"Reassessment due in {remaining} days." if remaining <= 30 else f"Reassessment in {remaining} days.")
                if vendor["risk_rating"] in ("High", "Critical"):
                    ui.callout("CISO acceptance needed", "High or Critical residual risk cannot be approved by the GRC team alone. After scoring, request CISO risk acceptance in the Vendor register tab.", "warn")
                else:
                    ui.callout("Within risk appetite", "Low or Medium residual risk can be approved by the GRC team after the assessment is saved.", "good")
            else:
                ui.callout("Not assessed yet", "Answer all 16 questions and save. The platform calculates the weighted security score, risk score and rating, and sets the next reassessment date.", "info")
                st.markdown(
                    "**How the score works**\n"
                    "- Yes = 100% of the question weight\n"
                    "- Partial = 50% of the weight\n"
                    "- No = 0%\n"
                    "- N/A = excluded from the denominator\n\n"
                    "Security score = earned weight ÷ applicable weight. Risk score = 100 − security score. "
                    "A new assessment is recommended every 180 days for High/Critical residual risk and every 365 days otherwise."
                )
        with st.container(border=True):
            ui.section_head("Vendor context")
            ui.kv_grid([
                ("Vendor", vendor["name"]),
                ("Inherent risk", vendor["inherent_risk"]),
                ("Data access", vendor["data_access"]),
                ("Status", vendor["onboarding_status"]),
            ])

    with left:
        with st.container(border=True):
            ui.section_head(f"Security questionnaire — {vendor['vendor_id']} {vendor['name']}", "16 weighted questions · select the answer supported by evidence")
            if not can("manage_vendors", user=user):
                ui.callout("Read-only persona", f"{user['name']} ({user['title']}) cannot save vendor assessments. Use Aarav Mehta (GRC Analyst) or Priya Raman (CISO).", "warn")
                if existing_rows:
                    st.dataframe(pd.DataFrame([{"Q": r["question_id"], "Category": r["category"], "Question": r["question"], "Weight": r["weight"], "Response": r["response"]} for r in existing_rows]), hide_index=True, use_container_width=True)
                return
            with st.form(f"vendor_assessment_form_{vendor['vendor_id']}"):
                categories: list[str] = []
                for q in questions:
                    if q["category"] not in categories:
                        categories.append(q["category"])
                responses: dict[str, str] = {}
                for category in categories:
                    st.markdown(f"**{category}**")
                    for q in [item for item in questions if item["category"] == category]:
                        cols = st.columns([4.0, 1.05])
                        cols[0].markdown(
                            f"<div class='q-card'><div class='q-cat'>{ui.esc(q['question_id'])} · Weight {q['weight']}</div>"
                            f"<div class='q-text'>{ui.esc(q['question'])}</div></div>",
                            unsafe_allow_html=True,
                        )
                        current = existing.get(q["question_id"], {}).get("response", "Partial")
                        responses[q["question_id"]] = cols[1].selectbox(
                            q["question_id"], RESPONSE_OPTIONS, index=RESPONSE_OPTIONS.index(current),
                            key=f"qresp_{vendor['vendor_id']}_{q['question_id']}", label_visibility="collapsed",
                        )
                submitted = st.form_submit_button("Save and score assessment", type="primary")
                if submitted:
                    try:
                        result = wf.save_vendor_assessment(vendor["vendor_id"], responses, {}, user=user)
                    except (ValueError, PermissionError) as exc:
                        st.error(str(exc))
                    else:
                        st.session_state["vendor_select"] = f"{vendor['vendor_id']} — {vendor['name']}"
                        ui.flash(
                            "success",
                            f"{vendor['vendor_id']} assessed: security score {result['security_score']:.1f}%, risk score {result['risk_score']:.1f}% ({result['risk_rating']}). Next reassessment {result['reassessment_date']}.",
                        )
                        st.rerun()


def _render_findings_tab(vendors: list[dict], user: dict) -> None:
    vendor_names = {v["vendor_id"]: v["name"] for v in vendors}
    findings = db.query("SELECT * FROM vendor_findings ORDER BY finding_id")
    actions = db.query("SELECT * FROM remediation_actions WHERE source_type='Vendor' ORDER BY action_ref")
    actions_by_finding: dict[str, list[dict]] = {}
    for action in actions:
        actions_by_finding.setdefault(action["source_ref"], []).append(action)

    open_findings = [f for f in findings if f["status"] != "Closed"]
    f1, f2, f3 = st.columns(3)
    with f1:
        st.markdown(ui.metric_card("Open vendor findings", len(open_findings), f"of {len(findings)} total findings", "red" if open_findings else "green", "▲"), unsafe_allow_html=True)
    with f2:
        st.markdown(ui.metric_card("High / Critical open", len([f for f in open_findings if f["severity"] in ("High", "Critical")]), "Need priority remediation", "amber", "◎"), unsafe_allow_html=True)
    with f3:
        st.markdown(ui.metric_card("Closed findings", len(findings) - len(open_findings), "Evidence accepted", "green", "✓"), unsafe_allow_html=True)

    if can("manage_vendors", user=user):
        active_vendors = [v for v in vendors if v["onboarding_status"] not in ACTIVE_EXCLUDED]
        with st.expander("Raise a new vendor finding"):
            if active_vendors:
                with st.form("new_vendor_finding_form", clear_on_submit=True):
                    vendor_options = _vendor_options(active_vendors)
                    vc1, vc2, vc3 = st.columns([1.5, 0.8, 0.8])
                    nf_vendor = vc1.selectbox("Vendor", vendor_options)
                    nf_severity = vc2.selectbox("Severity", ["Critical", "High", "Medium", "Low"], index=1)
                    owner_names = [u["name"] for u in db.query("SELECT * FROM users ORDER BY is_persona DESC, id")]
                    nf_owner = vc3.selectbox("Finding owner", owner_names, index=owner_names.index("Zoya Khan") if "Zoya Khan" in owner_names else 0)
                    nf_title = st.text_input("Finding title", placeholder="Example: Annual access review evidence not provided")
                    nc1, nc2 = st.columns([2.2, 0.8])
                    nf_desc = nc1.text_area("Finding description", placeholder="What was reviewed, what was found, and why does it matter?", height=75)
                    nf_due = nc2.date_input("Remediation due date", value=date.today() + timedelta(days=21))
                    nf_rec = st.text_area("Recommendation to the vendor", placeholder="What must the vendor do to resolve the finding?", height=70)
                    submitted = st.form_submit_button("Raise finding and create remediation action", type="primary")
                    if submitted:
                        data = {
                            "vendor_ref": nf_vendor.split(" — ", 1)[0], "title": nf_title, "description": nf_desc,
                            "recommendation": nf_rec, "severity": nf_severity, "owner": nf_owner,
                            "due_date": nf_due.isoformat(),
                        }
                        try:
                            finding_ref, action_ref = wf.add_vendor_finding(data, user=user)
                        except (ValueError, PermissionError) as exc:
                            st.error(str(exc))
                        else:
                            ui.flash("success", f"Vendor finding {finding_ref} raised. Linked remediation action {action_ref} created.")
                            st.rerun()
            else:
                ui.empty_state("No active vendors are available for a new finding.")
    else:
        st.caption(f"Signed in as {user['name']} ({user['title']}). GRC Analyst or CISO can raise vendor findings.")

    with st.container(border=True):
        ui.section_head("Vendor findings register", "Findings linked to supplier security assessments")
        ff1, ff2, ff3 = st.columns(3)
        f_status = ff1.selectbox("Status", ["All statuses", "Open", "In Remediation", "Closed"], key="vf_status", label_visibility="collapsed")
        f_severity = ff2.selectbox("Severity", ["All severities", "Critical", "High", "Medium", "Low"], key="vf_severity", label_visibility="collapsed")
        f_vendor = ff3.selectbox("Vendor", ["All vendors"] + _vendor_options(vendors), key="vf_vendor", label_visibility="collapsed")

        def _matches(f: dict) -> bool:
            if f_status != "All statuses" and f["status"] != f_status:
                return False
            if f_severity != "All severities" and f["severity"] != f_severity:
                return False
            if f_vendor != "All vendors" and f["vendor_ref"] != f_vendor.split(" — ", 1)[0]:
                return False
            return True

        filtered = [f for f in findings if _matches(f)]
        if filtered:
            fdf = pd.DataFrame([{
                "Finding": f["finding_id"], "Vendor": f"{f['vendor_ref']} — {vendor_names.get(f['vendor_ref'], '')}", "Finding title": f["title"],
                "Severity": f["severity"], "Status": f["status"], "Owner": f.get("owner") or "—",
                "Due": f.get("due_date") or "—", "Closed": f.get("closed_date") or "—",
            } for f in filtered])
            st.dataframe(fdf, hide_index=True, use_container_width=True, height=min(350, 44 + 35 * len(fdf)), column_config={"Finding title": st.column_config.TextColumn(width="large")})
        else:
            ui.empty_state("No vendor findings match the current filters.")

    st.markdown("")
    finding_options = [f"{f['finding_id']} — {f['title']}" for f in findings]
    if not finding_options:
        return
    if st.session_state.get("vf_select") not in finding_options:
        st.session_state["vf_select"] = finding_options[0]
    selected_label = st.selectbox("Inspect a vendor finding", finding_options, key="vf_select")
    finding_id = selected_label.split(" — ", 1)[0]
    finding = next((f for f in findings if f["finding_id"] == finding_id), None)
    if not finding:
        return
    with st.container(border=True):
        ui.detail_title(
            f"{finding['finding_id']} — {finding['title']}",
            meta=f"Vendor {finding['vendor_ref']} {vendor_names.get(finding['vendor_ref'], '')} · Owner {finding.get('owner') or '—'} · Due {finding.get('due_date') or '—'}",
            badges=[ui.badge(finding["severity"], ui.level_tone(finding["severity"])), ui.status_badge(finding["status"])],
        )
        left, right = st.columns([1.5, 1.0], gap="large")
        with left:
            st.markdown(f"**Finding**  \n{finding.get('description') or 'No description recorded.'}")
            st.markdown(f"**Recommendation to the vendor**  \n{finding.get('recommendation') or 'No recommendation recorded.'}")
            if finding.get("closed_date"):
                ui.callout("Closed", f"Closed on {finding['closed_date']}. Review the linked action evidence for the closure record.", "good")
        with right:
            linked = actions_by_finding.get(finding["finding_id"], [])
            ui.section_head("Linked remediation", f"{len(linked)} action(s)")
            if linked:
                for action in linked:
                    st.markdown(
                        f"**{action['action_ref']}** · {ui.status_badge(action['status'])}  \n{action['title']}  \n"
                        f"Owner {action['owner']} · Due {action.get('due_date') or '—'} · {action['progress']}% complete",
                        unsafe_allow_html=True,
                    )
                    st.markdown(ui.progress_html(action["progress"]), unsafe_allow_html=True)
            else:
                ui.empty_state("No linked remediation action.")
            st.caption("Mark the linked action Done in Remediation Tracking with completion evidence. The finding closes automatically when the action is done.")


def _render_new_vendor_tab(users: list[dict], user: dict) -> None:
    if not can("manage_vendors", user=user):
        ui.callout("Read-only persona", f"{user['name']} ({user['title']}) cannot add vendors. Use Aarav Mehta (GRC Analyst) or Priya Raman (CISO).", "warn")
        return
    left, right = st.columns([1.65, 0.9], gap="large")
    with left:
        with st.container(border=True):
            ui.section_head("Add a vendor to the register", "Start as Prospect. Complete the security assessment before any onboarding decision.")
            with st.form("new_vendor_form", clear_on_submit=True):
                nv_name = st.text_input("Vendor name", placeholder="Example: Northstar AI Labs")
                c1, c2 = st.columns(2)
                nv_category = c1.text_input("Category", placeholder="Example: AI Services, Payroll, Cloud Infrastructure")
                nv_country = c2.text_input("Country", placeholder="Example: India")
                nv_service = st.text_area("Service description", placeholder="What service will the vendor provide? What data will it touch?", height=75)
                c3, c4 = st.columns(2)
                nv_data = c3.selectbox("Data access", DATA_ACCESS_OPTIONS, index=3)
                nv_criticality = c4.selectbox("Business criticality", CRITICALITY_OPTIONS, index=2)
                st.caption(f"Indicative inherent risk for this combination: **{inherent_vendor_risk(nv_criticality, nv_data)}**. Inherent risk is recalculated when you select the final combination and submit.")
                c5, c6 = st.columns(2)
                nv_contact = c5.text_input("Vendor contact name", placeholder="Example: Maya Singh (Solutions Consultant)")
                nv_email = c6.text_input("Vendor contact email", placeholder="Example: maya.singh@example-ai.test")
                nv_notes = st.text_area("Relationship notes", placeholder="Business sponsor, proposed use, contract status...", height=70)
                submitted = st.form_submit_button("Add vendor", type="primary")
                if submitted:
                    data = {
                        "name": nv_name, "category": nv_category, "country": nv_country,
                        "service_description": nv_service, "data_access": nv_data, "criticality": nv_criticality,
                        "contact_name": nv_contact, "contact_email": nv_email, "notes": nv_notes,
                    }
                    try:
                        new_id = wf.create_vendor(data, user=user)
                    except (ValueError, PermissionError) as exc:
                        st.error(str(exc))
                    else:
                        st.session_state["vendor_select"] = f"{new_id} — {nv_name.strip()}"
                        st.session_state["assess_vendor_select"] = f"{new_id} — {nv_name.strip()}"
                        ui.flash("success", f"{new_id} added as a Prospect. Complete the security assessment before approval.")
                        st.rerun()
    with right:
        with st.container(border=True):
            ui.section_head("Inherent risk matrix")
            access_columns = DATA_ACCESS_OPTIONS
            matrix = pd.DataFrame(
                [[inherent_vendor_risk(crit, access) for access in access_columns] for crit in CRITICALITY_OPTIONS],
                columns=access_columns, index=CRITICALITY_OPTIONS,
            )
            st.dataframe(matrix, use_container_width=True)
            st.caption("Columns show data access sensitivity. Rows show business criticality.")
        with st.container(border=True):
            ui.section_head("Onboarding workflow")
            st.markdown(
                "1. **Add vendor** as Prospect.\n"
                "2. **Assess** with the 16-question security questionnaire.\n"
                "3. **Decide**: Low/Medium residual risk can be approved by GRC; High/Critical needs CISO risk acceptance and becomes Conditional.\n"
                "4. **Monitor**: reassess every 6–12 months and track findings as remediation actions.\n"
                "5. **Offboard**: remove access, confirm deletion and record the evidence."
            )


def render() -> None:
    m = get_metrics()
    user = current_user()
    users = db.query("SELECT * FROM users ORDER BY is_persona DESC, id")
    vendors = db.query("SELECT * FROM vendors ORDER BY vendor_id")

    ui.page_head(
        "Vendor Risk Management",
        "Assess third-party security before onboarding, score residual vendor risk, track findings and require CISO acceptance when a vendor falls outside risk appetite.",
        eyebrow="03 · Third-party risk",
        chips=[f"As of {m['as_of']}", "Weighted 16-question assessment", "Inherent risk matrix", "CISO risk acceptance", "Annual / six-monthly reassessment"],
    )

    c1, c2, c3, c4, c5 = st.columns(5)
    with c1:
        st.markdown(ui.metric_card("Active vendors", m["active_vendors"], f"{m['approved_vendors']} approved · {m['conditional_vendors']} conditional", "navy", "◈"), unsafe_allow_html=True)
    with c2:
        st.markdown(ui.metric_card("High / Critical residual", m["high_risk_vendor_count"], "Active assessed vendors", "red" if m["high_risk_vendor_count"] else "green", "▲"), unsafe_allow_html=True)
    with c3:
        st.markdown(ui.metric_card("Pending acceptances", len(m["pending_vendor_acceptance"]), "Awaiting CISO decision", "amber" if m["pending_vendor_acceptance"] else "green", "✎"), unsafe_allow_html=True)
    with c4:
        st.markdown(ui.metric_card("Open vendor findings", m["open_vendor_findings"], f"of {len(m['vendor_finding_list'])} total findings", "blue", "◎"), unsafe_allow_html=True)
    with c5:
        st.markdown(ui.metric_card("Reassessments due ≤ 30 days", len(m["vendor_reassessment_due"]), "Approved or conditional vendors", "teal", "◷"), unsafe_allow_html=True)

    tab_register, tab_assess, tab_findings, tab_new = st.tabs(["Vendor register", "Onboarding assessment", "Findings", "New vendor"])

    # ------------------------------------------------------------------ Register
    with tab_register:
        with st.container(border=True):
            f1, f2, f3, f4 = st.columns([2.2, 1.2, 1.25, 1.15])
            search = f1.text_input("Search vendors", placeholder="Vendor ID, name, service, category or contact", key="vendor_search", label_visibility="collapsed")
            f_category = f2.selectbox("Category", ["All categories"] + sorted({v["category"] for v in vendors}), key="vendor_filter_category", label_visibility="collapsed")
            f_status = f3.selectbox("Status", ["All statuses"] + VENDOR_STATUSES, key="vendor_filter_status", label_visibility="collapsed")
            f_rating = f4.selectbox("Residual rating", ["All ratings", "Critical", "High", "Medium", "Low", "Not assessed"], key="vendor_filter_rating", label_visibility="collapsed")

            def _matches(v: dict) -> bool:
                hay = " ".join(str(v.get(k) or "") for k in ("vendor_id", "name", "category", "service_description", "data_access", "contact_name")).lower()
                if search and search.lower().strip() not in hay:
                    return False
                if f_category != "All categories" and v["category"] != f_category:
                    return False
                if f_status != "All statuses" and v["onboarding_status"] != f_status:
                    return False
                if f_rating != "All ratings":
                    if f_rating == "Not assessed" and v.get("risk_rating"):
                        return False
                    if f_rating != "Not assessed" and v.get("risk_rating") != f_rating:
                        return False
                return True

            filtered = [v for v in vendors if _matches(v)]
            filtered.sort(key=lambda v: (v.get("risk_rating") is None, {"Critical": 0, "High": 1, "Medium": 2, "Low": 3}.get(v.get("risk_rating") or "", 9), v["vendor_id"]))
            st.caption(f"Showing {len(filtered)} of {len(vendors)} vendors. Residual rating comes from the scored security questionnaire, not from spend or brand.")
            if filtered:
                vdf = pd.DataFrame([{
                    "ID": v["vendor_id"], "Vendor": v["name"], "Category": v["category"], "Data access": v["data_access"],
                    "Inherent": v["inherent_risk"], "Security score": _score(v.get("security_score")),
                    "Risk score": _score(v.get("risk_score")), "Rating": v.get("risk_rating") or "Not assessed",
                    "Status": v["onboarding_status"], "Acceptance": v["acceptance_status"],
                    "Next reassessment": v.get("reassessment_date") or "—",
                } for v in filtered])
                st.dataframe(vdf, hide_index=True, use_container_width=True, height=min(420, 44 + 35 * len(vdf)),
                             column_config={"Vendor": st.column_config.TextColumn(width="medium"), "Category": st.column_config.TextColumn(width="small")})
                st.download_button("Download vendor register (CSV)", data=pd.DataFrame(vendors).to_csv(index=False).encode("utf-8"), file_name=f"nexora_vendor_register_{date.today().isoformat()}.csv", mime="text/csv", key="vendor_export")
            else:
                ui.empty_state("No vendors match the current filters.")

        st.markdown("")
        vendor_options = _vendor_options(vendors)
        if st.session_state.get("vendor_select") not in vendor_options:
            st.session_state["vendor_select"] = vendor_options[0] if vendor_options else None
        selected_label = st.selectbox("Inspect a vendor", vendor_options, key="vendor_select")
        selected = _current_vendor(vendors, selected_label)
        if selected:
            answers = db.query(
                "SELECT q.*, a.response FROM vendor_questionnaires a JOIN questionnaire_questions q ON q.question_id = a.question_id "
                "WHERE a.vendor_ref = ? ORDER BY q.question_id",
                (selected["vendor_id"],),
            )
            vendor_findings = db.query("SELECT * FROM vendor_findings WHERE vendor_ref=? ORDER BY finding_id", (selected["vendor_id"],))
            _render_register_detail(selected, answers, vendor_findings, users, user)

    with tab_assess:
        _render_assessment_tab(vendors, user)

    with tab_findings:
        _render_findings_tab(vendors, user)

    with tab_new:
        _render_new_vendor_tab(users, user)
