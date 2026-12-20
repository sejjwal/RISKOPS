"""01 - Risk Assessment & Risk Register."""
from __future__ import annotations

from datetime import date, timedelta

import pandas as pd
import streamlit as st

from core import charts, ui
from core import workflows as wf
from core.auth import can, current_user
from core.metrics import get_metrics
from core.scoring import (
    RISK_CATEGORIES,
    RISK_RESPONSES,
    outside_appetite,
    rate_risk,
)
from database import db

IMPORT_COLUMNS = [
    "title", "description", "category", "asset", "owner", "department", "likelihood", "impact",
    "residual_likelihood", "residual_impact", "risk_response", "treatment_summary", "target_date", "review_date",
]


def _metric_tone(level: str) -> str:
    return {"Critical": "red", "High": "amber", "Medium": "amber", "Low": "green"}.get(level, "grey")


def _as_date(value) -> date | None:
    if value in (None, ""):
        return None
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def _date_value(value) -> date:
    return _as_date(value) or date.today()


def _clean_cell(value):
    if value is None:
        return ""
    if isinstance(value, float) and pd.isna(value):
        return ""
    return str(value).strip()



def _import_rows(df: pd.DataFrame, user: dict) -> tuple[int, list[str]]:
    imported, errors = 0, []
    for index, raw in df.iterrows():
        row = {k: _clean_cell(v) for k, v in raw.items()}
        row_number = index + 2
        if not any(row.values()):
            continue
        try:
            data = {
                "title": row.get("title", ""),
                "description": row.get("description", ""),
                "category": row.get("category", ""),
                "asset": row.get("asset", ""),
                "owner": row.get("owner", ""),
                "department": row.get("department", ""),
                "likelihood": int(float(row.get("likelihood", ""))),
                "impact": int(float(row.get("impact", ""))),
                "residual_likelihood": int(float(row.get("residual_likelihood", row.get("likelihood", "")))),
                "residual_impact": int(float(row.get("residual_impact", row.get("impact", "")))),
                "risk_response": row.get("risk_response", "") or "Mitigate",
                "treatment_summary": row.get("treatment_summary", ""),
                "target_date": row.get("target_date", "") or None,
                "review_date": row.get("review_date", "") or None,
            }
            for field in ("target_date", "review_date"):
                if data[field]:
                    date.fromisoformat(data[field][:10])
            wf.add_risk(data, user=user)
            imported += 1
        except Exception as exc:  # row-level import feedback
            errors.append(f"Row {row_number}: {exc}")
    return imported, errors


