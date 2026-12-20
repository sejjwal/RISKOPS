"""03 - Compliance Management: ISO/IEC 27001 controls, NIST CSF mapping, gaps and evidence."""
from __future__ import annotations

from datetime import date

import pandas as pd
import streamlit as st

from core import charts, ui
from core import workflows as wf
from core.auth import can, current_user
from core.metrics import coverage_by_nist_function, coverage_by_theme, get_metrics
from database import db
from reports.pdf_reports import build_soa_report

CONTROL_STATUSES = ["Implemented", "Partially Implemented", "Not Implemented", "Not Applicable"]
NIST_NAMES = {"GV": "Govern", "ID": "Identify", "PR": "Protect", "DE": "Detect", "RS": "Respond", "RC": "Recover"}


def _sort_key(control: dict) -> tuple:
    parts = str(control["control_id"]).replace("A.", "").split(".")
    try:
        return (int(parts[0]), int(parts[1]))
    except (ValueError, IndexError):
        return (99, 99)


def _as_date(value) -> date | None:
    if value in (None, ""):
        return None
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None



def _selected_control_key(controls: list[dict], key: str) -> dict | None:
    options = [f"{c['control_id']} — {c['title']}" for c in controls]
    if not options:
        return None
    if st.session_state.get(key) not in options:
        st.session_state[key] = options[0]
    selected = st.selectbox("Inspect a control", options, key=key)
    control_id = selected.split(" — ", 1)[0]
    return next((c for c in controls if c["control_id"] == control_id), None)


