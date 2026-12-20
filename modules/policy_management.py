"""06 - Policy Management: policy library, approval workflow, version history and review calendar."""
from __future__ import annotations

from datetime import date

import pandas as pd
import streamlit as st

from core import ui
from core import workflows as wf
from core.auth import can, current_user
from core.metrics import get_metrics
from core.scoring import days_until, policy_review_state
from database import db

POLICY_CATEGORIES = ["Governance", "Security", "Data", "Resilience", "Third Party", "Engineering", "Emerging Technology", "Operations", "People"]
POLICY_STATUSES = ["Draft", "In Review", "Approved", "Retired"]
REVIEW_TONE = {"Overdue": "red", "Due soon": "amber", "Current": "green", "Pending approval": "blue", "Retired": "grey", "Not scheduled": "grey"}

NEW_POLICY_TEMPLATE = """## 1. Purpose
State why this policy exists and the outcome it protects.

## 2. Scope
State who and what the policy applies to, including systems, data, locations and third parties.

## 3. Policy statements
1. First mandatory requirement.
2. Second mandatory requirement.
3. Third mandatory requirement.

## 4. Roles and responsibilities
Name the policy owner, control owners, managers and all workforce members.

## 5. Related documents
List related policies, standards and procedures.

## 6. Review and exceptions
State the annual review requirement, exception process and approval authority.
"""


def _review_state(policy: dict) -> str:
    return policy_review_state(policy.get("next_review_date"), policy["status"])


def _review_badge(state: str) -> str:
    return ui.badge(state, REVIEW_TONE.get(state, "grey"))


def _version_dates_text(policy: dict) -> str:
    if policy["status"] == "Approved":
        return f"Effective {policy.get('effective_date') or '—'} · Next review {policy.get('next_review_date') or '—'}"
    if policy["status"] == "In Review":
        return "Submitted for CISO approval. Effective date and next review are set on approval."
    return "Draft not yet effective. Dates are set when the CISO approves the policy."