def _render_detail(risk: dict, users: list[dict], user: dict) -> None:
    all_risks = db.query("SELECT risk_id FROM risks")
    with st.container(border=True):
        ui.detail_title(
            f"{risk['risk_id']} — {risk['title']}",
            meta=f"{risk['category']}  ·  Owner: {risk['owner']}  ·  {risk.get('asset') or 'No asset recorded'}",
            badges=[
                ui.level_badge(risk["inherent_level"]),
                ui.badge(f"Residual: {risk['residual_level']}", ui.level_tone(risk["residual_level"])),
                ui.status_badge(risk["status"]),
                ui.acceptance_badge(risk["acceptance_status"]),
                ui.badge(risk["risk_response"], "navy"),
            ],
        )
        left, right = st.columns([1.55, 1.0], gap="large")
        with left:
            st.markdown(f"**Description**  \n{risk['description'] or 'No description recorded.'}")
            ui.kv_grid([
                ("Asset / process", risk.get("asset") or "—"),
                ("Department", risk.get("department") or "—"),
                ("Treatment target date", risk.get("target_date") or "—"),
                ("Next review date", risk.get("review_date") or "—"),
                ("Created", str(risk.get("created_at") or "")[:10]),
                ("Last updated", str(risk.get("updated_at") or "")[:16]),
            ])
            st.markdown("**Treatment plan summary**")
            callout_tone = "warn" if risk["status"] == "Open" and not risk.get("treatment_summary") else "neutral"
            ui.callout("Planned response", risk.get("treatment_summary") or "No treatment summary recorded. Add a plan before requesting risk acceptance.", callout_tone)
        with right:
            c1, c2 = st.columns(2)
            with c1:
                st.markdown(ui.metric_card(
                    "Inherent risk", risk["inherent_score"],
                    f"{risk['inherent_level']} · L{risk['likelihood']} × I{risk['impact']}",
                    _metric_tone(risk["inherent_level"]),
                ), unsafe_allow_html=True)
            with c2:
                st.markdown(ui.metric_card(
                    "Residual risk", risk["residual_score"],
                    f"{risk['residual_level']} · L{risk['residual_likelihood']} × I{risk['residual_impact']}",
                    _metric_tone(risk["residual_level"]),
                ), unsafe_allow_html=True)
            if outside_appetite(risk):
                ui.callout("Outside risk appetite", "Residual risk is High or Critical. Keep a treatment plan and a CISO-approved acceptance before closing or accepting this exposure.", "bad")
            elif risk["status"] == "Accepted":
                ui.callout("Accepted risk", f"Approved by {risk.get('approved_by') or 'CISO'} on {str(risk.get('approved_at') or '')[:10] or '—'}.", "good")
            else:
                ui.callout("Within risk appetite", "Residual risk is Low or Medium and can be monitored with a named owner.", "good")

            # Acceptance workflow -------------------------------------------------
            can_request = can("manage_risks", user=user) or can("edit_own_risk", owner=risk["owner"], user=user)
            if risk["acceptance_status"] == "Pending":
                if can("approve_risk", user=user):
                    ui.callout("CISO decision required", "Approve to set the risk status to Accepted, or reject to send it back for treatment.", "warn")
                    note = st.text_area("Decision rationale", key=f"risk_acc_note_{risk['risk_id']}", placeholder="Record the basis for the decision...", height=80)
                    b1, b2 = st.columns(2)
                    if b1.button("Approve acceptance", type="primary", key=f"risk_acc_approve_{risk['risk_id']}", use_container_width=True):
                        ui.try_action(wf.decide_risk_acceptance, f"Risk acceptance approved for {risk['risk_id']}.", risk["risk_id"], "approve", note, user=user)
                    if b2.button("Reject acceptance", key=f"risk_acc_reject_{risk['risk_id']}", use_container_width=True):
                        ui.try_action(wf.decide_risk_acceptance, f"Risk acceptance rejected for {risk['risk_id']}.", risk["risk_id"], "reject", note, user=user)
                else:
                    ui.callout("Awaiting CISO decision", "A risk acceptance request is pending. Sign in as Priya Raman (CISO) to approve or reject it.", "warn")
            elif risk["status"] not in ("Accepted", "Closed") and risk["acceptance_status"] != "Pending" and can_request:
                if st.button("Request CISO risk acceptance", key=f"risk_acc_request_{risk['risk_id']}", use_container_width=True):
                    ui.try_action(wf.request_risk_acceptance, f"Risk acceptance requested for {risk['risk_id']}.", risk["risk_id"], user=user)
                st.caption("Use this when the business chooses to accept the residual exposure. A treatment summary is required.")
            elif risk["acceptance_status"] == "Rejected":
                ui.callout("Acceptance rejected", f"Rejected by {risk.get('approved_by') or 'CISO'}. Continue treatment or submit a revised request.", "bad")

        # Linked remediation actions ---------------------------------------------
        st.markdown('<div class="divider"></div>', unsafe_allow_html=True)
        actions = db.query(
            "SELECT * FROM remediation_actions WHERE source_type='Risk' AND source_ref=? ORDER BY action_ref",
            (risk["risk_id"],),
        )
        ui.section_head("Linked treatment actions", f"{len(actions)} action(s) linked from the remediation register")
        if actions:
            for a in actions:
                cols = st.columns([0.55, 2.2, 0.9, 0.7, 1.0, 0.8, 0.8])
                cols[0].markdown(f"**{a['action_ref']}**")
                cols[1].markdown(a["title"])
                cols[2].caption(a["owner"])
                cols[3].markdown(ui.priority_badge(a["priority"]), unsafe_allow_html=True)
                cols[4].markdown(ui.progress_html(a["progress"]), unsafe_allow_html=True)
                cols[5].markdown(ui.status_badge(a["status"]), unsafe_allow_html=True)
                cols[6].caption(a["due_date"] or "—")
        else:
            ui.empty_state("No treatment actions are linked yet. Add one below so the plan has an owner and a due date.")

        if can("manage_remediation", user=user):
            with st.expander("Add a treatment action for this risk"):
                with st.form(f"add_risk_action_{risk['risk_id']}"):
                    a_title = st.text_input("Action title", placeholder="Example: Implement quarterly privileged access review")
                    a_desc = st.text_area("Action detail", placeholder="What will be done, and how will completion be evidenced?", height=75)
                    ac1, ac2, ac3 = st.columns(3)
                    owner_names = [u["name"] for u in users]
                    a_owner = ac1.selectbox("Action owner", owner_names, index=owner_names.index(risk["owner"]) if risk["owner"] in owner_names else 0)
                    a_priority = ac2.selectbox("Priority", ["Critical", "High", "Medium", "Low"], index={"Critical": 0, "High": 1, "Medium": 2, "Low": 3}.get(risk["residual_level"], 2))
                    default_due = _as_date(risk.get("target_date")) or (date.today() + timedelta(days=30))
                    a_due = ac3.date_input("Due date", value=default_due)
                    submitted = st.form_submit_button("Add action", type="primary")
                    if submitted:
                        data = {
                            "title": a_title, "description": a_desc, "source_type": "Risk", "source_ref": risk["risk_id"],
                            "owner": a_owner, "priority": a_priority, "due_date": a_due.isoformat(),
                        }
                        ui.try_action(wf.create_action, f"Treatment action created for {risk['risk_id']}.", data, user=user)

        # Edit form ---------------------------------------------------------------
        can_edit = can("manage_risks", user=user) or can("edit_own_risk", owner=risk["owner"], user=user)
        if can_edit:
            with st.expander("Edit assessment, treatment plan or status"):
                with st.form(f"edit_risk_{risk['risk_id']}"):
                    e_title = st.text_input("Risk title", value=risk["title"])
                    e_desc = st.text_area("Description", value=risk["description"] or "", height=85)
                    ec1, ec2, ec3 = st.columns(3)
                    e_category = ec1.selectbox("Category", RISK_CATEGORIES, index=RISK_CATEGORIES.index(risk["category"]) if risk["category"] in RISK_CATEGORIES else 0)
                    owner_names = [u["name"] for u in users]
                    e_owner = ec2.selectbox("Risk owner", owner_names, index=owner_names.index(risk["owner"]) if risk["owner"] in owner_names else 0)
                    e_department = ec3.text_input("Department", value=risk.get("department") or "")
                    e_asset = st.text_input("Asset or process affected", value=risk.get("asset") or "")
                    st.caption("Scores use a 1–5 scale. Residual risk cannot be higher than inherent risk.")
                    sc1, sc2, sc3, sc4 = st.columns(4)
                    e_l = sc1.selectbox("Likelihood", [1, 2, 3, 4, 5], index=int(risk["likelihood"]) - 1)
                    e_i = sc2.selectbox("Impact", [1, 2, 3, 4, 5], index=int(risk["impact"]) - 1)
                    e_rl = sc3.selectbox("Residual likelihood", [1, 2, 3, 4, 5], index=int(risk["residual_likelihood"]) - 1)
                    e_ri = sc4.selectbox("Residual impact", [1, 2, 3, 4, 5], index=int(risk["residual_impact"]) - 1)
                    if e_rl * e_ri > e_l * e_i:
                        st.warning("Residual score would be higher than inherent score. Reduce residual likelihood or impact.")
                    tc1, tc2, tc3 = st.columns(3)
                    e_response = tc1.selectbox("Response", RISK_RESPONSES, index=RISK_RESPONSES.index(risk["risk_response"]) if risk["risk_response"] in RISK_RESPONSES else 0)
                    status_options = ["Open", "In Treatment", "Monitoring", "Closed"] + (["Accepted"] if risk["status"] == "Accepted" else [])
                    e_status = tc2.selectbox("Status", status_options, index=status_options.index(risk["status"]) if risk["status"] in status_options else 0)
                    e_review = tc3.date_input("Next review date", value=_date_value(risk.get("review_date")))
                    e_target = st.date_input("Treatment target date", value=_date_value(risk.get("target_date")))
                    e_treatment = st.text_area("Treatment summary", value=risk.get("treatment_summary") or "", height=85)
                    st.caption("Residual risk above the appetite threshold needs a CISO-approved acceptance. Use the acceptance controls above to request it.")
                    submitted = st.form_submit_button("Save risk assessment", type="primary")
                    if submitted:
                        updates = {
                            "title": e_title, "description": e_desc, "category": e_category, "owner": e_owner,
                            "department": e_department, "asset": e_asset, "likelihood": e_l, "impact": e_i,
                            "residual_likelihood": e_rl, "residual_impact": e_ri, "risk_response": e_response,
                            "treatment_summary": e_treatment, "target_date": e_target.isoformat(),
                            "review_date": e_review.isoformat(), "status": e_status,
                        }
                        ui.try_action(wf.update_risk, f"{risk['risk_id']} updated.", risk["risk_id"], updates, user=user)
        else:
            st.caption(f"Signed in as {user['name']} ({user['title']}). Only the GRC Analyst, CISO or the named risk owner can edit this risk.")


