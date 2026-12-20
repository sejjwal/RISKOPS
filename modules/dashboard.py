"""01 - Executive GRC Dashboard, management summary, deliverables and audit trail."""
from __future__ import annotations

from datetime import date

import pandas as pd
import streamlit as st

from core import charts, ui
from core.auth import current_user
from core.metrics import (
    action_by_source,
    coverage_by_theme,
    get_metrics,
    recent_activity,
)
from core.scoring import action_overdue_days, days_until
from database import db
from reports.pdf_reports import (
    REPORTS,
    build_internal_audit_report,
    build_management_summary,
    build_vendor_security_assessment,
    generate_report,
)


def _decisions(m: dict) -> list[str]:
    items = []
    for risk in m["pending_risk_acceptance"]:
        items.append(f"Approve or reject the pending risk acceptance for {risk['risk_id']} — {risk['title']} (residual {risk['residual_score']} {risk['residual_level']}).")
    for vendor in m["pending_vendor_acceptance"]:
        items.append(f"Approve or reject vendor risk acceptance for {vendor['vendor_id']} {vendor['name']} ({vendor['risk_rating']} residual risk, score {vendor['risk_score']:.1f}%).")
    for policy in m["pending_policy_approvals"]:
        items.append(f"Approve policy {policy['policy_ref']} — {policy['title']} v{policy['version']}, or return it to draft.")
    for finding in m["open_finding_list"]:
        if finding["status"] == "Ready for Verification":
            items.append(f"Verify closure evidence for audit finding {finding['finding_ref']} — {finding['title']}.")
    if not items:
        items.append("No formal approval decisions are pending. Continue monitoring overdue actions and policy reviews.")
    return items


def _priorities(m: dict) -> list[str]:
    items = []
    if m["overdue_action_list"]:
        ordered = sorted(m["overdue_action_list"], key=lambda a: action_overdue_days(a), reverse=True)
        items.append("Escalate overdue remediation actions: " + ", ".join(f"{a['action_ref']} ({a['owner']}, {action_overdue_days(a)} days)" for a in ordered) + ".")
    if m["major_open_findings"]:
        major = [f["finding_ref"] for f in m["open_finding_list"] if f["classification"] == "Major NC"]
        items.append(f"Close the {m['major_open_findings']} open major nonconformity findings, starting with " + ", ".join(major[:2]) + ".")
    if m["control_gap_list"]:
        gaps = sorted(m["control_gap_list"], key=lambda c: (c["status"] != "Not Implemented", c["maturity"], c["control_id"]))
        items.append(f"Progress the {len(gaps)} open control gaps, starting with " + ", ".join(c["control_id"] for c in gaps[:3]) + ".")
    if m["evidence_gap_list"]:
        items.append(f"Register evidence for the {len(m['evidence_gap_list'])} implemented controls that have no evidence reference.")
    if m["overdue_policy_reviews"]:
        items.append("Complete overdue policy reviews: " + ", ".join(f"{p['policy_ref']} {p['title']}" for p in m["overdue_policy_reviews"]) + ".")
    if m["vendor_reassessment_due"]:
        items.append("Complete vendor reassessments due within 30 days: " + ", ".join(f"{v['vendor_id']} {v['name']}" for v in m["vendor_reassessment_due"]) + ".")
    items.append("Hold the monthly GRC review and update risk assessments, remediation progress and the evidence register before the next management report.")
    return items