def _render_policy_detail(policy: dict, user: dict) -> None:
    state = _review_state(policy)
    versions = db.query("SELECT * FROM policy_versions WHERE policy_ref=? ORDER BY id DESC", (policy["policy_ref"],))
    with st.container(border=True):
        ui.detail_title(
            f"{policy['policy_ref']} — {policy['title']}",
            meta=f"Version {policy['version']}  ·  {policy['category']}  ·  Owner: {policy['owner']}  ·  Classification: {policy['classification']}",
            badges=[ui.status_badge(policy["status"]), _review_badge(state), ui.badge(_version_dates_text(policy), "navy")],
        )
        doc_col, action_col = st.columns([1.65, 0.95], gap="large")
        with doc_col:
            with st.container(border=True):
                ui.section_head("Policy document", f"{policy['policy_ref']} · v{policy['version']} · {policy['status']}")
                st.markdown(policy.get("content") or "No policy content recorded.")
            st.caption(f"Change summary: {policy.get('change_summary') or 'No change summary recorded.'}")
            st.download_button(
                "Download policy text (Markdown)", data=(policy.get("content") or "").encode("utf-8"),
                file_name=f"{policy['policy_ref']}_{policy['title'].replace(' ', '_')}_v{policy['version']}.md",
                mime="text/markdown", key=f"policy_md_{policy['policy_ref']}_{policy['version']}",
            )
        with action_col:
            with st.container(border=True):
                ui.section_head("Review status")
                if state == "Overdue":
                    overdue_days = abs(days_until(policy.get("next_review_date")) or 0)
                    ui.callout("Annual review overdue", f"The review date passed {overdue_days} day(s) ago. Record a periodic review or open a new revision, and update the review date.", "bad")
                elif state == "Due soon":
                    remaining = days_until(policy.get("next_review_date")) or 0
                    ui.callout("Review due soon", f"The annual review is due in {remaining} day(s). Confirm the policy is still accurate and record the review.", "warn")
                elif state == "Pending approval" and policy["status"] == "In Review":
                    ui.callout("Awaiting CISO approval", "The policy owner has submitted this version for review. The CISO can approve it or return it to draft with comments.", "warn")
                elif state == "Pending approval":
                    ui.callout("Draft in progress", "This policy is not yet effective. Submit it for CISO review when the content is ready.", "info")
                elif state == "Current":
                    ui.callout("Approved and current", f"Approved by {policy.get('approved_by') or 'CISO'} on {str(policy.get('approved_at') or '')[:10]}. Next review is due {policy.get('next_review_date') or '—'}.", "good")
                else:
                    ui.callout("Policy status", f"This policy is {policy['status']}.", "neutral")

                can_manage = can("manage_policies", user=user)
                can_approve = can("approve_policy", user=user)

                if policy["status"] == "Draft":
                    if can_manage:
                        if st.button("Submit for CISO review", type="primary", key=f"policy_submit_{policy['policy_ref']}", use_container_width=True):
                            ui.try_action(wf.submit_policy_for_review, f"{policy['policy_ref']} submitted for CISO review.", policy["policy_ref"], user=user)
                        st.caption("After submission the CISO can approve the policy or return it to draft. Content can no longer be edited while it is In Review.")
                    else:
                        ui.callout("Read-only persona", f"{user['name']} ({user['title']}) cannot submit policies. Use Aarav Mehta (GRC Analyst), the policy owner or the CISO.", "neutral")
                elif policy["status"] == "In Review":
                    if can_approve:
                        st.markdown("**CISO approval decision**")
                        ret_note = st.text_area("Comment if returning to draft", key=f"policy_return_note_{policy['policy_ref']}", placeholder="What must change before approval?", height=70)
                        if st.button("Approve and publish policy", type="primary", key=f"policy_approve_{policy['policy_ref']}", use_container_width=True):
                            ui.try_action(wf.approve_policy, f"{policy['policy_ref']} approved and published as v{policy['version']}.", policy["policy_ref"], user=user)
                        if st.button("Return to draft", key=f"policy_return_{policy['policy_ref']}", use_container_width=True):
                            ui.try_action(wf.return_policy_to_draft, f"{policy['policy_ref']} returned to draft.", policy["policy_ref"], ret_note, user=user)
                        st.caption("Approval sets the effective date to today, sets the next review date to one year ahead and saves this version to version history.")
                    else:
                        ui.callout("Awaiting CISO approval", "Sign in as Priya Raman (CISO) to approve this policy or return it to draft.", "warn")
                elif policy["status"] == "Approved":
                    if can_manage:
                        with st.expander("Record periodic review (no content change)"):
                            review_note = st.text_input("Review outcome", key=f"policy_review_note_{policy['policy_ref']}", placeholder="Example: Reviewed with control owners; no changes required.")
                            if st.button("Record review and extend 12 months", key=f"policy_review_btn_{policy['policy_ref']}", use_container_width=True):
                                ui.try_action(wf.record_policy_review, f"Periodic review recorded for {policy['policy_ref']}. Next review extended by 12 months.", policy["policy_ref"], review_note, user=user)
                        with st.expander("Open a new revision"):
                            st.caption("The current approved version is archived. A new draft version is created and must be approved by the CISO before it takes effect.")
                            with st.form(f"new_revision_{policy['policy_ref']}"):
                                summary = st.text_input("Reason for the revision", placeholder="Example: Add generative AI rules after the new AI standard is approved.")
                                content = st.text_area("Policy content (Markdown)", value=policy.get("content") or "", height=240)
                                if st.form_submit_button("Create new draft revision", type="primary"):
                                    try:
                                        new_version = wf.new_policy_revision(policy["policy_ref"], summary, content, user=user)
                                    except (ValueError, PermissionError) as exc:
                                        st.error(str(exc))
                                    else:
                                        ui.flash("success", f"New draft revision v{new_version} opened for {policy['policy_ref']}. Submit it for CISO review when ready.")
                                        st.rerun()
                    else:
                        ui.callout("Read-only persona", f"{user['name']} ({user['title']}) cannot start a policy revision or record a review.", "neutral")
                elif policy["status"] == "Retired":
                    st.caption("Retired policies are retained for history and cannot be revised from this screen.")

        st.markdown('<div class="divider"></div>', unsafe_allow_html=True)
        ui.section_head("Version history", f"{len(versions)} archived version(s) in the policy repository")
        if versions:
            vdf = pd.DataFrame([{
                "Version": v["version"], "Title": v["title"], "Status": v["status"],
                "Change summary": v.get("change_summary") or "—", "Approved by": v.get("approved_by") or "—",
                "Approved at": str(v.get("approved_at") or "—")[:10],
            } for v in versions])
            st.dataframe(vdf, hide_index=True, use_container_width=True, height=min(260, 44 + 35 * len(vdf)), column_config={"Change summary": st.column_config.TextColumn(width="large")})
        else:
            ui.empty_state("No approved versions are archived yet. The first version is saved when the CISO approves the policy.")
        if policy["status"] != "Approved":
            st.caption(f"Working version v{policy['version']} is {policy['status']} and is not yet part of the approved version history.")


