"""07 - Remediation Tracking: one register for risk, audit, vendor, control and policy actions."""
from __future__ import annotations

from datetime import date, timedelta

import pandas as pd
import streamlit as st

from core import charts, ui
from core import workflows as wf
from core.auth import can, current_user
from core.metrics import action_by_source, get_metrics
from core.scoring import action_overdue_days, days_until, is_due_soon, is_overdue
from database import db

FINAL_STATUSES = ("Done", "Closed", "Cancelled")
EDITABLE_STATUSES = ["Open", "In Progress", "Blocked", "Done", "Cancelled"]
SOURCE_OPTIONS = ["Risk", "Audit", "Vendor", "Control", "Policy", "Manual"]
OPEN_EXCLUDED = ("Done", "Closed", "Cancelled")


def _source_label(action: dict) -> str:
    if action["source_type"] == "Manual":
        return "Manual"
    return f"{wf.SOURCE_TYPE_LABEL.get(action['source_type'], action['source_type'])} {action['source_ref']}"


def _source_context(action: dict) -> tuple[str, str]:
    """Return (heading, body) for the linked source record."""
    stype, ref = action["source_type"], action["source_ref"]
    if stype == "Risk":
        row = db.query_one("SELECT * FROM risks WHERE risk_id=?", (ref,))
        if row:
            return f"Linked risk — {ref}", f"{row['title']} · Residual {row['residual_score']} ({row['residual_level']}) · Status {row['status']}"
    elif stype == "Audit":
        row = db.query_one("SELECT * FROM audit_findings WHERE finding_ref=?", (ref,))
        if row:
            return f"Linked audit finding — {ref}", f"{row['title']} · {row['classification']} ({row['severity']}) · Status {row['status']}"
    elif stype == "Vendor":
        row = db.query_one("SELECT * FROM vendor_findings WHERE finding_id=?", (ref,))
        if row:
            return f"Linked vendor finding — {ref}", f"{row['title']} · Vendor {row['vendor_ref']} · Severity {row['severity']} · Status {row['status']}"
    elif stype == "Control":
        row = db.query_one("SELECT * FROM controls WHERE control_id=?", (ref,))
        if row:
            return f"Linked compliance control — {ref}", f"{row['title']} · Status {row['status']} · Owner {row.get('owner') or '—'}"
    elif stype == "Policy":
        row = db.query_one("SELECT * FROM policies WHERE policy_ref=? ORDER BY id DESC LIMIT 1", (ref,))
        if row:
            return f"Linked policy — {ref}", f"{row['title']} v{row['version']} · Status {row['status']} · Owner {row['owner']}"
    return "Manual action", "This action is not linked to a source record."


def _timing_text(action: dict) -> str:
    if action["status"] in FINAL_STATUSES:
        return "Complete" if action["status"] in ("Done", "Closed") else "Cancelled"
    remaining = days_until(action.get("due_date"))
    if remaining is None:
        return "No due date"
    if remaining < 0:
        return f"{abs(remaining)} day{'s' if abs(remaining) != 1 else ''} overdue"
    if remaining == 0:
        return "Due today"
    return f"Due in {remaining} day{'s' if remaining != 1 else ''}"


def _timing_tone(action: dict) -> str:
    if action["status"] in FINAL_STATUSES:
        return "green" if action["status"] in ("Done", "Closed") else "grey"
    if is_overdue(action.get("due_date"), action["status"]):
        return "red"
    if is_due_soon(action.get("due_date"), action["status"], days=7):
        return "amber"
    return "blue"


def _sort_actions(actions: list[dict]) -> list[dict]:
    return sorted(actions, key=lambda a: (
        0 if a["status"] not in OPEN_EXCLUDED else 1,
        0 if is_overdue(a.get("due_date"), a["status"]) else 1,
        a.get("due_date") or "9999-12-31",
        a["action_ref"],
    ))


