"""Streamlit theme, HTML components and small UI helpers."""
from __future__ import annotations

import html
from typing import Any, Callable, Iterable

import streamlit as st


def inject_css() -> None:
    st.markdown(
        """
<style>
:root { --navy:#0B1F3A; --ink:#0F172A; --muted:#64748B; --line:#E2E8F0; --bg:#F3F6FB; --teal:#0F766E; --accent:#2563EB; }
html, body, [class*="css"] { font-family: "Inter", "Segoe UI", system-ui, -apple-system, sans-serif; }
.stApp { background: #F3F6FB; }
header[data-testid="stHeader"] { background: rgba(243,246,251,.88); backdrop-filter: blur(8px); }
.block-container { padding-top: 1.55rem; padding-bottom: 3rem; max-width: 1560px; }
#MainMenu, footer { visibility: hidden; }

section[data-testid="stSidebar"] { background: linear-gradient(180deg,#081A33 0%,#0E2947 55%,#0B223D 100%); border-right: 1px solid #0B1F3A; }
section[data-testid="stSidebar"] > div { padding-top: 1rem; }
section[data-testid="stSidebar"] h1, section[data-testid="stSidebar"] h2, section[data-testid="stSidebar"] h3 { color: #FFFFFF !important; }
section[data-testid="stSidebar"] p { color: #CBD5E1; }
section[data-testid="stSidebar"] .stCaption, section[data-testid="stSidebar"] small { color: #94A3B8 !important; }
section[data-testid="stSidebar"] hr { border-color: rgba(255,255,255,.12); margin: 12px 0; }
section[data-testid="stSidebar"] div[role="radiogroup"] { gap: 4px; }
section[data-testid="stSidebar"] div[role="radiogroup"] > label { display: flex; align-items: center; padding: 9px 11px; border-radius: 10px; margin: 0 0 2px 0; cursor: pointer; border: 1px solid transparent; transition: .15s ease; width: 100%; }
section[data-testid="stSidebar"] div[role="radiogroup"] > label:hover { background: rgba(255,255,255,.07); }
section[data-testid="stSidebar"] div[role="radiogroup"] > label:has(input:checked) { background: linear-gradient(90deg, rgba(45,212,191,.22), rgba(45,212,191,.04)); border: 1px solid rgba(45,212,191,.38); }
section[data-testid="stSidebar"] div[role="radiogroup"] > label:has(input:checked) p { color: #5EEAD4 !important; font-weight: 700; }
section[data-testid="stSidebar"] div[role="radiogroup"] label p { font-size: .89rem; font-weight: 500; color: #CBD5E1 !important; margin: 0; }
section[data-testid="stSidebar"] div[role="radiogroup"] label > div:first-child { display: none; }
section[data-testid="stSidebar"] label { color: #CBD5E1 !important; font-size: .78rem; font-weight: 600; }
section[data-testid="stSidebar"] div[data-baseweb="select"] > div { background: rgba(255,255,255,.08) !important; border: 1px solid rgba(255,255,255,.16) !important; border-radius: 10px !important; color: #F8FAFC !important; }
section[data-testid="stSidebar"] div[data-baseweb="select"] span { color: #F8FAFC !important; }
section[data-testid="stSidebar"] div[data-baseweb="select"] svg { fill: #94A3B8; }
div[data-baseweb="popover"] ul { background: #FFFFFF !important; }
div[data-baseweb="popover"] li { color: #0F172A !important; }

.stButton > button, .stDownloadButton > button, .stFormSubmitButton > button { border-radius: 10px !important; font-weight: 650 !important; font-size: .84rem !important; border: 1px solid #CBD5E1 !important; background: #FFFFFF !important; color: #0F172A !important; padding: .42rem .85rem !important; transition: .15s ease; min-height: 2.25rem; }
.stButton > button:hover, .stDownloadButton > button:hover, .stFormSubmitButton > button:hover { border-color: #0F766E !important; color: #0F766E !important; background: #F0FDFA !important; }
.stButton > button[kind="primary"], .stButton > button[kind="primaryFormSubmit"], .stDownloadButton > button[kind="primary"], .stFormSubmitButton > button[kind="primaryFormSubmit"], button[data-testid="stBaseButton-primary"] { background: linear-gradient(135deg,#0F766E,#0E7490) !important; color: #FFFFFF !important; border: none !important; box-shadow: 0 6px 16px rgba(15,118,110,.22); }
.stButton > button[kind="primary"]:hover, .stDownloadButton > button[kind="primary"]:hover, button[data-testid="stBaseButton-primary"]:hover { background: linear-gradient(135deg,#0D5F59,#0C627A) !important; color: #FFFFFF !important; transform: translateY(-1px); }
.stButton > button:disabled, .stDownloadButton > button:disabled { opacity: .45; }

div[data-baseweb="input"], div[data-baseweb="textarea"], div[data-baseweb="base-input"] { border-radius: 9px !important; }
div[data-baseweb="input"], div[data-baseweb="textarea"] { border-color: #CBD5E1 !important; background: #FFFFFF !important; }
div[data-baseweb="select"] > div { border-radius: 9px !important; border-color: #CBD5E1 !important; background: #FFFFFF !important; }
.stTextInput input, .stTextArea textarea, .stDateInput input, .stNumberInput input { font-size: .87rem !important; color: #0F172A !important; }
.stMultiSelect div[data-baseweb="select"] > div { background: #FFFFFF !important; }

/* Streamlit 1.41: st.container(border=True) gets a hashed emotion class; plain layout wrappers use st-emotion-cache-0. */
div[data-testid="stVerticalBlockBorderWrapper"]:not(.st-emotion-cache-0) { background: #FFFFFF; border: 1px solid #E2E8F0 !important; border-radius: 14px; padding: 1.0rem 1.1rem; box-shadow: 0 4px 20px rgba(15,23,42,.035); }
div[data-testid="stExpander"] { background: #FFFFFF; border: 1px solid #E2E8F0 !important; border-radius: 12px !important; overflow: hidden; }
div[data-testid="stExpander"] summary { font-weight: 650; color: #0B1F3A; }
div[data-testid="stDataFrame"] { border: 1px solid #E2E8F0; border-radius: 12px; overflow: hidden; background: #FFFFFF; }
div[data-testid="stAlert"] { border-radius: 12px; }

button[data-baseweb="tab"] { padding: 9px 14px !important; font-weight: 650 !important; color: #64748B !important; font-size: .88rem !important; }
button[data-baseweb="tab"][aria-selected="true"] { color: #0F766E !important; }
div[data-baseweb="tab-highlight"] { background-color: #0F766E !important; height: 3px !important; }
div[data-baseweb="tab-border"] { background-color: #E2E8F0 !important; }

/* Custom HTML components */
.hero { background: linear-gradient(118deg,#0A1D36 0%,#123A60 58%,#0F5F63 135%); border-radius: 20px; padding: 25px 28px 23px; color: #FFFFFF; margin-bottom: 16px; position: relative; overflow: hidden; box-shadow: 0 14px 34px rgba(11,31,58,.18); }
.hero:after { content: ""; position: absolute; right: -70px; top: -80px; width: 280px; height: 280px; border-radius: 50%; background: radial-gradient(circle, rgba(45,212,191,.28), transparent 68%); pointer-events: none; }
.hero .eyebrow { font-size: .69rem; letter-spacing: .15em; text-transform: uppercase; color: #99F6E4; font-weight: 800; margin-bottom: 6px; }
.hero h1 { font-size: 1.9rem; font-weight: 800; letter-spacing: -.025em; margin: 0 0 6px 0; color: #FFFFFF; line-height: 1.15; }
.hero p { color: #CBD5E1; font-size: .92rem; margin: 0; max-width: 920px; line-height: 1.55; }
.hero-meta { display: flex; gap: 8px; flex-wrap: wrap; margin-top: 14px; }
.hero-chip { background: rgba(255,255,255,.10); border: 1px solid rgba(255,255,255,.16); color: #E2E8F0; border-radius: 999px; padding: 4px 11px; font-size: .72rem; font-weight: 600; }
.page-head { margin-bottom: 14px; }
.page-head .eyebrow { font-size: .7rem; letter-spacing: .13em; text-transform: uppercase; color: #0F766E; font-weight: 800; margin-bottom: 4px; }
.page-head h1 { font-size: 1.66rem; font-weight: 800; letter-spacing: -.025em; color: #0B1F3A; margin: 0 0 5px 0; line-height: 1.2; }
.page-head p { color: #64748B; font-size: .9rem; max-width: 980px; margin: 0; line-height: 1.5; }
.page-chips { display: flex; gap: 7px; flex-wrap: wrap; margin-top: 10px; }
.page-chip { background: #E8EEF6; color: #34506F; border-radius: 999px; padding: 3px 10px; font-size: .7rem; font-weight: 650; }
.section-head { display: flex; align-items: baseline; justify-content: space-between; gap: 10px; margin: 4px 0 8px 0; }
.section-head h3 { font-size: 1.0rem; font-weight: 750; color: #0B1F3A; margin: 0; letter-spacing: -.01em; }
.section-head span { font-size: .76rem; color: #64748B; }
.metric-card { background: #FFFFFF; border: 1px solid #E2E8F0; border-radius: 14px; padding: 14px 16px 13px 19px; box-shadow: 0 4px 18px rgba(15,23,42,.035); position: relative; overflow: hidden; min-height: 108px; margin-bottom: 8px; }
.metric-card:before { content: ""; position: absolute; left: 0; top: 0; bottom: 0; width: 4px; background: var(--accent-color, #0F766E); }
.metric-card.tone-navy { --accent-color: #0B1F3A; }
.metric-card.tone-teal { --accent-color: #0F766E; }
.metric-card.tone-red { --accent-color: #DC2626; }
.metric-card.tone-amber { --accent-color: #D97706; }
.metric-card.tone-green { --accent-color: #16A34A; }
.metric-card.tone-blue { --accent-color: #2563EB; }
.metric-card.tone-purple { --accent-color: #7C3AED; }
.metric-label { font-size: .67rem; font-weight: 750; color: #64748B; text-transform: uppercase; letter-spacing: .085em; margin-bottom: 5px; display: flex; justify-content: space-between; align-items: center; gap: 6px; }
.metric-icon { font-size: .95rem; opacity: .75; }
.metric-value { font-size: 1.86rem; font-weight: 800; color: #0F172A; line-height: 1.05; letter-spacing: -.02em; }
.metric-sub { font-size: .75rem; color: #64748B; margin-top: 6px; line-height: 1.35; }

.badge { display: inline-block; padding: 3px 9px; border-radius: 999px; font-size: .69rem; font-weight: 750; letter-spacing: .01em; white-space: nowrap; line-height: 1.35; }
.badge-critical { background: #FEE2E2; color: #B91C1C; }
.badge-high { background: #FFEDD5; color: #C2410C; }
.badge-medium { background: #FEF3C7; color: #92400E; }
.badge-low { background: #DCFCE7; color: #15803D; }
.badge-green { background: #DCFCE7; color: #15803D; }
.badge-teal { background: #CCFBF1; color: #0F766E; }
.badge-blue { background: #DBEAFE; color: #1D4ED8; }
.badge-purple { background: #EDE9FE; color: #6D28D9; }
.badge-amber { background: #FEF3C7; color: #92400E; }
.badge-grey { background: #F1F5F9; color: #475569; }
.badge-navy { background: #E2E8F0; color: #0B1F3A; }
.badge-red { background: #FEE2E2; color: #B91C1C; }

.callout { border-radius: 12px; padding: 11px 14px; margin: 6px 0 10px 0; border-left: 4px solid #2563EB; background: #EFF6FF; font-size: .84rem; line-height: 1.5; color: #1E293B; }
.callout b { display: block; margin-bottom: 2px; color: #0B1F3A; font-size: .86rem; }
.callout.good { background: #F0FDF4; border-left-color: #16A34A; }
.callout.warn { background: #FFFBEB; border-left-color: #D97706; }
.callout.bad { background: #FEF2F2; border-left-color: #DC2626; }
.callout.neutral { background: #F8FAFC; border-left-color: #64748B; }

.detail-title { font-size: 1.22rem; font-weight: 800; color: #0B1F3A; margin: 0 0 4px 0; letter-spacing: -.015em; line-height: 1.3; }
.detail-meta { color: #64748B; font-size: .79rem; margin-bottom: 8px; line-height: 1.5; }
.badge-row { display: flex; flex-wrap: wrap; gap: 6px; margin: 6px 0 10px 0; align-items: center; }
.kv-grid { display: grid; grid-template-columns: repeat(2, minmax(0,1fr)); gap: 11px 18px; margin: 10px 0 6px 0; }
.kv-label { font-size: .66rem; text-transform: uppercase; letter-spacing: .085em; color: #64748B; font-weight: 750; }
.kv-value { font-size: .85rem; color: #0F172A; margin-top: 2px; line-height: 1.45; word-wrap: break-word; }
.timeline-item { border-left: 2px solid #CBD5E1; padding: 0 0 13px 15px; margin-left: 6px; position: relative; }
.timeline-item:last-child { padding-bottom: 2px; }
.timeline-item:before { content: ""; position: absolute; left: -5.5px; top: 3px; width: 9px; height: 9px; border-radius: 50%; background: #0F766E; box-shadow: 0 0 0 3px #CCFBF1; }
.timeline-date { font-size: .67rem; color: #64748B; font-weight: 700; text-transform: uppercase; letter-spacing: .05em; }
.timeline-text { font-size: .82rem; color: #1E293B; margin-top: 2px; line-height: 1.45; }
.empty { background: #F8FAFC; border: 1px dashed #CBD5E1; border-radius: 12px; padding: 18px 14px; text-align: center; color: #64748B; font-size: .84rem; }
.mini-bar { height: 6px; background: #E2E8F0; border-radius: 999px; overflow: hidden; min-width: 70px; }
.mini-bar > div { height: 100%; border-radius: 999px; }
.progress-row { display: flex; align-items: center; gap: 9px; }
.progress-row .mini-bar { flex: 1; }
.progress-row span { font-size: .74rem; font-weight: 700; color: #1E293B; min-width: 34px; text-align: right; }
.q-card { border: 1px solid #E2E8F0; border-radius: 11px; padding: 10px 12px; margin-bottom: 8px; background: #FCFDFF; }
.q-cat { font-size: .63rem; font-weight: 800; text-transform: uppercase; letter-spacing: .08em; color: #0F766E; }
.q-text { font-size: .84rem; color: #1E293B; margin-top: 2px; line-height: 1.4; }
.divider { height: 1px; background: #E2E8F0; margin: 12px 0; }
.side-brand { display: flex; align-items: center; gap: 10px; margin-bottom: 4px; }
.side-mark { width: 38px; height: 38px; border-radius: 11px; background: linear-gradient(135deg,#2DD4BF,#0E7490); display: flex; align-items: center; justify-content: center; font-size: 1.15rem; box-shadow: 0 6px 18px rgba(13,148,136,.35); }
.side-name { font-size: 1.25rem; font-weight: 800; color: #FFFFFF; letter-spacing: .04em; line-height: 1.05; }
.side-sub { font-size: .64rem; color: #5EEAD4; letter-spacing: .13em; text-transform: uppercase; font-weight: 750; margin-top: 2px; }
.side-company { font-size: .78rem; color: #CBD5E1; line-height: 1.4; margin: 10px 0 2px 0; }
.side-company b { color: #FFFFFF; }
.side-label { font-size: .64rem; color: #7DD3FC; letter-spacing: .14em; text-transform: uppercase; font-weight: 800; margin: 12px 0 4px 0; }
.side-foot { font-size: .68rem; color: #7C93AD; line-height: 1.5; margin-top: 8px; }
.attention-row { display: flex; align-items: flex-start; gap: 8px; padding: 7px 0; border-bottom: 1px solid #EEF2F7; font-size: .82rem; color: #1E293B; line-height: 1.45; }
.attention-row:last-child { border-bottom: none; }
.attention-row b { color: #0B1F3A; }
@media (max-width: 900px) { .hero h1 { font-size: 1.5rem; } .hero { padding: 20px; } .kv-grid { grid-template-columns: 1fr; } }
</style>
""",
        unsafe_allow_html=True,
    )