def _attention_items(m: dict) -> list[tuple[str, str, str, str]]:
    items: list[tuple[str, str, str, str]] = []
    for risk in m["pending_risk_acceptance"]:
        items.append(("amber", "Decision", f"{risk['risk_id']} — {risk['title']}", f"Residual {risk['residual_score']} {risk['residual_level']} · CISO acceptance pending"))
    for vendor in m["pending_vendor_acceptance"]:
        items.append(("amber", "Decision", f"{vendor['vendor_id']} — {vendor['name']}", f"{vendor['risk_rating']} residual risk ({vendor['risk_score']:.1f}%) · CISO acceptance pending"))
    for finding in m["open_finding_list"]:
        if finding["status"] == "Ready for Verification":
            items.append(("purple", "Verify", f"{finding['finding_ref']} — {finding['title']}", f"Corrective action Done · Internal Auditor verification required"))
    for action in sorted(m["overdue_action_list"], key=lambda a: action_overdue_days(a), reverse=True)[:5]:
        items.append(("red", "Overdue", f"{action['action_ref']} — {action['title']}", f"{action['owner']} · {action_overdue_days(action)} days overdue · {action['progress']}% complete"))
    for policy in m["overdue_policy_reviews"]:
        days_late = abs(days_until(policy.get("next_review_date")) or 0)
        items.append(("red", "Policy review", f"{policy['policy_ref']} — {policy['title']}", f"Annual review overdue by {days_late} days · Owner {policy['owner']}"))
    for finding in m["overdue_finding_list"][:3]:
        items.append(("red", "Finding overdue", f"{finding['finding_ref']} — {finding['title']}", f"{finding['classification']} · {finding['owner']} · due {finding['due_date']}"))
    return items