def _render_action_detail(action: dict, user: dict) -> None:
    updates = db.query(
        "SELECT * FROM remediation_updates WHERE action_ref=? ORDER BY created_at DESC, id DESC LIMIT 25",
        (action["action_ref"],),
    )
    with st.container(border=True):
        ui.detail_title(
            f"{action['action_ref']} — {action['title']}",
            meta=f"{_source_label(action)}  ·  Owner: {action['owner']}  ·  Due: {action.get('due_date') or '—'}  ·  {_timing_text(action)}",
            badges=[
                ui.priority_badge(action["priority"]),
                ui.status_badge(action["status"]),
                ui.badge(_timing_text(action), _timing_tone(action)),
                ui.badge(f"{action['progress']}% complete", "teal" if action["progress"] >= 75 else "blue"),
            ],
        )
        left, right = st.columns([1.45, 1.0], gap="large")
        with left:
            st.markdown(f"**Action detail**  \n{action.get('description') or 'No description recorded.'}")
            heading, body = _source_context(action)
            ui.callout(heading, body, "neutral")
            ui.kv_grid([
                ("Source record", _source_label(action)),
                ("Owner", action["owner"]),
                ("Priority", action["priority"]),
                ("Due date", action.get("due_date") or "—"),
                ("Created", str(action.get("created_at") or "")[:10]),
                ("Completed", action.get("completed_at") or "—"),
            ])
            st.markdown("**Completion evidence**")
            ui.callout(
                "Evidence recorded",
                action.get("completion_evidence") or "No completion evidence recorded yet. Evidence is required before an action can be marked Done.",
                "good" if action.get("completion_evidence") else "neutral",
            )
        with right:
            st.markdown(ui.metric_card(
                "Progress", f"{action['progress']}%", _timing_text(action),
                {"Open": "blue", "In Progress": "amber", "Blocked": "red", "Done": "green", "Closed": "green", "Cancelled": "grey"}.get(action["status"], "grey"),
            ), unsafe_allow_html=True)
            if action["status"] == "Blocked":
                ui.callout("Action blocked", "The owner recorded a blocker. Resolve it or escalate the action at the next GRC review.", "bad")
            elif action["status"] in ("Done", "Closed"):
                ui.callout("Completion workflow", "Vendor findings close when the action is marked Done. Audit findings move to Ready for Verification and close only after the Internal Auditor verifies the evidence.", "good")

            can_update = can("manage_remediation", user=user) or can("update_own_actions", owner=action["owner"], user=user)
            if action["status"] == "Closed":
                ui.callout("Closed action", "This action is locked because the linked finding was verified and closed by the Internal Auditor.", "neutral")
            elif can_update:
                with st.form(f"update_action_{action['action_ref']}"):
                    st.markdown("**Update progress**")
                    default_status = action["status"] if action["status"] in EDITABLE_STATUSES else "In Progress"
                    u_status = st.selectbox("Status", EDITABLE_STATUSES, index=EDITABLE_STATUSES.index(default_status), key=f"ua_status_{action['action_ref']}")
                    u_progress = st.slider("Progress (%)", 0, 100, int(action["progress"]), 5, key=f"ua_progress_{action['action_ref']}")
                    u_note = st.text_area("Progress note", placeholder="What changed since the last update? Required when status is Blocked.", height=75, key=f"ua_note_{action['action_ref']}")
                    u_evidence = st.text_area("Completion evidence", value=action.get("completion_evidence") or "", placeholder="Required when status is Done. Describe the evidence and where it is stored.", height=75, key=f"ua_evidence_{action['action_ref']}")
                    st.caption("Done requires 100% progress and completion evidence. Done on a vendor finding closes the finding. Done on an audit finding moves it to Ready for Verification.")
                    submitted = st.form_submit_button("Update action", type="primary")
                    if submitted:
                        ui.try_action(wf.update_action, f"{action['action_ref']} updated.", action["action_ref"], u_status, u_progress, u_note, u_evidence, user=user)
            else:
                ui.callout("Read-only for this persona", f"{user['name']} ({user['title']}) cannot update {action['action_ref']}. Only the action owner, GRC Analyst or CISO can update it.", "neutral")

        st.markdown('<div class="divider"></div>', unsafe_allow_html=True)
        ui.section_head("Update history", f"{len(updates)} most recent entries")
        if updates:
            timeline = ""
            for update in updates:
                when = str(update.get("created_at") or "")[:16]
                progress = f" · {update['progress']}%" if update.get("progress") is not None else ""
                status = f" · {update['status']}" if update.get("status") else ""
                timeline += (
                    f'<div class="timeline-item"><div class="timeline-date">{ui.esc(when)} · {ui.esc(update.get("updated_by") or "—")}{ui.esc(progress + status)}</div>'
                    f'<div class="timeline-text">{ui.esc(update.get("note") or "")}</div></div>'
                )
            st.markdown(timeline, unsafe_allow_html=True)
        else:
            ui.empty_state("No updates recorded for this action.")


