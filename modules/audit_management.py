"""05 - Audit Management: audit plan, findings, corrective actions and verification."""
from __future__ import annotations

from datetime import date, timedelta

import pandas as pd
import streamlit as st

from core import ui
from core import workflows as wf
from core.auth import can, current_user
from core.metrics import get_metrics
from core.scoring import days_until, priority_from_severity
from database import db

AUDIT_STATUSES = ["Planned", "Fieldwork", "Reporting", "Completed", "Cancelled"]
CLASSIFICATIONS = ["Major NC", "Minor NC", "Observation", "OFI"]
CLASS_TONE = {"Major NC": "red", "Minor NC": "amber", "Observation": "blue", "OFI": "grey"}


def _as_date(value) -> date | None:
    if value in (None, ""):
        return None
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def _finding_timing(finding: dict) -> tuple[str, str]:
    if finding["status"] == "Closed":
        return "Closed", "green"
    remaining = days_until(finding.get("due_date"))
    if remaining is None:
        return "No due date", "grey"
    if remaining < 0:
        return f"{abs(remaining)} day{'s' if abs(remaining) != 1 else ''} overdue", "red"
    if remaining == 0:
        return "Due today", "amber"
    if remaining <= 7:
        return f"Due in {remaining} day{'s' if remaining != 1 else ''}", "amber"
    return f"Due in {remaining} days", "blue"


def _class_badge(finding: dict) -> str:
    return ui.badge(finding["classification"], CLASS_TONE.get(finding["classification"], "grey"))


def _new_finding_form(audit_options: list[str], users: list[dict], user: dict, key_prefix: str, fixed_audit_ref: str | None = None) -> None:
    owner_names = [u["name"] for u in users]
    with st.form(f"new_finding_form_{key_prefix}", clear_on_submit=True):
        if fixed_audit_ref:
            st.markdown(f"**Raise a finding for {fixed_audit_ref}**")
            audit_ref = fixed_audit_ref
        else:
            audit_label = st.selectbox("Audit", audit_options, key=f"nf_audit_{key_prefix}")
            audit_ref = audit_label.split(" — ", 1)[0]
        title = st.text_input("Finding title", placeholder="Example: Privileged access rights not reviewed quarterly")
        c1, c2, c3 = st.columns([1.0, 1.0, 0.9])
        classification = c1.selectbox("Classification", CLASSIFICATIONS, help="Major NC = Critical, Minor NC = High, Observation = Medium, OFI = Low.")
        criterion = c2.text_input("Criterion reference", placeholder="Example: A.8.2 or ISO 27001 Clause 9.2")
        owner = c3.selectbox("Finding owner", owner_names, index=owner_names.index("Neha Kapoor") if "Neha Kapoor" in owner_names else 0)
        description = st.text_area("Finding description", placeholder="What was tested, what was found, and what is the risk?", height=80)
        rc1, rc2 = st.columns(2)
        root_cause = rc1.text_area("Root cause", placeholder="Why did this happen?", height=70)
        evidence_ref = rc2.text_area("Evidence reviewed", placeholder="Documents, samples, interviews or system exports.", height=70)
        d1, d2 = st.columns([1.0, 1.25])
        due = d1.date_input("Remediation due date", value=date.today() + timedelta(days=21))
        create_action = d2.checkbox("Create the first corrective action now", value=True)
        action_title = st.text_input("Corrective action title (optional)", placeholder="Leave blank to generate a title from the finding.")
        submitted = st.form_submit_button("Raise finding", type="primary")
        if submitted:
            data = {
                "audit_ref": audit_ref, "title": title, "description": description, "criterion_ref": criterion,
                "classification": classification, "root_cause": root_cause, "evidence_ref": evidence_ref,
                "owner": owner, "due_date": due.isoformat(), "action_title": action_title,
            }
            try:
                finding_ref = wf.add_audit_finding(data, user=user, create_action_now=create_action)
            except (ValueError, PermissionError) as exc:
                st.error(str(exc))
            else:
                st.session_state["audit_finding_select"] = f"{finding_ref} — {title.strip()}"
                ui.flash("success", f"Audit finding {finding_ref} raised" + (" and a corrective action created." if create_action else ". Add a corrective action from the Findings tab."))
                st.rerun()