def _render_overview(m: dict) -> None:
    cols = st.columns(6)
    cards = [
        ("Total risks", m["total_risks"], f"{m['inherent_critical_high']} Critical/High inherent", "navy", "◈"),
        ("Critical & high risks", m["residual_critical_high"], f"Residual · {m['outside_appetite']} outside appetite", "red" if m["residual_critical_high"] else "green", "▲"),
        ("Compliance coverage", f"{m['compliance_coverage']}%", f"{m['implemented']} of {m['applicable_controls']} applicable controls", "teal", "◉"),
        ("Open audit findings", m["open_findings"], f"{m['major_open_findings']} major NC · {m['overdue_findings']} overdue", "amber" if m["open_findings"] else "green", "◎"),
        ("Overdue remediation", m["overdue_actions"], f"{m['open_actions']} open actions · {m['due_soon_actions']} due in 7 days", "red" if m["overdue_actions"] else "green", "◷"),
        ("Pending risk acceptances", len(m["pending_risk_acceptance"]) + len(m["pending_vendor_acceptance"]), f"{len(m['pending_risk_acceptance'])} risk · {len(m['pending_vendor_acceptance'])} vendor", "blue", "✎"),
    ]
    for col, (label, value, sub, tone, icon) in zip(cols, cards):
        with col:
            st.markdown(ui.metric_card(label, value, sub, tone, icon), unsafe_allow_html=True)

    # Heat map and posture gauge ------------------------------------------------
    left, right = st.columns([1.6, 1.0], gap="large")
    with left:
        with st.container(border=True):
            ui.section_head("Residual risk heat map", "Likelihood × impact · cell shows risk count and IDs")
            st.plotly_chart(charts.risk_heatmap_fig(m["risks"], "Residual"), use_container_width=True, config=charts.CHART_CONFIG)
            st.caption("Green = Low (1–4) · Yellow = Medium (5–9) · Orange = High (10–14) · Red = Critical (15–25). Residual High or Critical risk is outside risk appetite until treated or formally accepted by the CISO.")
    with right:
        with st.container(border=True):
            ui.section_head("Overall GRC posture", "Management indicator · see Management summary tab")
            posture = m["posture"]
            st.plotly_chart(charts.posture_gauge(posture["score"], posture["label"]), use_container_width=True, config=charts.CHART_CONFIG)
            drivers = sorted(posture["deductions"].items(), key=lambda item: item[1], reverse=True)
            if drivers and drivers[0][1] > 0:
                st.caption(f"Largest deduction: {drivers[0][0]} (−{drivers[0][1]:g} points). The indicator is a transparent management heuristic, not a certification result.")
            else:
                st.caption("No deductions. The indicator is a transparent management heuristic, not a certification result.")
            a, b = st.columns(2)
            with a:
                st.markdown(ui.metric_card("Open major NC", m["major_open_findings"], "Audit findings at Critical severity", "red" if m["major_open_findings"] else "green"), unsafe_allow_html=True)
            with b:
                st.markdown(ui.metric_card("Policy reviews overdue", len(m["overdue_policy_reviews"]), f"{len(m['due_soon_policy_reviews'])} due within 30 days", "red" if m["overdue_policy_reviews"] else "green"), unsafe_allow_html=True)

    # Charts row ---------------------------------------------------------------
    themes = coverage_by_theme(m["controls"])
    c1, c2, c3 = st.columns(3, gap="large")
    with c1:
        with st.container(border=True):
            ui.section_head("Compliance by ISO 27001 theme", "Implemented / applicable")
            st.plotly_chart(charts.coverage_bar(themes), use_container_width=True, config=charts.CHART_CONFIG)
    with c2:
        with st.container(border=True):
            ui.section_head("Audit findings by status", f"{m['total_findings']} findings across {len(m['audits'])} audits")
            status_counts = m["findings_by_status"]
            if any(status_counts.values()):
                st.plotly_chart(charts.status_donut(status_counts, center_label="findings"), use_container_width=True, config=charts.CHART_CONFIG)
            else:
                ui.empty_state("No audit findings recorded.")
    with c3:
        with st.container(border=True):
            ui.section_head("Open remediation by source", f"{m['open_actions']} open actions")
            source_counts = action_by_source(m["actions"])
            if source_counts:
                st.plotly_chart(charts.source_bar(source_counts), use_container_width=True, config=charts.CHART_CONFIG)
            else:
                ui.empty_state("No open remediation actions.")

    # Attention and activity ----------------------------------------------------
    att_col, act_col = st.columns([1.25, 1.0], gap="large")
    with att_col:
        with st.container(border=True):
            items = _attention_items(m)
            ui.section_head("Priority attention", f"{len(items)} item(s) need a decision or escalation")
            if items:
                html_rows = ""
                for tone, label, title, detail in items[:10]:
                    html_rows += (
                        f'<div class="attention-row">{ui.badge(label, tone)}'
                        f'<span><b>{ui.esc(title)}</b><br><span style="color:#64748B;font-size:.77rem;">{ui.esc(detail)}</span></span></div>'
                    )
                st.markdown(html_rows, unsafe_allow_html=True)
                if len(items) > 10:
                    st.caption(f"Plus {len(items) - 10} more item(s). See the remediation, audit, policy and vendor modules for full registers.")
            else:
                ui.empty_state("No overdue actions, pending approvals or findings awaiting verification.")
    with act_col:
        with st.container(border=True):
            activity = recent_activity(7)
            ui.section_head("Recent activity", "Latest entries from the audit trail")
            if activity:
                timeline = ""
                for entry in activity:
                    details = str(entry.get("details") or "")
                    if len(details) > 140:
                        details = details[:137] + "..."
                    target = f" · {entry['entity_type']} {entry.get('entity_ref') or ''}".strip()
                    timeline += (
                        f'<div class="timeline-item"><div class="timeline-date">{ui.esc(str(entry.get("timestamp") or "")[:16])} · {ui.esc(entry.get("user_name") or "")}</div>'
                        f'<div class="timeline-text"><b>{ui.esc(entry.get("action") or "")}</b>{ui.esc(target)}<br><span style="color:#64748B;font-size:.76rem;">{ui.esc(details)}</span></div></div>'
                    )
                st.markdown(timeline, unsafe_allow_html=True)
            else:
                ui.empty_state("No activity yet.")