def esc(value: Any) -> str:
    if value is None:
        return ""
    return html.escape(str(value))


def badge(text: Any, tone: str = "grey") -> str:
    return f'<span class="badge badge-{esc(tone)}">{esc(text)}</span>'


def level_tone(level: str | None) -> str:
    return {"Critical": "critical", "High": "high", "Medium": "medium", "Low": "low"}.get(level or "", "grey")


def level_badge(level: str | None) -> str:
    if not level:
        return badge("Not rated", "grey")
    return badge(level, level_tone(level))


_STATUS_TONES = {
    "closed": "green", "done": "green", "approved": "green", "implemented": "green", "completed": "green", "current": "green",
    "in remediation": "amber", "in progress": "amber", "partially implemented": "amber", "pending": "amber", "conditional": "amber",
    "due soon": "amber", "reporting": "amber", "in review": "amber", "fieldwork": "amber", "minor nc": "amber",
    "ready for verification": "purple",
    "open": "blue", "planned": "blue", "prospect": "blue", "draft": "blue", "monitoring": "blue", "due diligence": "blue",
    "major nc": "red", "critical": "red", "overdue": "red", "rejected": "red", "not implemented": "red", "offboarded": "red", "blocked": "red",
    "high": "high", "accepted": "teal",
    "observation": "grey", "medium": "grey", "not applicable": "grey", "retired": "grey", "cancelled": "grey",
}