def _render_audit_detail(audit: dict, findings: list[dict], users: list[dict], user: dict) -> None:
    audit_findings = [f for f in findings if f["audit_ref"] == audit["audit_ref"]]
    open_count = len([f for f in audit_findings if f["status"] != "Closed"])
    major_open = len([f for f in audit_findings if f["status"] != "Closed" and f["classification"] == "Major NC"])
    with st.container(border=True):
        ui.detail_title(
            f"{audit['audit_ref']} — {audit['title']}",
            meta=f"Lead auditor: {audit.get('lead_auditor') or '—'}  ·  Auditee: {audit.get('auditee') or '—'}  ·  {audit.get('planned_start') or '—'} to {audit.get('planned_end') or '—'}",
            badges=[ui.status_badge(audit["status"]), ui.badge(f"{len(audit_findings)} finding(s)", "navy"), ui.badge(f"{open_count} open", "amber" if open_count else "green"), ui.badge(f"{major_open} open major NC", "red" if major_open else "green")],
        )
        left, right = st.columns([1.5, 1.0], gap="large")
        with left:
            st.markdown(f"**Scope**  \n{audit.get('scope') or 'No scope recorded.'}")
            st.markdown(f"**Objective**  \n{audit.get('objective') or 'No objective recorded.'}")
            st.markdown(f"**Criteria**  \n{audit.get('criteria') or 'No criteria recorded.'}")
            st.markdown(f"**Methodology**  \n{audit.get('methodology') or 'No methodology recorded.'}")
            st.markdown("**Conclusion**")
            conclusion = audit.get("conclusion") or "No conclusion recorded. A conclusion is required before the audit can be marked Completed."
            lowered = conclusion.lower()
            tone = "warn" if any(w in lowered for w in ("draft", "limited", "in progress", "not yet")) else ("good" if any(w in lowered for w in ("unqualified", "substantial", "reasonable assurance")) else "neutral")
            ui.callout(f"Audit conclusion — {audit['status']}", conclusion, tone)
        with right:
            ui.kv_grid([
                ("Lead auditor", audit.get("lead_auditor") or "—"),
                ("Auditee", audit.get("auditee") or "—"),
                ("Planned start", audit.get("planned_start") or "—"),
                ("Planned end", audit.get("planned_end") or "—"),
                ("Actual end", audit.get("actual_end") or "—"),
                ("Findings", f"{len(audit_findings)} total · {open_count} open"),
            ])
            if can("manage_audits", user=user):
                with st.form(f"audit_status_{audit['audit_ref']}"):
                    st.markdown("**Update audit status**")
                    status_options = AUDIT_STATUSES if audit["status"] != "Completed" else ["Completed"]
                    new_status = st.selectbox("Audit status", status_options, index=status_options.index(audit["status"]) if audit["status"] in status_options else 0)
                    new_conclusion = st.text_area("Conclusion / opinion", value=audit.get("conclusion") or "", height=95, placeholder="Required when the audit is marked Completed.")
                    st.caption("Planned → Fieldwork → Reporting → Completed. Findings remain open after the audit is completed and are tracked to closure.")
                    if st.form_submit_button("Save audit status", type="primary"):
                        ui.try_action(wf.update_audit_status, f"{audit['audit_ref']} status updated.", audit["audit_ref"], new_status, new_conclusion, user=user)
            else:
                ui.callout("Read-only persona", f"{user['name']} ({user['title']}) cannot update the audit plan. Use Rohan Iyer (Internal Auditor) or Priya Raman (CISO).", "neutral")

        st.markdown('<div class="divider"></div>', unsafe_allow_html=True)
        ui.section_head("Findings raised in this audit", f"{len(audit_findings)} finding(s)")
        if audit_findings:
            fdf = pd.DataFrame([{
                "Ref": f["finding_ref"], "Finding": f["title"], "Classification": f["classification"],
                "Criterion": f.get("criterion_ref") or "—", "Owner": f.get("owner") or "—",
                "Due": f.get("due_date") or "—", "Timing": _finding_timing(f)[0], "Status": f["status"],
            } for f in audit_findings])
            st.dataframe(fdf, hide_index=True, use_container_width=True, height=min(300, 44 + 35 * len(fdf)), column_config={"Finding": st.column_config.TextColumn(width="large")})
        else:
            ui.empty_state("No findings have been raised in this audit.")

        if can("manage_audits", user=user):
            if audit["status"] in ("Fieldwork", "Reporting"):
                with st.expander("Raise a finding for this audit"):
                    _new_finding_form([], users, user, key_prefix=f"from_audit_{audit['audit_ref']}", fixed_audit_ref=audit["audit_ref"])
            else:
                st.caption("Findings can only be raised while the audit is in Fieldwork or Reporting. Start fieldwork from the status form to add findings.")