def _render_management_summary(m: dict) -> None:
    posture = m["posture"]
    risks = sorted(m["risks"], key=lambda r: (-int(r["residual_score"]), -int(r["inherent_score"]), r["risk_id"]))
    top_drivers = sorted(posture["deductions"].items(), key=lambda item: item[1], reverse=True)
    driver_text = ", ".join(f"{name.lower()} (−{value:g})" for name, value in top_drivers if value > 0) or "no deductions"
    decisions = _decisions(m)
    priorities = _priorities(m)

    with st.container(border=True):
        ui.section_head("Management Summary Report", f"Prepared for the Executive Leadership Team and Audit Committee · As of {m['as_of']}")
        b1, b2, _ = st.columns([1.0, 1.0, 2.2])
        try:
            pdf_bytes = build_management_summary()
            b1.download_button("Download Management Summary (PDF)", data=pdf_bytes, file_name="Nexora_Management_Summary.pdf", mime="application/pdf", type="primary", key="dash_summary_pdf")
        except Exception as exc:
            b1.error(f"Could not build the PDF: {exc}")
        b2.caption("Prepared by Aarav Mehta, GRC Analyst. Report owner: Priya Raman, CISO. All data is fictional.")

        cols = st.columns(6)
        cards = [
            ("Total risks", m["total_risks"], f"{m['outside_appetite']} outside appetite", "navy"),
            ("Critical / High residual", m["residual_critical_high"], f"Inherent: {m['inherent_critical_high']}", "red" if m["residual_critical_high"] else "green"),
            ("Compliance coverage", f"{m['compliance_coverage']}%", f"{m['implemented']} of {m['applicable_controls']} applicable", "teal"),
            ("Open audit findings", m["open_findings"], f"{m['major_open_findings']} major NC", "amber" if m["open_findings"] else "green"),
            ("Overdue remediation", m["overdue_actions"], f"{m['open_actions']} actions open", "red" if m["overdue_actions"] else "green"),
            ("Pending decisions", len(m["pending_risk_acceptance"]) + len(m["pending_vendor_acceptance"]) + len(m["pending_policy_approvals"]), "Risk, vendor, policy", "blue"),
        ]
        for col, (label, value, sub, tone) in zip(cols, cards):
            with col:
                st.markdown(ui.metric_card(label, value, sub, tone), unsafe_allow_html=True)

    narrative_col, decision_col = st.columns([1.6, 1.0], gap="large")
    with narrative_col:
        with st.container(border=True):
            st.markdown("### 1. Overall posture")
            ui.callout(
                f"{posture['label']} — score {posture['score']} / 100",
                f"The posture indicator reflects {m['residual_critical_high']} residual High or Critical risks, {m['compliance_coverage']}% implemented control coverage, "
                f"{m['open_findings']} open audit findings ({m['major_open_findings']} major) and {m['overdue_actions']} overdue remediation actions. "
                f"The largest deductions are {driver_text}. This is a transparent communication heuristic, not a certification result.",
                posture["tone"],
            )
            st.markdown("### 2. Risk profile")
            st.markdown(
                f"The register holds **{m['total_risks']} risks**. **{m['inherent_critical_high']}** are Critical or High before controls; "
                f"**{m['residual_critical_high']}** remain Critical or High after current controls. **{m['outside_appetite']}** risks are outside appetite "
                f"and need active treatment or CISO acceptance. {m['risks_in_treatment']} risks are in treatment, {m['risks_accepted']} have an approved "
                f"acceptance and {len(m['pending_risk_acceptance'])} acceptance request is pending."
            )
            top_rows = pd.DataFrame([{
                "ID": r["risk_id"], "Risk": r["title"], "Owner": r["owner"],
                "Inherent": f"{r['inherent_score']} {r['inherent_level']}", "Residual": f"{r['residual_score']} {r['residual_level']}",
                "Status": r["status"], "Next review": r["review_date"] or "—",
            } for r in risks[:6]])
            st.dataframe(top_rows, hide_index=True, use_container_width=True, column_config={"Risk": st.column_config.TextColumn(width="medium")})

            st.markdown("### 3. Compliance and ISO/IEC 27001 readiness")
            st.markdown(
                f"**{m['implemented']} of {m['applicable_controls']}** applicable Annex A controls are implemented ({m['compliance_coverage']}%). "
                f"{m['partial']} controls are partially implemented and {m['not_implemented']} are not implemented. Evidence is registered for "
                f"**{m['implemented_with_evidence']} of {m['implemented']}** implemented controls ({m['evidence_coverage']}%). "
                f"{m['not_applicable']} controls are excluded with justification in the Statement of Applicability. "
                f"The open gap register contains {len(m['control_gap_list'])} control gaps and {len(m['evidence_gap_list'])} evidence gaps."
            )
            theme_df = pd.DataFrame([{"Theme": t["theme"], "Applicable": t["applicable"], "Implemented": t["implemented"], "Coverage": f"{t['coverage']}%", "Open gaps": t["partial"] + t["not_implemented"]} for t in coverage_by_theme(m["controls"])])
            st.dataframe(theme_df, hide_index=True, use_container_width=True)

            ready = [f["finding_ref"] for f in m["open_finding_list"] if f["status"] == "Ready for Verification"]
            ready_text = (
                f"{len(ready)} finding(s) ({', '.join(ready)}) are waiting for auditor verification."
                if ready else "No findings are waiting for auditor verification."
            )
            st.markdown("### 4. Internal audit")
            st.markdown(
                f"{m['audits_active']} audits are active, {m['audits_planned']} are planned and {m['audits_completed']} are completed. "
                f"The audit programme has raised **{m['total_findings']} findings**: {m['findings_by_classification']['Major NC']} major nonconformities, "
                f"{m['findings_by_classification']['Minor NC']} minor nonconformities, {m['findings_by_classification']['Observation']} observations and "
                f"{m['findings_by_classification']['OFI']} opportunities for improvement. **{m['open_findings']}** findings remain open and "
                f"**{m['overdue_findings']}** are overdue. {ready_text}"
            )

            st.markdown("### 5. Vendor risk")
            st.markdown(
                f"The vendor register contains **{m['total_vendors']} vendors**, of which {m['active_vendors']} are active. {m['approved_vendors']} are approved, "
                f"{m['conditional_vendors']} are conditional and **{m['high_risk_vendor_count']}** active assessed vendors carry High or Critical residual risk. "
                f"**{len(m['pending_vendor_acceptance'])}** risk acceptance request(s) await a CISO decision and {m['open_vendor_findings']} vendor findings are open. "
                f"{len(m['vendor_reassessment_due'])} vendor reassessment(s) are due within 30 days."
            )

            st.markdown("### 6. Policy and remediation")
            st.markdown(
                f"**{m['approved_policies']} of {m['total_policies']}** policies are approved. {len(m['pending_policy_approvals'])} policy is awaiting approval, "
                f"**{len(m['overdue_policy_reviews'])}** policy review(s) are overdue and {len(m['due_soon_policy_reviews'])} review(s) are due within 30 days. "
                f"The remediation register holds **{m['open_actions']} open actions** with an average progress of {m['avg_open_progress']}%. "
                f"**{m['overdue_actions']}** actions are overdue and {m['due_soon_actions']} are due within seven days."
            )

    with decision_col:
        with st.container(border=True):
            ui.section_head("Decisions requested", "Items that need a CISO or management decision")
            items_html = ""
            for item in decisions:
                items_html += f'<div class="attention-row"><span>{ui.badge("Decision", "amber")}</span><span>{ui.esc(item)}</span></div>'
            st.markdown(items_html, unsafe_allow_html=True)
        with st.container(border=True):
            ui.section_head("Priorities for the next 30 days", "Recommended management focus")
            items_html = ""
            for index, item in enumerate(priorities, start=1):
                items_html += f'<div class="attention-row"><span>{ui.badge(str(index), "teal")}</span><span>{ui.esc(item)}</span></div>'
            st.markdown(items_html, unsafe_allow_html=True)
        with st.container(border=True):
            ui.section_head("Posture deductions", "How the score is calculated")
            deductions_df = pd.DataFrame([{"Driver": k, "Deduction": f"−{v:g}", "Basis": b} for (k, v), b in zip(
                posture["deductions"].items(),
                [
                    f"{m['residual_critical_high']} risks × 2, capped at 24",
                    f"({100 - m['compliance_coverage']:.1f}% gap) × 0.35, capped at 18",
                    f"{m['overdue_actions']} actions × 1.5, capped at 15",
                    f"{m['major_open_findings']} findings × 3, capped at 12",
                    f"{m['overdue_findings']} findings × 1, capped at 6",
                    f"{len(m['pending_vendor_acceptance'])} requests × 1, capped at 5",
                ],
            )])
            st.dataframe(deductions_df, hide_index=True, use_container_width=True)