def render() -> None:
    m = get_metrics()
    user = current_user()
    users = db.query("SELECT * FROM users ORDER BY is_persona DESC, id")
    risks = db.query("SELECT * FROM risks ORDER BY risk_id")
    users_for_owner = [u["name"] for u in users]

    ui.page_head(
        "Risk Assessment & Risk Register",
        "Identify organisational risks, score inherent and residual exposure, assign owners and track treatment. "
        "Scores use likelihood × impact on a 1–5 scale.",
        eyebrow="01 · Risk management",
        chips=[f"As of {m['as_of']}", "ISO/IEC 27001 clause 6.1", "5 × 5 matrix", "Risk appetite: residual High/Critical needs CISO approval"],
    )

    c1, c2, c3, c4, c5 = st.columns(5)
    with c1:
        st.markdown(ui.metric_card("Total risks", m["total_risks"], "Enterprise risk register", "navy", "◈"), unsafe_allow_html=True)
    with c2:
        st.markdown(ui.metric_card("Residual Critical / High", m["residual_critical_high"], f"Inherent: {m['inherent_critical_high']}", "red" if m["residual_critical_high"] else "green", "▲"), unsafe_allow_html=True)
    with c3:
        st.markdown(ui.metric_card("Outside risk appetite", m["outside_appetite"], "Residual score 10 or higher", "amber" if m["outside_appetite"] else "green", "◎"), unsafe_allow_html=True)
    with c4:
        st.markdown(ui.metric_card("Pending acceptance", len(m["pending_risk_acceptance"]), "Awaiting CISO decision", "blue", "✎"), unsafe_allow_html=True)
    with c5:
        st.markdown(ui.metric_card("Reviews due in 30 days", len(m["reviews_due_risks"]), "Open or overdue risk reviews", "teal", "◷"), unsafe_allow_html=True)

    tab_register, tab_heatmap, tab_new, tab_io = st.tabs(["Risk register", "Heat map & analytics", "New risk", "Import / export"])

    # ------------------------------------------------------------------ Register
    with tab_register:
        with st.container(border=True):
            f1, f2, f3, f4 = st.columns([2.2, 1.2, 1.2, 1.2])
            search = f1.text_input("Search risks", placeholder="Risk ID, title, owner, asset or category", key="risk_search", label_visibility="collapsed")
            categories = ["All categories"] + sorted({r["category"] for r in risks})
            statuses = ["All statuses"] + ["Open", "In Treatment", "Monitoring", "Accepted", "Closed"]
            levels = ["All residual levels", "Critical", "High", "Medium", "Low"]
            f_category = f2.selectbox("Category filter", categories, key="risk_filter_category", label_visibility="collapsed")
            f_status = f3.selectbox("Status filter", statuses, key="risk_filter_status", label_visibility="collapsed")
            f_level = f4.selectbox("Level filter", levels, key="risk_filter_level", label_visibility="collapsed")

            def _matches(risk: dict) -> bool:
                haystack = " ".join(str(risk.get(k) or "") for k in ("risk_id", "title", "owner", "asset", "category", "department")).lower()
                if search and search.lower().strip() not in haystack:
                    return False
                if f_category != "All categories" and risk["category"] != f_category:
                    return False
                if f_status != "All statuses" and risk["status"] != f_status:
                    return False
                if f_level != "All residual levels" and risk["residual_level"] != f_level:
                    return False
                return True

            filtered = sorted([r for r in risks if _matches(r)], key=lambda r: (-int(r["residual_score"]), -int(r["inherent_score"]), r["risk_id"]))
            st.caption(f"Showing {len(filtered)} of {len(risks)} risks. Residual scores are after current controls.")
            if filtered:
                table_df = pd.DataFrame([{
                    "Risk ID": r["risk_id"], "Risk": r["title"], "Category": r["category"], "Owner": r["owner"],
                    "Inherent": f"{r['inherent_score']} · {r['inherent_level']}",
                    "Residual": f"{r['residual_score']} · {r['residual_level']}",
                    "Response": r["risk_response"], "Status": r["status"], "Acceptance": r["acceptance_status"],
                    "Next review": r["review_date"] or "—",
                } for r in filtered])
                st.dataframe(
                    table_df, hide_index=True, use_container_width=True, height=min(460, 44 + 35 * len(table_df)),
                    column_config={
                        "Risk ID": st.column_config.TextColumn(width="small"),
                        "Risk": st.column_config.TextColumn(width="large"),
                        "Inherent": st.column_config.TextColumn(width="small"),
                        "Residual": st.column_config.TextColumn(width="small"),
                    },
                )
                export_df = pd.DataFrame(filtered)
                st.download_button(
                    "Download filtered register (CSV)", data=export_df.to_csv(index=False).encode("utf-8"),
                    file_name=f"nexora_risk_register_{date.today().isoformat()}.csv", mime="text/csv",
                    key="risk_export_filtered",
                )
            else:
                ui.empty_state("No risks match the current filters. Clear the search or change the filters.")
                st.dataframe(pd.DataFrame(columns=["Risk ID", "Risk", "Category", "Owner", "Inherent", "Residual", "Status"]), hide_index=True)

        st.markdown("")
        options = [f"{r['risk_id']} — {r['title']}" for r in risks]
        default_key = st.session_state.get("risk_select")
        if default_key not in options:
            st.session_state["risk_select"] = options[0] if options else None
        selected_label = st.selectbox("Inspect a risk record", options, key="risk_select", help="Choose a risk to open its full assessment, treatment plan and acceptance controls.")
        if selected_label:
            selected_id = selected_label.split(" — ", 1)[0]
            risk = next((r for r in risks if r["risk_id"] == selected_id), None)
            if risk:
                _render_detail(risk, users, user)

    # ------------------------------------------------------------------ Heat map
    with tab_heatmap:
        hm_left, hm_right = st.columns([1.6, 1.0], gap="large")
        with hm_left:
            with st.container(border=True):
                ui.section_head("Risk heat map", "Likelihood × impact cells with risk IDs")
                mode_label = st.radio("Score view", ["Residual risk", "Inherent risk"], horizontal=True, key="risk_heat_mode")
                mode = "Residual" if mode_label == "Residual risk" else "Inherent"
                st.plotly_chart(charts.risk_heatmap_fig(risks, mode), use_container_width=True, config=charts.CHART_CONFIG)
                st.caption("Green = Low (1–4) · Yellow = Medium (5–9) · Orange = High (10–14) · Red = Critical (15–25)")
        with hm_right:
            with st.container(border=True):
                ui.section_head("Residual risk by band")
                st.plotly_chart(charts.risk_level_donut(risks), use_container_width=True, config=charts.CHART_CONFIG)
            with st.container(border=True):
                ui.section_head("Category exposure")
                cat_df = pd.DataFrame([{
                    "Category": r["category"],
                    "Risks": 1,
                    "Residual High/Critical": 1 if r["residual_level"] in ("High", "Critical") else 0,
                    "Outside appetite": 1 if outside_appetite(r) else 0,
                } for r in risks])
                summary = cat_df.groupby("Category", as_index=False).sum().sort_values(["Residual High/Critical", "Risks"], ascending=False)
                st.dataframe(summary, hide_index=True, use_container_width=True, height=min(360, 42 + 35 * len(summary)))

    # ------------------------------------------------------------------ New risk
    with tab_new:
        if not can("manage_risks", user=user):
            ui.callout("Read-only persona", f"{user['name']} ({user['title']}) cannot create risks. Switch the persona to GRC Analyst or CISO in the sidebar to add a risk.", "warn")
        else:
            form_col, info_col = st.columns([1.65, 0.9], gap="large")
            with form_col:
                with st.container(border=True):
                    ui.section_head("Identify a new risk", "Required fields are validated before the risk enters the register")
                    with st.form("new_risk_form", clear_on_submit=False):
                        n_title = st.text_input("Risk title", placeholder="Example: Customer data exposed through misconfigured API")
                        n_desc = st.text_area("Description", placeholder="What could happen, how, and what would the impact be?", height=90)
                        c1, c2 = st.columns(2)
                        n_category = c1.selectbox("Category", RISK_CATEGORIES)
                        n_owner = c2.selectbox("Risk owner", users_for_owner, index=users_for_owner.index("Neha Kapoor") if "Neha Kapoor" in users_for_owner else 0)
                        c3, c4 = st.columns(2)
                        n_asset = c3.text_input("Asset or process affected", placeholder="Example: Customer API gateway")
                        n_department = c4.text_input("Department", value="IT Operations")
                        st.caption("Inherent score is assessed before controls. Residual score is the target exposure after the planned treatment.")
                        s1, s2, s3, s4 = st.columns(4)
                        n_l = s1.selectbox("Inherent likelihood", [1, 2, 3, 4, 5], index=2, help="1 = Rare, 5 = Almost certain")
                        n_i = s2.selectbox("Inherent impact", [1, 2, 3, 4, 5], index=2, help="1 = Insignificant, 5 = Severe")
                        n_rl = s3.selectbox("Residual likelihood", [1, 2, 3, 4, 5], index=1)
                        n_ri = s4.selectbox("Residual impact", [1, 2, 3, 4, 5], index=1)
                        inv_score, inv_level = rate_risk(n_l, n_i)
                        res_score, res_level = rate_risk(n_rl, n_ri)
                        if res_score > inv_score:
                            st.warning(f"Residual score {res_score} would be higher than inherent score {inv_score}. Reduce residual likelihood or impact.")
                        else:
                            st.caption(f"Inherent: {inv_score} ({inv_level})  ·  Residual: {res_score} ({res_level})  ·  Residual High/Critical needs CISO acceptance before it can be accepted.")
                        t1, t2, t3 = st.columns(3)
                        n_response = t1.selectbox("Risk response", RISK_RESPONSES)
                        n_target = t2.date_input("Treatment target date", value=date.today() + timedelta(days=30))
                        n_review = t3.date_input("Next review date", value=date.today() + timedelta(days=90))
                        n_treatment = st.text_area("Treatment summary", placeholder="How will the risk be treated? Name the controls or actions.", height=80)
                        submitted = st.form_submit_button("Create risk", type="primary")
                        if submitted:
                            data = {
                                "title": n_title, "description": n_desc, "category": n_category, "asset": n_asset,
                                "owner": n_owner, "department": n_department, "likelihood": n_l, "impact": n_i,
                                "residual_likelihood": n_rl, "residual_impact": n_ri, "risk_response": n_response,
                                "treatment_summary": n_treatment, "target_date": n_target.isoformat(),
                                "review_date": n_review.isoformat(),
                            }
                            try:
                                new_id = wf.add_risk(data, user=user)
                            except (ValueError, PermissionError) as exc:
                                st.error(str(exc))
                            else:
                                st.session_state["risk_select"] = f"{new_id} — {n_title.strip()}"
                                ui.flash("success", f"{new_id} added to the risk register. Open the Risk register tab to review it.")
                                st.rerun()
            with info_col:
                with st.container(border=True):
                    ui.section_head("Scoring guide")
                    guide = pd.DataFrame([
                        ["Low", "1–4", "Accept and monitor"],
                        ["Medium", "5–9", "Treat where practical; monitor"],
                        ["High", "10–14", "Outside appetite; treatment plan and CISO oversight"],
                        ["Critical", "15–25", "Outside appetite; immediate treatment and escalation"],
                    ], columns=["Band", "Score", "Expected action"])
                    st.dataframe(guide, hide_index=True, use_container_width=True)
                    st.caption("Score = likelihood × impact. Inherent is before controls; residual is after current controls. Residual cannot exceed inherent.")
                with st.container(border=True):
                    ui.section_head("Good risk statements")
                    st.markdown(
                        "- **Cause → event → effect.** Say what could happen and why it matters.\n"
                        "- **One owner.** A named person is accountable, not a team.\n"
                        "- **Specific asset.** Name the system, data set or process.\n"
                        "- **Testable treatment.** Link actions with an owner and due date.\n"
                        "- **Honest residual.** Do not reduce residual until the control is operating and evidenced."
                    )

    # ------------------------------------------------------------------ Import / export
    with tab_io:
        summary = st.session_state.pop("_risk_import_summary", None)
        if summary:
            imported, errors = summary
            if imported:
                st.success(f"Imported {imported} risk(s) into the register.")
            if errors:
                st.error("Some rows were not imported:\n\n" + "\n".join(f"- {e}" for e in errors[:20]))
        io_left, io_right = st.columns([1, 1.25], gap="large")
        with io_left:
            with st.container(border=True):
                ui.section_head("Export", "Download the register for analysis or offline review")
                full_df = pd.DataFrame(risks)
                st.download_button(
                    "Download full risk register (CSV)", data=full_df.to_csv(index=False).encode("utf-8"),
                    file_name=f"nexora_risk_register_full_{date.today().isoformat()}.csv", mime="text/csv",
                    type="primary", key="risk_export_full",
                )
                template = pd.DataFrame([{
                    "title": "Example: Third-party API key exposed in a public repository",
                    "description": "An API key with production access could be discovered and misused by an external party.",
                    "category": "Cloud Security", "asset": "Payment gateway integration", "owner": "Neha Kapoor",
                    "department": "IT Operations", "likelihood": 3, "impact": 4, "residual_likelihood": 2,
                    "residual_impact": 3, "risk_response": "Mitigate",
                    "treatment_summary": "Move keys to the secrets manager and rotate exposed credentials.",
                    "target_date": (date.today() + timedelta(days=30)).isoformat(),
                    "review_date": (date.today() + timedelta(days=90)).isoformat(),
                }])
                st.download_button(
                    "Download import template (CSV)", data=template.to_csv(index=False).encode("utf-8"),
                    file_name="risk_import_template.csv", mime="text/csv", key="risk_template_download",
                )
                st.caption("Exports include all risk fields. The import template shows the accepted columns and one example row.")
        with io_right:
            with st.container(border=True):
                ui.section_head("Import risks from CSV", "Rows are validated one by one; invalid rows are reported and skipped")
                upload = st.file_uploader("Upload a risk register CSV", type=["csv"], key="risk_csv_uploader")
                st.caption("Required columns: title, category, owner, likelihood, impact. Optional: description, asset, department, residual_likelihood, residual_impact, risk_response, treatment_summary, target_date, review_date.")
                if upload is not None:
                    try:
                        raw_df = pd.read_csv(upload)
                        raw_df.columns = [str(c).strip().lower() for c in raw_df.columns]
                    except Exception as exc:
                        st.error(f"Could not read the CSV file: {exc}")
                    else:
                        st.caption(f"{len(raw_df)} row(s) found in {upload.name}.")
                        st.dataframe(raw_df.head(8), hide_index=True, use_container_width=True)
                        if st.button("Validate and import valid rows", type="primary", key="risk_import_button", disabled=not can("manage_risks", user=user)):
                            required = {"title", "category", "owner", "likelihood", "impact"}
                            missing = sorted(required - set(raw_df.columns))
                            if missing:
                                st.session_state["_risk_import_summary"] = (0, [f"Missing required column(s): {', '.join(missing)}."])
                                st.rerun()
                            imported, errors = _import_rows(raw_df, user)
                            if imported:
                                db.log_action("Risk register imported", "Risk", upload.name, {"imported": imported, "skipped": len(errors)}, user_name=user["name"], role=user["role"])
                            st.session_state["_risk_import_summary"] = (imported, errors)
                            st.rerun()
                        if not can("manage_risks", user=user):
                            st.caption("Only GRC Analyst or CISO can import risks. Export is available to all personas.")