def _render_finding_detail(finding: dict, users: list[dict], user: dict) -> None:
    all_actions = db.query("SELECT * FROM remediation_actions WHERE source_type='Audit' AND source_ref=? ORDER BY action_ref", (finding["finding_ref"],))
    audit = db.query_one("SELECT * FROM audits WHERE audit_ref=?", (finding["audit_ref"],))
    with st.container(border=True):
        timing_text, timing_tone = _finding_timing(finding)
        ui.detail_title(
            f"{finding['finding_ref']} — {finding['title']}",
            meta=f"Audit {finding['audit_ref']} · {audit['title'] if audit else ''}  ·  Owner: {finding.get('owner') or '—'}  ·  Due: {finding.get('due_date') or '—'}",
            badges=[_class_badge(finding), ui.badge(f"{finding['severity']} severity", ui.level_tone(finding["severity"])), ui.status_badge(finding["status"]), ui.badge(timing_text, timing_tone), ui.badge(f"Criterion {finding.get('criterion_ref') or '—'}", "navy")],
        )
        left, right = st.columns([1.45, 1.0], gap="large")
        with left:
            st.markdown(f"**Finding**  \n{finding.get('description') or 'No description recorded.'}")
            st.markdown(f"**Root cause**  \n{finding.get('root_cause') or 'No root cause recorded.'}")
            st.markdown(f"**Evidence reviewed**  \n{finding.get('evidence_ref') or 'No evidence reference recorded.'}")
            if finding.get("closure_note"):
                ui.callout("Verification and closure", finding["closure_note"], "good")
            elif finding["status"] == "Closed":
                ui.callout("Closed", f"Closed on {finding.get('closed_date') or '—'}.", "good")
        with right:
            ui.kv_grid([
                ("Classification", finding["classification"]),
                ("Severity", finding["severity"]),
                ("Owner", finding.get("owner") or "—"),
                ("Due date", finding.get("due_date") or "—"),
                ("Closed date", finding.get("closed_date") or "—"),
                ("Corrective actions", str(len(all_actions))),
            ])
            if finding["status"] == "Ready for Verification":
                if can("verify_findings", user=user):
                    ui.callout("Auditor verification required", "Review the linked corrective action evidence. Verification closes the finding and locks its Done actions as Closed.", "warn")
                    closure_note = st.text_area("Verification evidence and closure rationale", key=f"closure_note_{finding['finding_ref']}", placeholder="Describe the evidence reviewed and why it supports closure...", height=85)
                    if st.button("Verify evidence and close finding", type="primary", key=f"verify_{finding['finding_ref']}", use_container_width=True):
                        ui.try_action(wf.verify_finding_closure, f"{finding['finding_ref']} verified and closed.", finding["finding_ref"], closure_note, user=user)
                else:
                    ui.callout("Awaiting Internal Auditor", "The corrective action is Done. Sign in as Rohan Iyer (Internal Auditor) to verify the evidence and close the finding.", "warn")
            elif finding["status"] == "Closed":
                ui.callout("Finding closed", "The Internal Auditor verified the corrective action evidence. Closed findings are retained for audit history.", "good")
            elif finding["status"] == "Open" and not all_actions:
                ui.callout("Corrective action missing", "No corrective action is linked to this finding. Add one before the due date so the finding can move to In Remediation.", "bad")

        st.markdown('<div class="divider"></div>', unsafe_allow_html=True)
        ui.section_head("Corrective actions", f"{len(all_actions)} action(s) linked from the remediation register")
        if all_actions:
            for action in all_actions:
                c = st.columns([0.6, 2.3, 0.9, 0.9, 0.8, 0.8])
                c[0].markdown(f"**{action['action_ref']}**")
                c[1].markdown(action["title"])
                c[2].caption(action["owner"])
                c[3].markdown(ui.progress_html(action["progress"]), unsafe_allow_html=True)
                c[4].markdown(ui.status_badge(action["status"]), unsafe_allow_html=True)
                c[5].caption(action.get("due_date") or "—")
            st.caption("Corrective action progress is updated by the action owner, GRC or CISO in Remediation Tracking. When an action is marked Done, the finding moves to Ready for Verification.")
        else:
            st.caption("No corrective action is linked to this finding.")

        can_add_action = can("manage_audits", user=user) or can("manage_remediation", user=user)
        if can_add_action and finding["status"] != "Closed":
            with st.expander("Add a corrective action"):
                with st.form(f"add_corrective_{finding['finding_ref']}", clear_on_submit=True):
                    owner_names = [u["name"] for u in users]
                    ac_title = st.text_input("Corrective action title", placeholder="Example: Complete the Q4 privileged access review and file sign-off")
                    ac_desc = st.text_area("Action detail", placeholder="What will be done, by whom, and what evidence will prove completion?", height=75)
                    ac1, ac2, ac3 = st.columns(3)
                    ac_owner = ac1.selectbox("Action owner", owner_names, index=owner_names.index(finding["owner"]) if finding.get("owner") in owner_names else 0)
                    priorities = ["Critical", "High", "Medium", "Low"]
                    ac_priority = ac2.selectbox("Priority", priorities, index=priorities.index(priority_from_severity(finding["severity"])))
                    ac_due = ac3.date_input("Due date", value=_as_date(finding.get("due_date")) or (date.today() + timedelta(days=21)))
                    if st.form_submit_button("Add corrective action", type="primary"):
                        data = {"title": ac_title, "description": ac_desc, "owner": ac_owner, "priority": ac_priority, "due_date": ac_due.isoformat()}
                        ui.try_action(wf.add_corrective_action, f"Corrective action created for {finding['finding_ref']}.", finding["finding_ref"], data, user=user)