def _render_control_detail(control: dict, users: list[dict], user: dict, evidence_refs: list[str], existing_actions: list[dict]) -> None:
    with st.container(border=True):
        ui.detail_title(
            f"{control['control_id']} — {control['title']}",
            meta=f"{control['framework']}  ·  {control['theme']} controls  ·  NIST CSF 2.0: {control['nist_category']} ({NIST_NAMES.get(control['nist_function'], control['nist_function'])})",
            badges=[
                ui.status_badge(control["status"]),
                ui.badge("Applicable" if control["applicable"] else "Excluded from scope", "teal" if control["applicable"] else "grey"),
                ui.badge(f"Maturity {control['maturity']}/5", "navy" if control["maturity"] >= 3 else "amber"),
                ui.badge(control["theme"], "blue"),
            ],
        )
        left, right = st.columns([1.45, 1.0], gap="large")
        with left:
            st.markdown(f"**Control description**  \n{control.get('description') or 'No description recorded.'}")
            ui.kv_grid([
                ("Control owner", control.get("owner") or "—"),
                ("Applicability", "Applicable to the Nexora ISMS" if control["applicable"] else "Excluded with justification"),
                ("Primary evidence", control.get("evidence_ref") or "None registered"),
                ("Last tested", control.get("last_tested") or "Not yet tested"),
                ("Framework", control["framework"]),
                ("NIST CSF mapping", f"{control['nist_category']} · {NIST_NAMES.get(control['nist_function'], '')}"),
            ])
            gap_tone = "bad" if control["status"] == "Not Implemented" else ("warn" if control["status"] in ("Partially Implemented",) else "neutral")
            st.markdown("**Gap notes**")
            ui.callout("Recorded gap or evidence position", control.get("gap_notes") or "No gap recorded for this control.", gap_tone)
            if control["status"] == "Implemented" and not control.get("evidence_ref"):
                ui.callout("Evidence gap", "This control is marked Implemented but has no evidence reference. Register evidence so an auditor can test operation.", "warn")
            st.markdown("**Statement of Applicability justification**")
            st.caption(control.get("soa_justification") or "No justification recorded.")
        with right:
            st.markdown(ui.metric_card(
                "Implementation status", control["status"],
                f"Maturity {control['maturity']} of 5 · Owner {control.get('owner') or 'Unassigned'}",
                {"Implemented": "green", "Partially Implemented": "amber", "Not Implemented": "red"}.get(control["status"], "grey"),
            ), unsafe_allow_html=True)
            if control["applicable"]:
                if can("manage_controls", user=user):
                    with st.form(f"control_update_{control['control_id']}"):
                        st.markdown("**Update control assessment**")
                        status_options = [s for s in CONTROL_STATUSES if s != "Not Applicable"]
                        u_status = st.selectbox("Implementation status", status_options, index=status_options.index(control["status"]) if control["status"] in status_options else 0)
                        uc1, uc2 = st.columns(2)
                        u_maturity = uc1.selectbox("Maturity (0–5)", [0, 1, 2, 3, 4, 5], index=int(control["maturity"]), help="0 = not started, 5 = optimised. Implemented controls need at least 3.")
                        owner_names = [u["name"] for u in users]
                        u_owner = uc2.selectbox("Control owner", owner_names, index=owner_names.index(control["owner"]) if control.get("owner") in owner_names else 0)
                        ev_options = ["None"] + evidence_refs
                        current_ev = control.get("evidence_ref") or "None"
                        u_ev = st.selectbox("Primary evidence reference", ev_options, index=ev_options.index(current_ev) if current_ev in ev_options else 0)
                        u_tested = st.date_input("Last tested date", value=_as_date(control.get("last_tested")) or date.today())
                        u_gap = st.text_area("Gap notes", value=control.get("gap_notes") or "", height=80, placeholder="Required when status is Partially Implemented or Not Implemented.")
                        u_soa = st.text_area("Statement of Applicability justification", value=control.get("soa_justification") or "", height=70)
                        submitted = st.form_submit_button("Save control assessment", type="primary")
                        if submitted:
                            updates = {
                                "status": u_status, "maturity": u_maturity, "owner": u_owner,
                                "evidence_ref": None if u_ev == "None" else u_ev, "last_tested": u_tested.isoformat(),
                                "gap_notes": u_gap, "soa_justification": u_soa,
                            }
                            ui.try_action(wf.update_control, f"{control['control_id']} updated.", control["control_id"], updates, user=user)
                else:
                    ui.callout("Read-only persona", f"{user['name']} ({user['title']}) cannot change control assessments. Use Priya Raman (CISO) or Aarav Mehta (GRC Analyst).", "neutral")
            else:
                ui.callout("Not Applicable", "This control is excluded from the ISMS scope. The exclusion justification is recorded in the Statement of Applicability and must be reviewed at least annually.", "neutral")

        # Evidence linked to this control
        st.markdown('<div class="divider"></div>', unsafe_allow_html=True)
        ev_items = db.query(
            "SELECT * FROM evidence WHERE control_ref = ? OR evidence_ref = ? ORDER BY evidence_ref",
            (control["control_id"], control.get("evidence_ref") or ""),
        )
        ui.section_head("Evidence linked to this control", f"{len(ev_items)} evidence item(s)")
        if ev_items:
            ev_df = pd.DataFrame([{
                "Ref": e["evidence_ref"], "Title": e["title"], "Source": e.get("source") or "—",
                "Collected by": e.get("collected_by") or "—", "Collected date": e.get("collected_date") or "—",
                "File": e.get("file_name") or "Metadata only", "SHA-256": (e.get("file_hash") or "—")[:20],
            } for e in ev_items])
            st.dataframe(ev_df, hide_index=True, use_container_width=True)
        else:
            ui.empty_state("No evidence is linked to this control yet. Register evidence in the Evidence library tab.")

        # Linked remediation actions for control gaps
        linked_actions = db.query(
            "SELECT * FROM remediation_actions WHERE source_type='Control' AND source_ref=? ORDER BY action_ref",
            (control["control_id"],),
        )
        ui.section_head("Gap remediation actions", f"{len(linked_actions)} action(s) linked")
        if linked_actions:
            for action in linked_actions:
                c = st.columns([0.55, 2.3, 0.9, 1.0, 0.9, 0.8])
                c[0].markdown(f"**{action['action_ref']}**")
                c[1].markdown(action["title"])
                c[2].caption(action["owner"])
                c[3].markdown(ui.progress_html(action["progress"]), unsafe_allow_html=True)
                c[4].markdown(ui.status_badge(action["status"]), unsafe_allow_html=True)
                c[5].caption(action.get("due_date") or "—")
        else:
            st.caption("No remediation action is linked to this control.")

        open_action = bool([a for a in existing_actions if a["status"] not in ("Done", "Closed", "Cancelled")])
        if control["applicable"] and control["status"] in ("Partially Implemented", "Not Implemented") and can("manage_remediation", user=user) and not open_action:
            with st.expander("Create a gap remediation action"):
                with st.form(f"gap_action_{control['control_id']}"):
                    owner_names = [u["name"] for u in users]
                    ga1, ga2, ga3 = st.columns(3)
                    g_owner = ga1.selectbox("Action owner", owner_names, index=owner_names.index(control["owner"]) if control.get("owner") in owner_names else 0)
                    g_priority = ga2.selectbox("Priority", ["Critical", "High", "Medium", "Low"], index=1)
                    from datetime import timedelta
                    g_due = ga3.date_input("Due date", value=date.today() + timedelta(days=30))
                    g_note = st.text_area("Action detail", value=control.get("gap_notes") or "", height=70)
                    submitted = st.form_submit_button("Create remediation action", type="primary")
                    if submitted:
                        ui.try_action(
                            wf.create_gap_action, f"Remediation action created for {control['control_id']}.",
                            control["control_id"], g_owner, g_priority, g_due.isoformat(), g_note, user=user,
                        )