def render() -> None:
    m = get_metrics()
    user = current_user()
    users = db.query("SELECT * FROM users ORDER BY is_persona DESC, id")
    owner_names = [u["name"] for u in users]
    policies = db.query("SELECT * FROM policies ORDER BY policy_ref, id")

    ui.page_head(
        "Policy Management",
        "Maintain the information security policy set with named owners, CISO approval, version history and annual review dates. Overdue reviews are visible to management.",
        eyebrow="05 · Policy",
        chips=[f"As of {m['as_of']}", "Draft → In Review → Approved", "Version history", "Annual review cycle", "CISO approval"],
    )

    c1, c2, c3, c4, c5 = st.columns(5)
    with c1:
        st.markdown(ui.metric_card("Approved policies", m["approved_policies"], f"of {m['total_policies']} policies in the library", "green", "✓"), unsafe_allow_html=True)
    with c2:
        st.markdown(ui.metric_card("Awaiting approval", len(m["pending_policy_approvals"]), "In Review with the CISO", "amber" if m["pending_policy_approvals"] else "green", "✎"), unsafe_allow_html=True)
    with c3:
        st.markdown(ui.metric_card("Overdue reviews", len(m["overdue_policy_reviews"]), "Annual review date passed", "red" if m["overdue_policy_reviews"] else "green", "▲"), unsafe_allow_html=True)
    with c4:
        st.markdown(ui.metric_card("Reviews due in 30 days", len(m["due_soon_policy_reviews"]), "Approved policies needing review", "amber" if m["due_soon_policy_reviews"] else "green", "◷"), unsafe_allow_html=True)
    with c5:
        st.markdown(ui.metric_card("Drafts", m["draft_policies"], "Not yet submitted for review", "blue", "◐"), unsafe_allow_html=True)

    tab_library, tab_calendar, tab_new = st.tabs(["Policy library", "Review calendar", "New policy"])

    # ------------------------------------------------------------------ Library
    with tab_library:
        with st.container(border=True):
            f1, f2, f3 = st.columns([2.2, 1.3, 1.2])
            search = f1.text_input("Search policies", placeholder="Policy ref, title, owner or change summary", key="policy_search", label_visibility="collapsed")
            f_category = f2.selectbox("Category", ["All categories"] + sorted({p["category"] for p in policies}), key="policy_filter_category", label_visibility="collapsed")
            f_status = f3.selectbox("Status", ["All statuses"] + POLICY_STATUSES, key="policy_filter_status", label_visibility="collapsed")

            def _matches(p: dict) -> bool:
                hay = " ".join(str(p.get(k) or "") for k in ("policy_ref", "title", "owner", "category", "change_summary")).lower()
                if search and search.lower().strip() not in hay:
                    return False
                if f_category != "All categories" and p["category"] != f_category:
                    return False
                if f_status != "All statuses" and p["status"] != f_status:
                    return False
                return True

            filtered = [p for p in policies if _matches(p)]
            st.caption(f"Showing {len(filtered)} of {len(policies)} policies. Review state is calculated from the next review date and policy status.")
            if filtered:
                pdf = pd.DataFrame([{
                    "Ref": p["policy_ref"], "Policy": p["title"], "Category": p["category"], "Owner": p["owner"],
                    "Version": p["version"], "Status": p["status"], "Effective": p.get("effective_date") or "—",
                    "Next review": p.get("next_review_date") or "—", "Review state": _review_state(p),
                    "Change summary": p.get("change_summary") or "—",
                } for p in filtered])
                st.dataframe(pdf, hide_index=True, use_container_width=True, height=min(360, 44 + 35 * len(pdf)),
                             column_config={"Policy": st.column_config.TextColumn(width="medium"), "Change summary": st.column_config.TextColumn(width="large")})
                st.download_button("Download policy register (CSV)", data=pd.DataFrame(policies).to_csv(index=False).encode("utf-8"), file_name=f"nexora_policy_register_{date.today().isoformat()}.csv", mime="text/csv", key="policy_export")
            else:
                ui.empty_state("No policies match the current filters.")

        st.markdown("")
        options = [f"{p['policy_ref']} — {p['title']} (v{p['version']})" for p in policies]
        if not options:
            return
        if st.session_state.get("policy_select") not in options:
            preferred = next((o for o in options if o.startswith("P-008")), next((o for o in options if o.startswith("P-001")), options[0]))
            st.session_state["policy_select"] = preferred
        selected_label = st.selectbox("Inspect a policy", options, key="policy_select")
        policy_ref = selected_label.split(" — ", 1)[0]
        policy = next((p for p in policies if p["policy_ref"] == policy_ref), None)
        if policy:
            _render_policy_detail(policy, user)

    # ------------------------------------------------------------------ Calendar
    with tab_calendar:
        rows = []
        for p in policies:
            if p["status"] != "Approved":
                continue
            remaining = days_until(p.get("next_review_date"))
            rows.append({
                "Ref": p["policy_ref"], "Policy": p["title"], "Owner": p["owner"], "Version": p["version"],
                "Effective": p.get("effective_date") or "—", "Next review": p.get("next_review_date") or "—",
                "Days to review": remaining if remaining is not None else "—", "Review state": _review_state(p),
            })
        rows.sort(key=lambda r: (r["Days to review"] if isinstance(r["Days to review"], int) else 9999, r["Ref"]))
        with st.container(border=True):
            ui.section_head("Annual policy review calendar", "Approved policies ordered by the next review date")
            if rows:
                cal_df = pd.DataFrame(rows)
                st.dataframe(cal_df, hide_index=True, use_container_width=True, height=min(420, 44 + 35 * len(cal_df)), column_config={"Policy": st.column_config.TextColumn(width="medium")})
                st.download_button("Download review calendar (CSV)", data=cal_df.to_csv(index=False).encode("utf-8"), file_name=f"nexora_policy_review_calendar_{date.today().isoformat()}.csv", mime="text/csv", key="policy_calendar_export")
            else:
                ui.empty_state("No approved policies are in the review calendar.")
        with st.container(border=True):
            ui.section_head("How the annual review works")
            st.markdown(
                "- **No content change:** record a periodic review in the Policy library. The next review date moves 12 months forward and the review note is saved in the change summary.\n"
                "- **Content change:** open a new revision. The approved version is archived, a new draft version is created and the policy needs CISO approval before it takes effect.\n"
                "- **Overdue reviews:** shown in red. The policy remains in force, but the control environment shows a governance gap until the review is completed.\n"
                "- **Version history:** each approved version is kept with its change summary, approver and approval date for audit evidence."
            )

    # ------------------------------------------------------------------ New policy
    with tab_new:
        if not can("manage_policies", user=user):
            ui.callout("Read-only persona", f"{user['name']} ({user['title']}) cannot draft policies. Use Aarav Mehta (GRC Analyst), a policy owner or Priya Raman (CISO).", "warn")
        else:
            left, right = st.columns([1.65, 0.9], gap="large")
            with left:
                with st.container(border=True):
                    ui.section_head("Draft a new policy", "Starts as v1.0 in Draft. The CISO approves it before it becomes effective.")
                    with st.form("new_policy_form"):
                        np_title = st.text_input("Policy title", placeholder="Example: Clean Desk and Physical Security Policy")
                        c1, c2, c3 = st.columns(3)
                        np_category = c1.selectbox("Category", POLICY_CATEGORIES)
                        np_owner = c2.selectbox("Policy owner", owner_names, index=owner_names.index("Aarav Mehta") if "Aarav Mehta" in owner_names else 0)
                        np_class = c3.selectbox("Classification", ["Internal", "Confidential", "Public"])
                        np_summary = st.text_input("Change summary", value="Initial draft.", placeholder="Why is this policy being created?")
                        np_content = st.text_area("Policy content (Markdown)", value=NEW_POLICY_TEMPLATE, height=330)
                        submitted = st.form_submit_button("Create draft policy", type="primary")
                        if submitted:
                            data = {"title": np_title, "category": np_category, "owner": np_owner, "classification": np_class, "change_summary": np_summary, "content": np_content}
                            try:
                                new_ref = wf.create_policy(data, user=user)
                            except (ValueError, PermissionError) as exc:
                                st.error(str(exc))
                            else:
                                st.session_state["policy_select"] = f"{new_ref} — {np_title.strip()} (v1.0)"
                                ui.flash("success", f"{new_ref} drafted as v1.0. Submit it for CISO review from the Policy library.")
                                st.rerun()
            with right:
                with st.container(border=True):
                    ui.section_head("Policy lifecycle")
                    st.markdown(
                        "1. **Draft** — owner and GRC write the policy. Not yet effective.\n"
                        "2. **In Review** — submitted to the CISO. Content is frozen for approval.\n"
                        "3. **Approved** — CISO approves. Effective date is set to today and next review to 12 months ahead. The version is archived.\n"
                        "4. **Revision** — opening a new revision archives the approved version and creates a new draft with the next major version number.\n\n"
                        "Policies are never deleted. Superseded versions remain in version history as audit evidence."
                    )
                with st.container(border=True):
                    ui.section_head("What good looks like")
                    st.markdown(
                        "- A clear **purpose** and a **scope** that names systems, data and people.\n"
                        "- **Mandatory statements** that an auditor can test.\n"
                        "- A **named owner** and clear responsibilities.\n"
                        "- Links to **related policies and standards**.\n"
                        "- An **annual review** date and an exception process."
                    )