def render() -> None:
    m = get_metrics()
    user = current_user()
    users = db.query("SELECT * FROM users ORDER BY is_persona DESC, id")
    owner_names = [u["name"] for u in users]
    actions = db.query("SELECT * FROM remediation_actions ORDER BY action_ref")
    actions_sorted = _sort_actions(actions)

    ui.page_head(
        "Remediation Tracking",
        "One action register for every risk treatment, audit corrective action, vendor finding, control gap and policy task. Owners update progress; overdue items are visible to management.",
        eyebrow="06 · Remediation",
        chips=[f"As of {m['as_of']}", "Risk · Audit · Vendor · Control · Policy", "Overdue and due-soon views", "Owner-scoped updates"],
    )

    c1, c2, c3, c4, c5 = st.columns(5)
    with c1:
        st.markdown(ui.metric_card("Open actions", m["open_actions"], f"of {m['total_actions']} total actions", "navy", "◈"), unsafe_allow_html=True)
    with c2:
        st.markdown(ui.metric_card("Overdue", m["overdue_actions"], "Past due date and not Done", "red" if m["overdue_actions"] else "green", "▲"), unsafe_allow_html=True)
    with c3:
        st.markdown(ui.metric_card("Due within 7 days", m["due_soon_actions"], "Open actions needing attention", "amber" if m["due_soon_actions"] else "green", "◷"), unsafe_allow_html=True)
    with c4:
        st.markdown(ui.metric_card("Average open progress", f"{m['avg_open_progress']}%", "Across open actions", "teal", "◐"), unsafe_allow_html=True)
    with c5:
        st.markdown(ui.metric_card("Completed", m["completed_actions"], "Done or Closed", "green", "✓"), unsafe_allow_html=True)

    tab_register, tab_attention, tab_new = st.tabs(["Action register", "Overdue & due soon", "New action"])

    # ------------------------------------------------------------------ Register
    with tab_register:
        with st.container(border=True):
            f1, f2, f3, f4, f5, f6 = st.columns([2.0, 1.1, 1.1, 1.0, 1.25, 0.85])
            search = f1.text_input("Search actions", placeholder="Action ref, title, owner or source ref", key="act_search", label_visibility="collapsed")
            f_source = f2.selectbox("Source", ["All sources"] + SOURCE_OPTIONS, key="act_source", label_visibility="collapsed")
            f_status = f3.selectbox("Status", ["All statuses", "Open", "In Progress", "Blocked", "Done", "Closed", "Cancelled"], key="act_status", label_visibility="collapsed")
            f_priority = f4.selectbox("Priority", ["All priorities", "Critical", "High", "Medium", "Low"], key="act_priority", label_visibility="collapsed")
            f_owner = f5.selectbox("Owner", ["All owners"] + owner_names, key="act_owner", label_visibility="collapsed")
            f_overdue = f6.checkbox("Overdue only", key="act_overdue_only")

            def _matches(action: dict) -> bool:
                hay = " ".join(str(action.get(k) or "") for k in ("action_ref", "title", "description", "source_ref", "owner")).lower()
                if search and search.lower().strip() not in hay:
                    return False
                if f_source != "All sources" and action["source_type"] != f_source:
                    return False
                if f_status != "All statuses" and action["status"] != f_status:
                    return False
                if f_priority != "All priorities" and action["priority"] != f_priority:
                    return False
                if f_owner != "All owners" and action["owner"] != f_owner:
                    return False
                if f_overdue and not is_overdue(action.get("due_date"), action["status"]):
                    return False
                return True

            filtered = [a for a in actions_sorted if _matches(a)]
            st.caption(f"Showing {len(filtered)} of {len(actions)} actions. Open actions are sorted first, with overdue actions at the top.")
            if filtered:
                df = pd.DataFrame([{
                    "Action": a["action_ref"], "Source": _source_label(a), "Action title": a["title"], "Owner": a["owner"],
                    "Priority": a["priority"], "Due": a.get("due_date") or "—", "Timing": _timing_text(a),
                    "Status": a["status"], "Progress (%)": int(a["progress"]),
                } for a in filtered])
                st.dataframe(
                    df, hide_index=True, use_container_width=True, height=min(470, 44 + 35 * len(df)),
                    column_config={
                        "Action": st.column_config.TextColumn(width="small"),
                        "Action title": st.column_config.TextColumn(width="large"),
                        "Progress (%)": st.column_config.ProgressColumn(min_value=0, max_value=100, format="%d%%"),
                    },
                )
                st.download_button(
                    "Download filtered actions (CSV)", data=df.to_csv(index=False).encode("utf-8"),
                    file_name=f"nexora_remediation_actions_{date.today().isoformat()}.csv", mime="text/csv", key="actions_export_filtered",
                )
            else:
                ui.empty_state("No actions match the current filters.")

        st.markdown("")
        options = [f"{a['action_ref']} — {a['title']}" for a in actions_sorted]
        if st.session_state.get("action_select") not in options:
            st.session_state["action_select"] = options[0] if options else None
        selected_label = st.selectbox("Inspect an action", options, key="action_select", help="Open an action to update progress, record evidence or review its history.")
        if selected_label:
            selected_ref = selected_label.split(" — ", 1)[0]
            action = next((a for a in actions_sorted if a["action_ref"] == selected_ref), None)
            if action:
                _render_action_detail(action, user)

    # ------------------------------------------------------------------ Attention
    with tab_attention:
        overdue_sorted = sorted(m["overdue_action_list"], key=lambda a: action_overdue_days(a), reverse=True)
        due_soon_sorted = sorted(m["due_soon_action_list"], key=lambda a: a.get("due_date") or "")
        if overdue_sorted:
            names = "; ".join(f"{a['action_ref']} ({a['owner']}, {action_overdue_days(a)} days)" for a in overdue_sorted)
            ui.callout("Escalation list", f"{len(overdue_sorted)} actions are overdue. Escalate to the CISO and the action owner: {names}.", "bad")
        else:
            ui.callout("No overdue actions", "Every open remediation action is within its due date.", "good")

        with st.container(border=True):
            ui.section_head("Overdue actions", "Open actions past their due date")
            if overdue_sorted:
                odf = pd.DataFrame([{
                    "Action": a["action_ref"], "Source": _source_label(a), "Action title": a["title"], "Owner": a["owner"],
                    "Priority": a["priority"], "Due": a.get("due_date") or "—", "Days overdue": action_overdue_days(a),
                    "Progress (%)": int(a["progress"]), "Status": a["status"],
                } for a in overdue_sorted])
                st.dataframe(
                    odf, hide_index=True, use_container_width=True, height=min(360, 44 + 35 * len(odf)),
                    column_config={"Action title": st.column_config.TextColumn(width="large"), "Progress (%)": st.column_config.ProgressColumn(min_value=0, max_value=100, format="%d%%")},
                )
            else:
                ui.empty_state("No overdue actions. Good.")

        with st.container(border=True):
            ui.section_head("Due within seven days", "Open actions approaching their due date")
            if due_soon_sorted:
                ddf = pd.DataFrame([{
                    "Action": a["action_ref"], "Source": _source_label(a), "Action title": a["title"], "Owner": a["owner"],
                    "Priority": a["priority"], "Due": a.get("due_date") or "—", "Days remaining": days_until(a.get("due_date")),
                    "Progress (%)": int(a["progress"]), "Status": a["status"],
                } for a in due_soon_sorted])
                st.dataframe(
                    ddf, hide_index=True, use_container_width=True, height=min(330, 44 + 35 * len(ddf)),
                    column_config={"Action title": st.column_config.TextColumn(width="large"), "Progress (%)": st.column_config.ProgressColumn(min_value=0, max_value=100, format="%d%%")},
                )
            else:
                ui.empty_state("No actions are due within the next seven days.")

        source_counts = action_by_source(m["actions"])
        left_chart, right_info = st.columns([1.15, 1.0], gap="large")
        with left_chart:
            with st.container(border=True):
                ui.section_head("Open actions by source", "Where the remediation workload sits")
                if source_counts:
                    st.plotly_chart(charts.source_bar(source_counts), use_container_width=True, config=charts.CHART_CONFIG)
                else:
                    ui.empty_state("No open actions.")
        with right_info:
            with st.container(border=True):
                ui.section_head("Workload by owner", "Open actions assigned to each owner")
                open_actions = [a for a in actions if a["status"] not in OPEN_EXCLUDED]
                if open_actions:
                    owner_df = pd.DataFrame([{"Owner": a["owner"], "Open actions": 1, "Overdue": 1 if is_overdue(a.get("due_date"), a["status"]) else 0, "Avg progress": int(a["progress"])} for a in open_actions])
                    owner_summary = owner_df.groupby("Owner", as_index=False).agg({"Open actions": "sum", "Overdue": "sum", "Avg progress": "mean"})
                    owner_summary["Avg progress"] = owner_summary["Avg progress"].round(0).astype(int)
                    owner_summary = owner_summary.sort_values(["Overdue", "Open actions"], ascending=False)
                    st.dataframe(owner_summary, hide_index=True, use_container_width=True, height=min(300, 44 + 35 * len(owner_summary)))
                else:
                    ui.empty_state("No open actions are assigned.")

    # ------------------------------------------------------------------ New action
    with tab_new:
        if not can("manage_remediation", user=user):
            ui.callout("Read-only persona", f"{user['name']} ({user['title']}) cannot create remediation actions. Switch to Aarav Mehta (GRC Analyst) or Priya Raman (CISO).", "warn")
        else:
            form_col, help_col = st.columns([1.65, 0.9], gap="large")
            with form_col:
                with st.container(border=True):
                    ui.section_head("Create a remediation action", "Use this for a manual task or to link an action to an existing source record")
                    with st.form("new_action_form"):
                        a_title = st.text_input("Action title", placeholder="Example: Document the quarterly access review procedure")
                        a_desc = st.text_area("Action detail", placeholder="What will be done, and what evidence will show completion?", height=85)
                        c1, c2, c3 = st.columns(3)
                        a_source_type = c1.selectbox("Source type", SOURCE_OPTIONS)
                        a_source_ref = c2.text_input("Source reference", value="Manual", placeholder="R-001, A.8.16, F-101, F-001 or P-001")
                        a_owner = c3.selectbox("Owner", owner_names, index=owner_names.index("Aarav Mehta") if "Aarav Mehta" in owner_names else 0)
                        c4, c5, c6 = st.columns(3)
                        a_priority = c4.selectbox("Priority", ["Critical", "High", "Medium", "Low"], index=2)
                        a_due = c5.date_input("Due date", value=date.today() + timedelta(days=30))
                        a_status = c6.selectbox("Initial status", ["Open", "In Progress", "Blocked"])
                        a_progress = st.slider("Initial progress (%)", 0, 95, 0, 5)
                        st.caption("Source references: risk R-###, control A.x.x, audit finding F-1##, vendor finding F-0##, policy P-###. Set source type to Manual for a standalone task.")
                        submitted = st.form_submit_button("Create action", type="primary")
                        if submitted:
                            data = {
                                "title": a_title, "description": a_desc, "source_type": a_source_type,
                                "source_ref": "Manual" if a_source_type == "Manual" else a_source_ref,
                                "owner": a_owner, "priority": a_priority, "due_date": a_due.isoformat(),
                                "status": a_status, "progress": a_progress,
                            }
                            try:
                                new_ref = wf.create_action(data, user=user)
                            except (ValueError, PermissionError) as exc:
                                st.error(str(exc))
                            else:
                                ui.flash("success", f"Remediation action {new_ref} created and assigned to {a_owner}.")
                                st.rerun()
            with help_col:
                with st.container(border=True):
                    ui.section_head("Source reference examples")
                    st.markdown(
                        "| Source type | Reference format | Example |\n|---|---|---|\n"
                        "| Risk | R-### | R-003 |\n| Control | A.x.x | A.8.16 |\n"
                        "| Audit finding | F-1## | F-101 |\n| Vendor finding | F-0## | F-001 |\n| Policy | P-### | P-008 |"
                    )
                    st.caption("Actions created from the source module forms are linked automatically. This form is for manual additions and cross-team tasks.")
                with st.container(border=True):
                    ui.section_head("Good remediation actions")
                    st.markdown(
                        "- Start with a verb and a clear outcome.\n"
                        "- One action has one accountable owner.\n"
                        "- The due date reflects the risk, not the owner's availability.\n"
                        "- Evidence proves the action is complete; a status update alone is not enough."
                    )