def render() -> None:
    m = get_metrics()
    user = current_user()
    users = db.query("SELECT * FROM users ORDER BY is_persona DESC, id")
    audits = db.query("SELECT * FROM audits ORDER BY audit_ref")
    findings = db.query("SELECT * FROM audit_findings ORDER BY finding_ref")

    ui.page_head(
        "Audit Management",
        "Plan internal audits, raise findings with root cause and evidence, assign corrective actions, and close findings only after the Internal Auditor verifies remediation evidence.",
        eyebrow="04 · Internal audit",
        chips=[f"As of {m['as_of']}", "ISO/IEC 27001:2022", "Major NC · Minor NC · Observation · OFI", "Independent verification", "Corrective action tracking"],
    )

    c1, c2, c3, c4, c5 = st.columns(5)
    with c1:
        st.markdown(ui.metric_card("Active audits", m["audits_active"], f"{m['audits_planned']} planned · {m['audits_completed']} completed", "navy", "◈"), unsafe_allow_html=True)
    with c2:
        st.markdown(ui.metric_card("Open findings", m["open_findings"], f"of {m['total_findings']} total findings", "amber" if m["open_findings"] else "green", "◎"), unsafe_allow_html=True)
    with c3:
        st.markdown(ui.metric_card("Open major NC", m["major_open_findings"], "Critical severity, certification risk", "red" if m["major_open_findings"] else "green", "▲"), unsafe_allow_html=True)
    with c4:
        st.markdown(ui.metric_card("Overdue findings", m["overdue_findings"], "Past due and not closed", "red" if m["overdue_findings"] else "green", "◷"), unsafe_allow_html=True)
    with c5:
        st.markdown(ui.metric_card("Awaiting verification", m["findings_by_status"].get("Ready for Verification", 0), "Done actions need auditor check", "purple", "✓"), unsafe_allow_html=True)

    tab_plan, tab_findings, tab_new = st.tabs(["Audit plan & detail", "Findings & corrective actions", "Plan new audit"])

    # ------------------------------------------------------------------ Audit plan
    with tab_plan:
        with st.container(border=True):
            f1, f2 = st.columns([1.2, 2.2])
            f_status = f1.selectbox("Audit status filter", ["All statuses"] + AUDIT_STATUSES, key="audit_filter_status", label_visibility="collapsed")
            f_search = f2.text_input("Search audits", placeholder="Audit ref, title, scope, lead auditor or auditee", key="audit_search", label_visibility="collapsed")
            filtered_audits = [
                a for a in audits
                if (f_status == "All statuses" or a["status"] == f_status)
                and (not f_search.strip() or f_search.lower().strip() in " ".join(str(a.get(k) or "") for k in ("audit_ref", "title", "scope", "criteria", "lead_auditor", "auditee")).lower())
            ]
            st.caption(f"Showing {len(filtered_audits)} of {len(audits)} audits in the internal audit programme.")
            if filtered_audits:
                adf = pd.DataFrame([{
                    "Ref": a["audit_ref"], "Audit": a["title"], "Lead auditor": a.get("lead_auditor") or "—",
                    "Auditee": a.get("auditee") or "—", "Planned start": a.get("planned_start") or "—",
                    "Planned end": a.get("planned_end") or "—", "Actual end": a.get("actual_end") or "—",
                    "Status": a["status"],
                    "Findings": len([f for f in findings if f["audit_ref"] == a["audit_ref"]]),
                    "Open": len([f for f in findings if f["audit_ref"] == a["audit_ref"] and f["status"] != "Closed"]),
                } for a in filtered_audits])
                st.dataframe(adf, hide_index=True, use_container_width=True, height=min(300, 44 + 35 * len(adf)), column_config={"Audit": st.column_config.TextColumn(width="large")})
            else:
                ui.empty_state("No audits match the current filters.")

        st.markdown("")
        audit_options = [f"{a['audit_ref']} — {a['title']}" for a in audits]
        if not audit_options:
            ui.empty_state("No audits exist yet. Create one in the Plan new audit tab.")
            return
        if st.session_state.get("audit_select") not in audit_options:
            default_index = next((i for i, a in enumerate(audits) if a["audit_ref"] == "AUD-001"), 0)
            st.session_state["audit_select"] = audit_options[default_index]
        selected_label = st.selectbox("Inspect an audit", audit_options, key="audit_select")
        audit = next((a for a in audits if a["audit_ref"] == selected_label.split(" — ", 1)[0]), None)
        if audit:
            _render_audit_detail(audit, findings, users, user)

    # ------------------------------------------------------------------ Findings
    with tab_findings:
        active_audits = [a for a in audits if a["status"] in ("Fieldwork", "Reporting")]
        if can("manage_audits", user=user):
            if active_audits:
                with st.expander("Raise a new finding"):
                    _new_finding_form([f"{a['audit_ref']} — {a['title']}" for a in active_audits], users, user, key_prefix="from_findings_tab")
            else:
                st.caption("No audit is currently in Fieldwork or Reporting. Start an audit before raising findings.")
        with st.container(border=True):
            f1, f2, f3, f4 = st.columns([2.0, 1.4, 1.1, 1.1])
            search = f1.text_input("Search findings", placeholder="Finding ref, title, owner or root cause", key="finding_search", label_visibility="collapsed")
            f_audit = f2.selectbox("Audit", ["All audits"] + [f"{a['audit_ref']} — {a['title']}" for a in audits], key="finding_filter_audit", label_visibility="collapsed")
            f_class = f3.selectbox("Classification", ["All classifications"] + CLASSIFICATIONS, key="finding_filter_class", label_visibility="collapsed")
            f_status = f4.selectbox("Status", ["All statuses", "Open", "In Remediation", "Ready for Verification", "Closed"], key="finding_filter_status", label_visibility="collapsed")

            def _matches(f: dict) -> bool:
                hay = " ".join(str(f.get(k) or "") for k in ("finding_ref", "title", "description", "root_cause", "owner", "criterion_ref")).lower()
                if search and search.lower().strip() not in hay:
                    return False
                if f_audit != "All audits" and f["audit_ref"] != f_audit.split(" — ", 1)[0]:
                    return False
                if f_class != "All classifications" and f["classification"] != f_class:
                    return False
                if f_status != "All statuses" and f["status"] != f_status:
                    return False
                return True

            filtered_findings = [f for f in findings if _matches(f)]
            st.caption(f"Showing {len(filtered_findings)} of {len(findings)} findings. Classification sets severity: Major NC = Critical, Minor NC = High, Observation = Medium, OFI = Low.")
            if filtered_findings:
                fdf = pd.DataFrame([{
                    "Ref": f["finding_ref"], "Audit": f["audit_ref"], "Finding": f["title"],
                    "Classification": f["classification"], "Severity": f["severity"],
                    "Criterion": f.get("criterion_ref") or "—", "Owner": f.get("owner") or "—",
                    "Due": f.get("due_date") or "—", "Timing": _finding_timing(f)[0], "Status": f["status"],
                } for f in filtered_findings])
                st.dataframe(fdf, hide_index=True, use_container_width=True, height=min(430, 44 + 35 * len(fdf)), column_config={"Finding": st.column_config.TextColumn(width="large")})
                st.download_button("Download findings register (CSV)", data=fdf.to_csv(index=False).encode("utf-8"), file_name=f"nexora_audit_findings_{date.today().isoformat()}.csv", mime="text/csv", key="findings_export")
            else:
                ui.empty_state("No findings match the current filters.")

        st.markdown("")
        finding_options = [f"{f['finding_ref']} — {f['title']}" for f in findings]
        if not finding_options:
            ui.empty_state("No findings exist yet.")
            return
        if st.session_state.get("audit_finding_select") not in finding_options:
            preferred = next((o for o in finding_options if o.startswith("F-108")), next((o for o in finding_options if o.startswith("F-101")), finding_options[0]))
            st.session_state["audit_finding_select"] = preferred
        selected_label = st.selectbox("Inspect a finding", finding_options, key="audit_finding_select")
        finding = next((f for f in findings if f["finding_ref"] == selected_label.split(" — ", 1)[0]), None)
        if finding:
            _render_finding_detail(finding, users, user)

    # ------------------------------------------------------------------ New audit
    with tab_new:
        if not can("manage_audits", user=user):
            ui.callout("Read-only persona", f"{user['name']} ({user['title']}) cannot plan audits. Use Rohan Iyer (Internal Auditor) or Priya Raman (CISO).", "warn")
        else:
            left, right = st.columns([1.65, 0.9], gap="large")
            with left:
                with st.container(border=True):
                    ui.section_head("Plan a new internal audit", "New audits start as Planned. Start fieldwork when the audit opens.")
                    with st.form("new_audit_form", clear_on_submit=False):
                        na_title = st.text_input("Audit title", placeholder="Example: Data Privacy and Records Management Audit")
                        na_scope = st.text_area("Scope", placeholder="Processes, systems, locations, vendors and the period covered.", height=75)
                        na_objective = st.text_area("Objective", placeholder="What question should the audit answer?", height=72)
                        na_criteria = st.text_area("Criteria", placeholder="ISO/IEC 27001:2022, internal policies, legal or contractual requirements.", height=72)
                        na_method = st.text_area("Methodology", placeholder="Document review, interviews, sampling, configuration testing...", height=72)
                        c1, c2 = st.columns(2)
                        owner_names = [u["name"] for u in users]
                        na_lead = c1.selectbox("Lead auditor", owner_names, index=owner_names.index("Rohan Iyer") if "Rohan Iyer" in owner_names else 0)
                        na_auditee = c2.selectbox("Auditee", owner_names, index=owner_names.index("Priya Raman") if "Priya Raman" in owner_names else 0)
                        c3, c4 = st.columns(2)
                        na_start = c3.date_input("Planned start", value=date.today() + timedelta(days=14))
                        na_end = c4.date_input("Planned end", value=date.today() + timedelta(days=28))
                        submitted = st.form_submit_button("Create audit", type="primary")
                        if submitted:
                            data = {
                                "title": na_title, "scope": na_scope, "objective": na_objective, "criteria": na_criteria,
                                "methodology": na_method, "lead_auditor": na_lead, "auditee": na_auditee,
                                "planned_start": na_start.isoformat(), "planned_end": na_end.isoformat(),
                            }
                            try:
                                new_ref = wf.create_audit(data, user=user)
                            except (ValueError, PermissionError) as exc:
                                st.error(str(exc))
                            else:
                                st.session_state["audit_select"] = f"{new_ref} — {na_title.strip()}"
                                ui.flash("success", f"Audit {new_ref} planned. Move it to Fieldwork when fieldwork starts.")
                                st.rerun()
            with right:
                with st.container(border=True):
                    ui.section_head("Audit lifecycle")
                    st.markdown(
                        "1. **Planned** — scope, criteria, auditor, auditee and dates agreed.\n"
                        "2. **Fieldwork** — evidence collected, walkthroughs and sample testing performed.\n"
                        "3. **Reporting** — findings validated with the auditee and report drafted.\n"
                        "4. **Completed** — conclusion issued. Open findings remain tracked to closure.\n\n"
                        "Findings can only be raised in Fieldwork or Reporting."
                    )
                with st.container(border=True):
                    ui.section_head("Finding classification")
                    st.dataframe(pd.DataFrame([
                        ["Major NC", "Critical", "Systemic or significant control failure. Blocks certification readiness."],
                        ["Minor NC", "High", "Isolated or limited control weakness. Needs corrective action."],
                        ["Observation", "Medium", "Control works but improvement is needed to reduce risk."],
                        ["OFI", "Low", "Opportunity to improve efficiency or maturity."],
                    ], columns=["Classification", "Severity", "Meaning"]), hide_index=True, use_container_width=True)