def status_badge(status: str | None) -> str:
    text = status or "Unknown"
    return badge(text, _STATUS_TONES.get(text.lower(), "grey"))


def priority_badge(priority: str | None) -> str:
    return badge(priority or "Medium", level_tone(priority or "Medium"))


def acceptance_badge(status: str | None) -> str:
    mapping = {
        "Not Requested": "grey", "Not Required": "grey", "Pending": "amber", "Approved": "green", "Rejected": "red",
    }
    return badge(status or "Not Requested", mapping.get(status or "", "grey"))


def metric_card(label: str, value: Any, sub: str = "", tone: str = "teal", icon: str = "") -> str:
    return (
        f'<div class="metric-card tone-{esc(tone)}">'
        f'<div class="metric-label"><span>{esc(label)}</span><span class="metric-icon">{esc(icon)}</span></div>'
        f'<div class="metric-value">{esc(value)}</div>'
        f'<div class="metric-sub">{esc(sub)}</div>'
        f'</div>'
    )


def hero(eyebrow: str, title: str, subtitle: str, chips: Iterable[str] = ()) -> None:
    chip_html = "".join(f'<span class="hero-chip">{esc(chip)}</span>' for chip in chips)
    st.markdown(
        f'<div class="hero"><div class="eyebrow">{esc(eyebrow)}</div><h1>{esc(title)}</h1>'
        f'<p>{esc(subtitle)}</p>' + (f'<div class="hero-meta">{chip_html}</div>' if chip_html else "") + "</div>",
        unsafe_allow_html=True,
    )