def _render_deliverables() -> None:
    ui.callout(
        "Seven GRC deliverables, generated live from the database",
        "Each PDF uses the current risk register, control assessment, vendor register, audit findings and remediation data. Download them for an interview portfolio or an audit evidence pack. All content is fictional.",
        "info",
    )
    vendors = db.query("SELECT vendor_id, name FROM vendors ORDER BY vendor_id")
    audits = db.query("SELECT audit_ref, title FROM audits ORDER BY audit_ref")
    items = list(REPORTS)
    for start in range(0, len(items), 2):
        cols = st.columns(2, gap="large")
        for col, item in zip(cols, items[start:start + 2]):
            with col:
                with st.container(border=True):
                    st.markdown(f"**{item['title']}**")
                    st.caption(item["description"])
                    filename = item["filename"]
                    try:
                        if item["key"] == "vendor_assessment":
                            options = ["All vendors"] + [f"{v['vendor_id']} — {v['name']}" for v in vendors]
                            selected = st.selectbox("Report scope", options, key="report_vendor_select")
                            if selected == "All vendors":
                                data = build_vendor_security_assessment()
                            else:
                                vendor_ref = selected.split(" — ", 1)[0]
                                data = build_vendor_security_assessment(vendor_ref=vendor_ref)
                                filename = filename.replace(".pdf", f"_{vendor_ref}.pdf")
                        elif item["key"] == "internal_audit":
                            options = [f"{a['audit_ref']} — {a['title']}" for a in audits]
                            default_index = next((i for i, a in enumerate(audits) if a["audit_ref"] == "AUD-001"), 0)
                            selected = st.selectbox("Audit report scope", options, index=default_index, key="report_audit_select")
                            audit_ref = selected.split(" — ", 1)[0]
                            data = build_internal_audit_report(audit_ref=audit_ref)
                            filename = filename.replace(".pdf", f"_{audit_ref}.pdf")
                        else:
                            data = generate_report(item["key"])
                        st.download_button(
                            f"Download {item['title']} (PDF)", data=data, file_name=f"Nexora_{filename}",
                            mime="application/pdf", type="primary", key=f"download_{item['key']}",
                        )
                        st.caption(f"Generated from live data · {len(data) / 1024:.1f} KB")
                    except Exception as exc:
                        st.error(f"Could not generate this report: {exc}")

    with st.container(border=True):
        ui.section_head("CSV data packs", "Raw registers for Excel, audit sampling or further analysis")
        packs = [
            ("Risk register", "SELECT * FROM risks ORDER BY risk_id", "nexora_risk_register.csv", "dl_csv_risks"),
            ("ISO 27001 SoA control record", "SELECT * FROM controls ORDER BY id", "nexora_soa_control_record.csv", "dl_csv_controls"),
            ("Remediation actions", "SELECT * FROM remediation_actions ORDER BY action_ref", "nexora_remediation_actions.csv", "dl_csv_actions"),
            ("Vendor register", "SELECT * FROM vendors ORDER BY vendor_id", "nexora_vendor_register.csv", "dl_csv_vendors"),
            ("Audit findings", "SELECT * FROM audit_findings ORDER BY finding_ref", "nexora_audit_findings.csv", "dl_csv_findings"),
            ("Policy register", "SELECT * FROM policies ORDER BY policy_ref", "nexora_policy_register.csv", "dl_csv_policies"),
        ]
        pcols = st.columns(3)
        for index, (label, sql, filename, key) in enumerate(packs):
            df = pd.DataFrame(db.query(sql))
            with pcols[index % 3]:
                st.download_button(label, data=df.to_csv(index=False).encode("utf-8"), file_name=filename, mime="text/csv", key=key, use_container_width=True)