def render() -> None:
    m = get_metrics()
    user = current_user()
    users = db.query("SELECT * FROM users ORDER BY is_persona DESC, id")
    controls = sorted(db.query("SELECT * FROM controls ORDER BY id"), key=_sort_key)
    evidence_refs = [e["evidence_ref"] for e in db.query("SELECT evidence_ref FROM evidence ORDER BY evidence_ref")]
    themes = coverage_by_theme(controls)
    nist = coverage_by_nist_function(controls)

    ui.page_head(
        "Compliance Management",
        "Map ISO/IEC 27001:2022 Annex A controls to NIST CSF 2.0, assess implementation, track gaps and hold the evidence that proves the controls operate.",
        eyebrow="02 · Compliance",
        chips=[f"As of {m['as_of']}", "93 ISO/IEC 27001:2022 controls", "NIST CSF 2.0", "Statement of Applicability", "Evidence register"],
    )

    c1, c2, c3, c4, c5, c6 = st.columns(6)
    with c1:
        st.markdown(ui.metric_card("Compliance coverage", f"{m['compliance_coverage']}%", f"{m['implemented']} of {m['applicable_controls']} applicable", "teal", "◉"), unsafe_allow_html=True)
    with c2:
        st.markdown(ui.metric_card("Implemented", m["implemented"], "Control operating", "green", "✓"), unsafe_allow_html=True)
    with c3:
        st.markdown(ui.metric_card("Partially implemented", m["partial"], "Needs completion", "amber", "◐"), unsafe_allow_html=True)
    with c4:
        st.markdown(ui.metric_card("Not implemented", m["not_implemented"], "No control in place", "red", "○"), unsafe_allow_html=True)
    with c5:
        st.markdown(ui.metric_card("Evidence coverage", f"{m['evidence_coverage']}%", f"{m['implemented_with_evidence']} of {m['implemented']} implemented", "blue", "▤"), unsafe_allow_html=True)
    with c6:
        st.markdown(ui.metric_card("Excluded (N/A)", m["not_applicable"], "Justified in the SoA", "navy", "⊘"), unsafe_allow_html=True)

    tab_register, tab_gaps, tab_evidence, tab_soa = st.tabs(["Control register", "Coverage & gap analysis", "Evidence library", "Statement of Applicability"])

    # ------------------------------------------------------------------ Register
    with tab_register:
        with st.container(border=True):
            f1, f2, f3, f4 = st.columns([2.2, 1.2, 1.35, 1.1])
            search = f1.text_input("Search controls", placeholder="Control ID, title, owner or gap text", key="ctrl_search", label_visibility="collapsed")
            f_theme = f2.selectbox("Theme", ["All themes", "Organizational", "People", "Physical", "Technological"], key="ctrl_theme", label_visibility="collapsed")
            f_status = f3.selectbox("Status", ["All statuses"] + CONTROL_STATUSES, key="ctrl_status", label_visibility="collapsed")
            f_nist = f4.selectbox("NIST function", ["All NIST functions"] + [f"{k} — {v}" for k, v in NIST_NAMES.items()], key="ctrl_nist", label_visibility="collapsed")

            def _matches(c: dict) -> bool:
                haystack = " ".join(str(c.get(k) or "") for k in ("control_id", "title", "owner", "gap_notes", "nist_category")).lower()
                if search and search.lower().strip() not in haystack:
                    return False
                if f_theme != "All themes" and c["theme"] != f_theme:
                    return False
                if f_status != "All statuses" and c["status"] != f_status:
                    return False
                if f_nist != "All NIST functions" and c["nist_function"] != f_nist.split(" — ")[0]:
                    return False
                return True

            filtered = [c for c in controls if _matches(c)]
            st.caption(f"Showing {len(filtered)} of {len(controls)} controls. NIST mapping shows one primary CSF 2.0 function per Annex A control.")
            ctrl_df = pd.DataFrame([{
                "Control": c["control_id"], "Control title": c["title"], "Theme": c["theme"],
                "NIST": c["nist_category"], "Status": c["status"], "Maturity": c["maturity"],
                "Owner": c.get("owner") or "—", "Evidence": c.get("evidence_ref") or "—",
                "Last tested": c.get("last_tested") or "—",
            } for c in filtered])
            st.dataframe(
                ctrl_df, hide_index=True, use_container_width=True, height=min(480, 44 + 35 * len(ctrl_df)),
                column_config={
                    "Control": st.column_config.TextColumn(width="small"),
                    "Control title": st.column_config.TextColumn(width="large"),
                    "Maturity": st.column_config.ProgressColumn(min_value=0, max_value=5, format="%d"),
                },
            )

        st.markdown("")
        selected = _selected_control_key(controls, "control_select")
        if selected:
            existing_actions = [a for a in m["actions"] if a["source_type"] == "Control" and a["source_ref"] == selected["control_id"]]
            _render_control_detail(selected, users, user, evidence_refs, existing_actions)

    # ------------------------------------------------------------------ Gaps
    with tab_gaps:
        chart_left, chart_right = st.columns(2, gap="large")
        with chart_left:
            with st.container(border=True):
                ui.section_head("Coverage by ISO/IEC 27001 theme", "Implemented / applicable controls")
                st.plotly_chart(charts.coverage_bar(themes), use_container_width=True, config=charts.CHART_CONFIG)
        with chart_right:
            with st.container(border=True):
                ui.section_head("NIST CSF 2.0 alignment", "Implemented / applicable controls by function")
                st.plotly_chart(charts.nist_bar(nist), use_container_width=True, config=charts.CHART_CONFIG)

        gap_controls = [c for c in controls if c["applicable"] == 1 and c["status"] in ("Partially Implemented", "Not Implemented")]
        evidence_gap_controls = [c for c in controls if c["applicable"] == 1 and c["status"] == "Implemented" and not c.get("evidence_ref")]
        open_gap_actions = [a for a in m["actions"] if a["source_type"] == "Control" and a["status"] not in ("Done", "Closed", "Cancelled")]
        g1, g2, g3, g4 = st.columns(4)
        with g1:
            st.markdown(ui.metric_card("Open control gaps", len(gap_controls), "Partial or not implemented", "amber", "◎"), unsafe_allow_html=True)
        with g2:
            st.markdown(ui.metric_card("Evidence gaps", len(evidence_gap_controls), "Implemented without evidence", "red" if evidence_gap_controls else "green", "▤"), unsafe_allow_html=True)
        with g3:
            st.markdown(ui.metric_card("Not implemented", m["not_implemented"], "No control in place", "red", "○"), unsafe_allow_html=True)
        with g4:
            st.markdown(ui.metric_card("Open gap actions", len(open_gap_actions), "Tracked in remediation", "blue", "➜"), unsafe_allow_html=True)

        actions_by_control: dict[str, list[dict]] = {}
        for action in m["actions"]:
            if action["source_type"] == "Control" and action["status"] not in ("Done", "Closed", "Cancelled"):
                actions_by_control.setdefault(action["source_ref"], []).append(action)

        with st.container(border=True):
            ui.section_head("Control gap register", "Partially implemented and not implemented controls")
            if gap_controls:
                gap_df = pd.DataFrame([{
                    "Control": c["control_id"], "Control title": c["title"], "Status": c["status"], "Owner": c.get("owner") or "—",
                    "Gap description": c.get("gap_notes") or "—",
                    "Open action": ", ".join(f"{a['action_ref']} ({a['status']}, {a['progress']}%)" for a in actions_by_control.get(c["control_id"], [])) or "No action linked",
                    "Last tested": c.get("last_tested") or "—",
                } for c in gap_controls])
                st.dataframe(gap_df, hide_index=True, use_container_width=True, height=min(520, 44 + 35 * len(gap_df)),
                             column_config={"Control title": st.column_config.TextColumn(width="medium"), "Gap description": st.column_config.TextColumn(width="large")})
            else:
                ui.empty_state("No control gaps are recorded.")
        with st.container(border=True):
            ui.section_head("Evidence gaps on implemented controls", "Controls marked Implemented with no evidence reference")
            if evidence_gap_controls:
                ev_gap_df = pd.DataFrame([{
                    "Control": c["control_id"], "Control title": c["title"], "Owner": c.get("owner") or "—",
                    "Status": c["status"], "What is missing": c.get("gap_notes") or "Evidence not registered.",
                } for c in evidence_gap_controls])
                st.dataframe(ev_gap_df, hide_index=True, use_container_width=True, column_config={"Control title": st.column_config.TextColumn(width="medium")})
            else:
                ui.empty_state("Every implemented control has at least one evidence reference.")

    # ------------------------------------------------------------------ Evidence
    with tab_evidence:
        evidence = db.query("SELECT * FROM evidence ORDER BY evidence_ref")
        e1, e2, e3 = st.columns(3)
        with e1:
            st.markdown(ui.metric_card("Evidence items", len(evidence), "In the ISMS evidence register", "navy", "▤"), unsafe_allow_html=True)
        with e2:
            st.markdown(ui.metric_card("Linked to controls", len([e for e in evidence if e.get("control_ref")]), "Controls with traceable evidence", "teal", "🔗"), unsafe_allow_html=True)
        with e3:
            st.markdown(ui.metric_card("Files stored", len([e for e in evidence if e.get("file_path")]), "Uploaded evidence files with SHA-256", "blue", "⬆"), unsafe_allow_html=True)

        can_add = can("manage_evidence", user=user)
        if can_add:
            with st.expander("Register new evidence", expanded=False):
                with st.form("evidence_upload_form", clear_on_submit=True):
                    ec1, ec2 = st.columns([1.4, 1.0])
                    ev_title = ec1.text_input("Evidence title", placeholder="Example: Q4 privileged access review sign-off")
                    ev_control = ec2.selectbox("Linked control", ["Not linked"] + [c["control_id"] for c in controls], help="Linking evidence updates the control's primary evidence reference and last tested date.")
                    ec3, ec4, ec5 = st.columns([1.0, 1.0, 1.0])
                    ev_source = ec3.text_input("Source", value="Manual upload")
                    ev_by = ec4.selectbox("Collected by", [u["name"] for u in users], index=[u["name"] for u in users].index(user["name"]) if user["name"] in [u["name"] for u in users] else 0)
                    ev_date = ec5.date_input("Collected date", value=date.today())
                    ev_desc = st.text_area("Description", placeholder="What does this evidence show and which control does it support?", height=70)
                    ev_file = st.file_uploader("Evidence file (optional)", type=["pdf", "png", "jpg", "jpeg", "xlsx", "csv", "docx", "txt", "md"], help="Maximum 10 MB. The file is stored in the evidence folder and a SHA-256 hash is recorded.")
                    submitted = st.form_submit_button("Register evidence", type="primary")
                    if submitted:
                        if ev_file is not None and ev_file.size > 10 * 1024 * 1024:
                            st.error("The uploaded file is larger than 10 MB. Compress the file or register the metadata only.")
                        else:
                            data = {
                                "title": ev_title, "description": ev_desc,
                                "control_ref": None if ev_control == "Not linked" else ev_control,
                                "source": ev_source, "collected_by": ev_by, "collected_date": ev_date.isoformat(),
                            }
                            try:
                                new_ref = wf.add_evidence(
                                    data, user=user,
                                    file_bytes=ev_file.getvalue() if ev_file is not None else None,
                                    file_name=ev_file.name if ev_file is not None else None,
                                )
                            except (ValueError, PermissionError) as exc:
                                st.error(str(exc))
                            else:
                                ui.flash("success", f"Evidence {new_ref} registered" + (f" and linked to {ev_control}." if ev_control != "Not linked" else "."))
                                st.rerun()
        else:
            st.caption(f"Signed in as {user['name']} ({user['title']}). Only GRC Analyst or CISO can register evidence.")

        with st.container(border=True):
            search_col, filter_col = st.columns([2.2, 1.2])
            ev_search = search_col.text_input("Search evidence", placeholder="Reference, title, control or collector", key="evidence_search", label_visibility="collapsed")
            ev_filter = filter_col.selectbox("Evidence filter", ["All evidence", "Linked to a control", "Uploaded files", "Metadata only"], key="evidence_filter", label_visibility="collapsed")

            def _ev_match(e: dict) -> bool:
                hay = " ".join(str(e.get(k) or "") for k in ("evidence_ref", "title", "description", "control_ref", "collected_by", "file_name")).lower()
                if ev_search and ev_search.lower().strip() not in hay:
                    return False
                if ev_filter == "Linked to a control" and not e.get("control_ref"):
                    return False
                if ev_filter == "Uploaded files" and not e.get("file_path"):
                    return False
                if ev_filter == "Metadata only" and e.get("file_path"):
                    return False
                return True

            ev_filtered = [e for e in evidence if _ev_match(e)]
            st.caption(f"Showing {len(ev_filtered)} of {len(evidence)} evidence items. Seed evidence is metadata only; new uploads store the file and its SHA-256 hash.")
            if ev_filtered:
                ev_df = pd.DataFrame([{
                    "Ref": e["evidence_ref"], "Title": e["title"], "Linked control": e.get("control_ref") or "—",
                    "Source": e.get("source") or "—", "Collected by": e.get("collected_by") or "—",
                    "Collected date": e.get("collected_date") or "—", "File": e.get("file_name") or "Metadata only",
                    "SHA-256": (e.get("file_hash") or "—")[:24],
                } for e in ev_filtered])
                st.dataframe(ev_df, hide_index=True, use_container_width=True, height=min(470, 44 + 35 * len(ev_df)),
                             column_config={"Title": st.column_config.TextColumn(width="large")})
                st.download_button("Download evidence register (CSV)", data=pd.DataFrame(evidence).to_csv(index=False).encode("utf-8"), file_name="nexora_evidence_register.csv", mime="text/csv", key="evidence_export")
            else:
                ui.empty_state("No evidence items match the current filters.")

    # ------------------------------------------------------------------ SoA
    with tab_soa:
        theme_rows = pd.DataFrame([{
            "Theme": t["theme"], "Applicable": t["applicable"], "Implemented": t["implemented"],
            "Partial": t["partial"], "Not implemented": t["not_implemented"], "Coverage": f"{t['coverage']}%",
        } for t in themes])
        with st.container(border=True):
            ui.section_head("Statement of Applicability", "ISO/IEC 27001:2022 Annex A: applicability, justification, status and evidence")
            st.markdown(
                f"Nexora's Statement of Applicability (SoA) records all **{m['total_controls']}** Annex A controls. "
                f"**{m['applicable_controls']}** are applicable and **{m['not_applicable']}** are excluded with a documented justification. "
                f"Implemented coverage is **{m['compliance_coverage']}%**. This is a draft v1.0 for the Stage 1 readiness review."
            )
            so, co = st.columns([1.25, 1.0])
            try:
                soa_pdf = build_soa_report()
                so.download_button("Download Statement of Applicability (PDF)", data=soa_pdf, file_name="Nexora_Statement_of_Applicability.pdf", mime="application/pdf", type="primary", key="soa_pdf_download")
            except Exception as exc:
                so.error(f"Could not build the SoA PDF: {exc}")
            co.download_button("Download SoA control record (CSV)", data=pd.DataFrame(controls).to_csv(index=False).encode("utf-8"), file_name="Nexora_SoA_control_record.csv", mime="text/csv", key="soa_csv_download")
        with st.container(border=True):
            ui.section_head("Coverage by theme", "Basis for the SoA summary")
            st.dataframe(theme_rows, hide_index=True, use_container_width=True)
        with st.container(border=True):
            ui.section_head("Exclusions from the ISMS scope", "Controls marked Not Applicable")
            excluded = [c for c in controls if c["applicable"] == 0]
            excl_df = pd.DataFrame([{"Control": c["control_id"], "Control title": c["title"], "Justification": c["soa_justification"]} for c in excluded])
            st.dataframe(excl_df, hide_index=True, use_container_width=True, height=min(340, 44 + 35 * len(excl_df)), column_config={"Justification": st.column_config.TextColumn(width="large")})
        with st.container(border=True):
            ui.section_head("Full control record", "All 93 ISO/IEC 27001:2022 Annex A controls")
            soa_df = pd.DataFrame([{
                "Control": c["control_id"], "Control title": c["title"], "NIST CSF": c["nist_category"],
                "Applicable": "Yes" if c["applicable"] else "No", "Status": c["status"],
                "Owner": c.get("owner") or "—", "Evidence": c.get("evidence_ref") or "—",
                "Justification": c.get("soa_justification") or "—",
            } for c in controls])
            st.dataframe(soa_df, hide_index=True, use_container_width=True, height=560, column_config={"Control title": st.column_config.TextColumn(width="medium"), "Justification": st.column_config.TextColumn(width="large")})