def page_head(title: str, subtitle: str = "", eyebrow: str = "", chips: Iterable[str] = ()) -> None:
    chip_html = "".join(f'<span class="page-chip">{esc(chip)}</span>' for chip in chips)
    eyebrow_html = f'<div class="eyebrow">{esc(eyebrow)}</div>' if eyebrow else ""
    st.markdown(
        f'<div class="page-head">{eyebrow_html}<h1>{esc(title)}</h1>'
        + (f"<p>{esc(subtitle)}</p>" if subtitle else "")
        + (f'<div class="page-chips">{chip_html}</div>' if chip_html else "")
        + "</div>",
        unsafe_allow_html=True,
    )


def section_head(title: str, subtitle: str = "") -> None:
    st.markdown(
        f'<div class="section-head"><h3>{esc(title)}</h3>' + (f"<span>{esc(subtitle)}</span>" if subtitle else "") + "</div>",
        unsafe_allow_html=True,
    )


def callout(title: str, body: str, tone: str = "info") -> None:
    st.markdown(f'<div class="callout {esc(tone)}"><b>{esc(title)}</b>{esc(body)}</div>', unsafe_allow_html=True)


def empty_state(text: str) -> None:
    st.markdown(f'<div class="empty">{esc(text)}</div>', unsafe_allow_html=True)