def _render_audit_trail() -> None:
    logs = db.query("SELECT * FROM audit_log ORDER BY timestamp DESC, id DESC LIMIT 1000")
    with st.container(border=True):
        ui.section_head("Audit trail", "Every create, update, approval and verification action is recorded")
        f1, f2, f3 = st.columns([2.0, 1.2, 1.2])
        search = f1.text_input("Search the audit trail", placeholder="User, action, entity or details", key="trail_search", label_visibility="collapsed")
        entity_types = ["All entity types"] + sorted({entry["entity_type"] for entry in logs})
        f_entity = f2.selectbox("Entity type", entity_types, key="trail_entity", label_visibility="collapsed")
        user_names = ["All users"] + sorted({entry["user_name"] for entry in logs})
        f_user = f3.selectbox("User", user_names, key="trail_user", label_visibility="collapsed")

        def _matches(entry: dict) -> bool:
            hay = " ".join(str(entry.get(k) or "") for k in ("user_name", "role", "action", "entity_type", "entity_ref", "details")).lower()
            if search and search.lower().strip() not in hay:
                return False
            if f_entity != "All entity types" and entry["entity_type"] != f_entity:
                return False
            if f_user != "All users" and entry["user_name"] != f_user:
                return False
            return True

        filtered = [entry for entry in logs if _matches(entry)]
        st.caption(f"Showing {len(filtered)} of the latest {len(logs)} audit trail entries (maximum 1,000 loaded). Entries are ordered newest first.")
        if filtered:
            tdf = pd.DataFrame([{
                "Timestamp": entry["timestamp"], "User": entry["user_name"], "Role": entry["role"], "Action": entry["action"],
                "Entity type": entry["entity_type"], "Entity ref": entry.get("entity_ref") or "—", "Details": entry.get("details") or "",
            } for entry in filtered])
            st.dataframe(tdf, hide_index=True, use_container_width=True, height=600, column_config={"Details": st.column_config.TextColumn(width="large")})
            st.download_button("Download filtered audit trail (CSV)", data=tdf.to_csv(index=False).encode("utf-8"), file_name=f"nexora_audit_trail_{date.today().isoformat()}.csv", mime="text/csv", key="trail_export")
        else:
            ui.empty_state("No audit trail entries match the current filters.")


def render() -> None:
    m = get_metrics()
    user = current_user()
    ui.hero(
        "Nexora Technologies Pvt. Ltd.  ·  GRC Program Office",
        "Enterprise GRC Command Center",
        f"One view of risk exposure, ISO/IEC 27001 readiness, third-party risk, audit findings, policy health and remediation. Prepared for the CISO, management and the Audit Committee. As of {m['as_of']}.",
        chips=[
            f"Signed in as {user['name']} · {user['title']}",
            "250 employees", "Cloud-hosted platform", "ISO/IEC 27001:2022", "NIST CSF 2.0",
        ],
    )
    tab_overview, tab_summary, tab_reports, tab_trail = st.tabs(["Executive overview", "Management summary", "Reports & deliverables", "Audit trail"])
    with tab_overview:
        _render_overview(m)
    with tab_summary:
        _render_management_summary(m)
    with tab_reports:
        _render_deliverables()
    with tab_trail:
        _render_audit_trail()