def detail_title(title: str, meta: str = "", badges: Iterable[str] = ()) -> None:
    badge_html = "".join(badges)
    st.markdown(
        f'<div class="detail-title">{esc(title)}</div>'
        + (f'<div class="detail-meta">{esc(meta)}</div>' if meta else "")
        + (f'<div class="badge-row">{badge_html}</div>' if badge_html else ""),
        unsafe_allow_html=True,
    )


def kv_grid(items: list[tuple[str, Any]]) -> None:
    cells = "".join(
        f'<div><div class="kv-label">{esc(label)}</div><div class="kv-value">{esc(value) if value not in (None, "") else "—"}</div></div>'
        for label, value in items
    )
    st.markdown(f'<div class="kv-grid">{cells}</div>', unsafe_allow_html=True)


def progress_html(value: int | float, color: str = "#0F766E") -> str:
    pct_value = max(0, min(100, int(value or 0)))
    return (
        f'<div class="progress-row"><div class="mini-bar"><div style="width:{pct_value}%;background:{color};"></div></div>'
        f"<span>{pct_value}%</span></div>"
    )


def flash(kind: str, message: str) -> None:
    """Queue a message for the next run (survives st.rerun)."""
    st.session_state["_flash"] = (kind, message)


def consume_flash() -> None:
    item = st.session_state.pop("_flash", None)
    if not item:
        return
    kind, message = item
    if kind == "success":
        st.success(message)
    elif kind == "warning":
        st.warning(message)
    elif kind == "info":
        st.info(message)
    else:
        st.error(message)


def try_action(fn: Callable, success_message: str, *args: Any, **kwargs: Any) -> Any:
    """Run a workflow. On success flash a message and rerun; on rule error show it."""
    try:
        result = fn(*args, **kwargs)
    except (ValueError, PermissionError) as exc:
        st.error(str(exc))
        return None
    flash("success", success_message)
    st.rerun()
    return result

