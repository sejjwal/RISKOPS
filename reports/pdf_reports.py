"""Board-ready PDF deliverables built with ReportLab.

Each public build_* function returns PDF bytes, so the same code serves the
Streamlit download buttons, the sample report generator and the tests.
"""
from __future__ import annotations

import io
from datetime import date
from pathlib import Path
from typing import Any, Iterable, Mapping
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    HRFlowable,
    ListFlowable,
    ListItem,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from core.metrics import (
    coverage_by_nist_function,
    coverage_by_theme,
    get_metrics,
)
from core.scoring import (
    RISK_APPETITE_THRESHOLD,
    action_overdue_days,
    days_until,
    today_iso,
)
from database import db

ROOT = Path(__file__).resolve().parents[1]
GENERATED_DIR = ROOT / "reports" / "generated"

# ---------------------------------------------------------------------------
# Palette and paragraph styles
# ---------------------------------------------------------------------------
NAVY = HexColor("#0B1F3A")
NAVY_2 = HexColor("#16345C")
TEAL = HexColor("#0F766E")
TEAL_LIGHT = HexColor("#CCFBF1")
ACCENT = HexColor("#2563EB")
INK = HexColor("#1E293B")
MUTED = HexColor("#64748B")
LINE = HexColor("#DCE3EC")
PANEL = HexColor("#F8FAFC")
WHITE = colors.white
GREEN = HexColor("#15803D")
GREEN_BG = HexColor("#DCFCE7")
AMBER = HexColor("#B45309")
AMBER_BG = HexColor("#FEF3C7")
ORANGE_BG = HexColor("#FFEDD5")
RED = HexColor("#B91C1C")
RED_BG = HexColor("#FEE2E2")
BLUE_BG = HexColor("#EFF6FF")

TONE = {
    "info": (BLUE_BG, ACCENT),
    "good": (HexColor("#F0FDF4"), GREEN),
    "warn": (HexColor("#FFFBEB"), AMBER),
    "bad": (HexColor("#FEF2F2"), RED),
    "neutral": (PANEL, MUTED),
}

STYLES = {
    "body": ParagraphStyle("body", fontName="Helvetica", fontSize=8.8, leading=12.8, textColor=INK, spaceAfter=5),
    "body_small": ParagraphStyle("body_small", fontName="Helvetica", fontSize=7.8, leading=11.0, textColor=INK, spaceAfter=3),
    "muted": ParagraphStyle("muted", fontName="Helvetica", fontSize=7.2, leading=9.8, textColor=MUTED),
    "kicker": ParagraphStyle("kicker", fontName="Helvetica-Bold", fontSize=7.2, leading=9.5, textColor=HexColor("#99F6E4"), spaceAfter=4),
    "h1": ParagraphStyle("h1", fontName="Helvetica-Bold", fontSize=19, leading=23, textColor=WHITE, spaceAfter=5),
    "subtitle": ParagraphStyle("subtitle", fontName="Helvetica", fontSize=9.2, leading=12.5, textColor=HexColor("#CBD5E1")),
    "h2": ParagraphStyle("h2", fontName="Helvetica-Bold", fontSize=12.2, leading=15.5, textColor=NAVY, spaceBefore=9, spaceAfter=4),
    "h3": ParagraphStyle("h3", fontName="Helvetica-Bold", fontSize=9.6, leading=12.5, textColor=NAVY, spaceBefore=6, spaceAfter=2),
    "cell": ParagraphStyle("cell", fontName="Helvetica", fontSize=7.2, leading=9.2, textColor=INK),
    "cell_center": ParagraphStyle("cell_center", fontName="Helvetica", fontSize=7.2, leading=9.2, textColor=INK, alignment=1),
    "cell_small": ParagraphStyle("cell_small", fontName="Helvetica", fontSize=6.6, leading=8.4, textColor=INK),
    "cell_small_center": ParagraphStyle("cell_small_center", fontName="Helvetica", fontSize=6.6, leading=8.4, textColor=INK, alignment=1),
    "head": ParagraphStyle("head", fontName="Helvetica-Bold", fontSize=7.0, leading=8.8, textColor=WHITE),
    "head_center": ParagraphStyle("head_center", fontName="Helvetica-Bold", fontSize=7.0, leading=8.8, textColor=WHITE, alignment=1),
    "kpi_label": ParagraphStyle("kpi_label", fontName="Helvetica-Bold", fontSize=6.4, leading=8, textColor=MUTED),
    "kpi_value": ParagraphStyle("kpi_value", fontName="Helvetica-Bold", fontSize=17, leading=20, textColor=NAVY, spaceBefore=2),
    "kpi_sub": ParagraphStyle("kpi_sub", fontName="Helvetica", fontSize=6.4, leading=8, textColor=MUTED, spaceBefore=1),
    "callout_title": ParagraphStyle("callout_title", fontName="Helvetica-Bold", fontSize=8.4, leading=11, textColor=NAVY, spaceAfter=2),
    "callout_body": ParagraphStyle("callout_body", fontName="Helvetica", fontSize=8.0, leading=11.2, textColor=INK),
    "bullet": ParagraphStyle("bullet", fontName="Helvetica", fontSize=8.2, leading=11.4, textColor=INK),
    "heat_count": ParagraphStyle("heat_count", fontName="Helvetica-Bold", fontSize=10.5, leading=12, textColor=NAVY, alignment=1),
    "heat_ids": ParagraphStyle("heat_ids", fontName="Helvetica", fontSize=5.9, leading=7.2, textColor=INK, alignment=1),
    "heat_axis": ParagraphStyle("heat_axis", fontName="Helvetica-Bold", fontSize=6.4, leading=8, textColor=INK, alignment=1),
    "heat_axis_left": ParagraphStyle("heat_axis_left", fontName="Helvetica-Bold", fontSize=6.4, leading=8, textColor=INK),
}


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------
def _esc(value: Any) -> str:
    if value is None:
        return "-"
    text = str(value).strip()
    return escape(text) if text else "-"


def _p(text: Any, style: str = "body") -> Paragraph:
    return Paragraph(_esc(text), STYLES[style])


def _rich(text: str, style: str = "body") -> Paragraph:
    """Paragraph where the caller supplies safe inline markup."""
    return Paragraph(text, STYLES[style])


def _fmt_date(value: Any) -> str:
    if not value:
        return "-"
    return str(value)[:10]


def _fmt_score(value: Any) -> str:
    if value is None or value == "":
        return "-"
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value)
    return f"{number:.1f}%" if number % 1 else f"{number:.0f}%"


def _control_sort_key(control: Mapping[str, Any]) -> tuple:
    parts = str(control.get("control_id", "")).replace("A.", "").split(".")
    try:
        return (int(parts[0]), int(parts[1]))
    except (ValueError, IndexError):
        return (99, 99)


def _sorted_controls(controls: Iterable[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
    return sorted(controls, key=_control_sort_key)


def _header_footer(canvas, doc):
    canvas.saveState()
    width, height = doc.pagesize
    margin = 16 * mm
    canvas.setFillColor(NAVY)
    canvas.setFont("Helvetica-Bold", 7.4)
    canvas.drawString(margin, height - 11 * mm, "RISKOPS  |  Nexora Technologies Pvt. Ltd.")
    canvas.setFillColor(MUTED)
    canvas.setFont("Helvetica", 7.2)
    canvas.drawRightString(width - margin, height - 11 * mm, "Internal - Confidential")
    canvas.setStrokeColor(HexColor("#CBD5E1"))
    canvas.setLineWidth(0.5)
    canvas.line(margin, height - 13 * mm, width - margin, height - 13 * mm)
    canvas.line(margin, 13 * mm, width - margin, 13 * mm)
    canvas.setFont("Helvetica", 6.8)
    canvas.setFillColor(MUTED)
    canvas.drawString(margin, 9.4 * mm, "Illustrative fictional data  |  RISKOPS Enterprise GRC Platform")
    canvas.drawRightString(width - margin, 9.4 * mm, f"Page {doc.page}")
    canvas.restoreState()


def _build_doc(story: list, title: str, subject: str, landscape_mode: bool = False) -> bytes:
    buffer = io.BytesIO()
    pagesize = landscape(A4) if landscape_mode else A4
    doc = SimpleDocTemplate(
        buffer,
        pagesize=pagesize,
        leftMargin=16 * mm,
        rightMargin=16 * mm,
        topMargin=21 * mm,
        bottomMargin=18 * mm,
        title=title,
        author="RISKOPS | Nexora Technologies Pvt. Ltd. (fictional scenario)",
        subject=subject,
        creator="RISKOPS Enterprise GRC Platform",
    )
    doc.build(story, onFirstPage=_header_footer, onLaterPages=_header_footer)
    return buffer.getvalue()


def _content_width_mm(landscape_mode: bool = False) -> float:
    return 265.0 if landscape_mode else 178.0


def _title_block(kicker: str, title: str, subtitle: str, width_mm: float) -> Table:
    inner = [
        _rich(_esc(kicker).upper(), "kicker"),
        _rich(_esc(title), "h1"),
        _rich(_esc(subtitle), "subtitle"),
    ]
    table = Table([[inner]], colWidths=[width_mm * mm])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), NAVY),
        ("LEFTPADDING", (0, 0), (-1, -1), 14),
        ("RIGHTPADDING", (0, 0), (-1, -1), 14),
        ("TOPPADDING", (0, 0), (-1, -1), 13),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 13),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]))
    return table


def _meta_grid(items: list[tuple[str, Any]], width_mm: float) -> Table:
    per_row = 3 if len(items) > 4 else max(1, len(items))
    cells = []
    for label, value in items:
        cells.append(_rich(
            f'<font size="6.2" color="#64748B"><b>{_esc(label).upper()}</b></font><br/>'
            f'<font size="8.2" color="#1E293B">{_esc(value)}</font>',
            "body_small",
        ))
    rows = [cells[i:i + per_row] for i in range(0, len(cells), per_row)]
    if rows and len(rows[-1]) < per_row:
        rows[-1] += [""] * (per_row - len(rows[-1]))
    table = Table(rows, colWidths=[(width_mm / per_row) * mm] * per_row)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), PANEL),
        ("BOX", (0, 0), (-1, -1), 0.5, LINE),
        ("INNERGRID", (0, 0), (-1, -1), 0.5, LINE),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 7),
        ("RIGHTPADDING", (0, 0), (-1, -1), 7),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    return table


def _kpi_row(items: list[tuple[str, Any, str, str]], width_mm: float) -> Table:
    """items: (label, value, sub, color_hex)."""
    cells = []
    for label, value, sub, color in items:
        cells.append(_rich(
            f'<font size="6.2" color="#64748B"><b>{_esc(label).upper()}</b></font><br/>'
            f'<font size="17" color="{color}"><b>{_esc(value)}</b></font><br/>'
            f'<font size="6.2" color="#64748B">{_esc(sub)}</font>',
            "body_small",
        ))
    table = Table([cells], colWidths=[(width_mm / len(cells)) * mm] * len(cells))
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), PANEL),
        ("BOX", (0, 0), (-1, -1), 0.5, LINE),
        ("INNERGRID", (0, 0), (-1, -1), 0.5, LINE),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 7),
        ("RIGHTPADDING", (0, 0), (-1, -1), 7),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
    ]))
    return table


def _h2(text: str) -> list:
    return [
        Paragraph(_esc(text), STYLES["h2"]),
        HRFlowable(width="100%", thickness=0.6, color=LINE, spaceBefore=0, spaceAfter=5),
    ]


def _h3(text: str) -> Paragraph:
    return Paragraph(_esc(text), STYLES["h3"])


def _table(
    headers: list[str],
    rows: list[list[Any]],
    widths_mm: list[float],
    font_size: str = "cell",
    center_cols: set[int] | None = None,
    row_bgs: dict[int, Any] | None = None,
    header_bg: Any = NAVY,
) -> Table:
    center_cols = center_cols or set()
    head_style = "head_center" if font_size in ("cell_small", "cell_small_center") else "head"
    data_style = "cell_small" if font_size in ("cell_small", "cell_small_center") else "cell"
    center_style = "cell_small_center" if data_style == "cell_small" else "cell_center"
    head_cells = [
        Paragraph(_esc(h), STYLES["head_center"] if i in center_cols else STYLES["head"])
        for i, h in enumerate(headers)
    ]
    body_rows = []
    for row in rows:
        body_rows.append([
            Paragraph(_esc(value), STYLES[center_style if i in center_cols else data_style])
            for i, value in enumerate(row)
        ])
    table = Table([head_cells] + body_rows, colWidths=[w * mm for w in widths_mm], repeatRows=1)
    style = [
        ("BACKGROUND", (0, 0), (-1, 0), header_bg),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("GRID", (0, 0), (-1, -1), 0.35, LINE),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 3.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
    ]
    for row_index in range(1, len(body_rows) + 1):
        bg = (row_bgs or {}).get(row_index - 1)
        if bg is not None:
            style.append(("BACKGROUND", (0, row_index), (-1, row_index), bg))
        elif row_index % 2 == 0:
            style.append(("BACKGROUND", (0, row_index), (-1, row_index), PANEL))
    table.setStyle(TableStyle(style))
    return table


def _callout(title: str, body: str, tone: str = "info") -> Table:
    bg, accent = TONE.get(tone, TONE["info"])
    content = [
        Paragraph(_esc(title), STYLES["callout_title"]),
        Paragraph(_esc(body), STYLES["callout_body"]),
    ]
    table = Table([[content]], colWidths=[178 * mm])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), bg),
        ("LINEBEFORE", (0, 0), (0, -1), 3, accent),
        ("LEFTPADDING", (0, 0), (-1, -1), 10),
        ("RIGHTPADDING", (0, 0), (-1, -1), 10),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
    ]))
    return table


def _bullets(items: Iterable[str]) -> ListFlowable:
    return ListFlowable(
        [ListItem(Paragraph(_esc(item), STYLES["bullet"]), leftIndent=11, value="circle") for item in items],
        bulletType="bullet",
        start="circle",
        leftIndent=12,
        bulletFontSize=5,
        spaceBefore=1,
        spaceAfter=4,
    )


def _heatmap(risks: list[Mapping[str, Any]], width_mm: float = 122) -> Table:
    """5x5 residual risk heat map with counts and risk IDs."""
    first_col = 25.0
    cell_w = (width_mm - first_col) / 5
    likelihood_labels = ["1 Rare", "2 Unlikely", "3 Possible", "4 Likely", "5 Almost certain"]
    impact_labels = {5: "5 Severe", 4: "4 Major", 3: "3 Moderate", 2: "2 Minor", 1: "1 Insignificant"}
    header = [Paragraph("Impact / Likelihood", STYLES["heat_axis"])] + [
        Paragraph(label, STYLES["heat_axis"]) for label in likelihood_labels
    ]
    data = [header]
    style = [
        ("BACKGROUND", (0, 0), (-1, 0), HexColor("#E2E8F0")),
        ("GRID", (0, 0), (-1, -1), 0.6, WHITE),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("LEFTPADDING", (0, 0), (-1, -1), 2),
        ("RIGHTPADDING", (0, 0), (-1, -1), 2),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]
    for row_index, impact in enumerate([5, 4, 3, 2, 1], start=1):
        row = [Paragraph(impact_labels[impact], STYLES["heat_axis_left"])]
        for col_index, likelihood in enumerate([1, 2, 3, 4, 5], start=1):
            score = likelihood * impact
            if score <= 4:
                bg = GREEN_BG
            elif score <= 9:
                bg = HexColor("#FEF9C3")
            elif score <= 14:
                bg = ORANGE_BG
            else:
                bg = RED_BG
            style.append(("BACKGROUND", (col_index, row_index), (col_index, row_index), bg))
            ids = [
                r["risk_id"] for r in risks
                if int(r["residual_likelihood"]) == likelihood and int(r["residual_impact"]) == impact
            ]
            cell_content = [
                Paragraph(str(len(ids)), STYLES["heat_count"]),
                Paragraph(", ".join(ids) if ids else " ", STYLES["heat_ids"]),
            ]
            row.append(cell_content)
        data.append(row)
    table = Table(data, colWidths=[first_col * mm] + [cell_w * mm] * 5, rowHeights=[10 * mm] + [15 * mm] * 5)
    table.setStyle(TableStyle(style))
    return table


def _risk_sort_key(risk: Mapping[str, Any]) -> tuple:
    return (-int(risk["residual_score"]), -int(risk["inherent_score"]), risk["risk_id"])


def _status_tone(text: str) -> str:
    lowered = (text or "").lower()
    if any(word in lowered for word in ("critical", "major", "overdue", "rejected", "not implemented")):
        return "bad"
    if any(word in lowered for word in ("high", "partial", "pending", "limited", "draft", "needs improvement", "observation")):
        return "warn"
    if any(word in lowered for word in ("low", "closed", "approved", "completed", "strong", "implemented")):
        return "good"
    return "info"


# ===========================================================================
# 1. RISK ASSESSMENT REPORT
# ===========================================================================
def build_risk_assessment_report() -> bytes:
    m = get_metrics()
    risks = sorted(m["risks"], key=_risk_sort_key)
    w = _content_width_mm()
    story: list = []
    story.append(_title_block(
        "RISKOPS deliverable  |  Risk management",
        "Risk Assessment Report",
        f"Enterprise risk profile, scoring methodology and assessment results as of {m['as_of']}",
        w,
    ))
    story.append(Spacer(1, 7))
    story.append(_meta_grid([
        ("Company", "Nexora Technologies Pvt. Ltd."),
        ("Prepared by", "Aarav Mehta, GRC Analyst"),
        ("Report owner", "Priya Raman, CISO"),
        ("Framework", "ISO/IEC 27001:2022 clause 6.1; Nexora Risk Management Policy"),
        ("Reporting period", f"Quarterly assessment as of {m['as_of']}"),
        ("Classification", "Internal - Confidential"),
    ], w))
    story.append(Spacer(1, 8))

    story += _h2("1. Executive summary")
    top = risks[0] if risks else None
    summary = (
        f"Nexora Technologies maintains an enterprise risk register with {m['total_risks']} open or monitored "
        f"information security and technology risks. {m['inherent_critical_high']} risks are rated Critical or High "
        f"on an inherent basis. After current controls, {m['residual_critical_high']} risks remain Critical or High "
        f"and {m['outside_appetite']} are outside the approved risk appetite because they need an active treatment "
        f"plan or a formal CISO acceptance. {m['risks_in_treatment']} risks are in treatment, {m['risks_accepted']} "
        f"have an approved acceptance and {len(m['pending_risk_acceptance'])} acceptance request is awaiting a CISO decision."
    )
    if top:
        summary += (
            f" The highest residual exposure is {top['risk_id']} - {top['title']} "
            f"(residual score {top['residual_score']}, {top['residual_level']}; owner {top['owner']})."
        )
    story.append(_p(summary))
    story.append(Spacer(1, 3))
    story.append(_kpi_row([
        ("Total risks", m["total_risks"], "In the enterprise register", "#0B1F3A"),
        ("Residual Critical / High", m["residual_critical_high"], f"Inherent: {m['inherent_critical_high']}", "#B91C1C" if m["residual_critical_high"] else "#15803D"),
        ("Outside appetite", m["outside_appetite"], f"Residual score {RISK_APPETITE_THRESHOLD} or higher", "#B45309" if m["outside_appetite"] else "#15803D"),
        ("Pending acceptance", len(m["pending_risk_acceptance"]), "Awaiting CISO decision", "#2563EB"),
    ], w))
    story.append(Spacer(1, 7))
    story.append(_callout(
        "Risk appetite position",
        f"Nexora's risk appetite treats residual Low (1-4) and Medium (5-9) risk as tolerable with monitoring. "
        f"Residual High (10-14) or Critical (15-25) risk is outside appetite and needs a documented treatment plan "
        f"and CISO approval. At the report date, {m['outside_appetite']} risks are outside appetite and are tracked "
        f"through the remediation register.",
        "warn" if m["outside_appetite"] else "good",
    ))

    story += _h2("2. Residual risk heat map")
    story.append(_heatmap(risks, 122))
    story.append(Spacer(1, 3))
    story.append(_p(
        "Cell values show the number of risks and their risk IDs. Colour bands: green = Low (1-4), "
        "yellow = Medium (5-9), orange = High (10-14), red = Critical (15-25). Score = likelihood x impact.",
        "muted",
    ))
    story.append(Spacer(1, 6))

    story += _h2("3. Risk profile by band")
    band_rows = []
    for band in ("Critical", "High", "Medium", "Low"):
        if band == "Critical":
            position = "Outside appetite - immediate treatment or CISO acceptance"
        elif band == "High":
            position = "Outside appetite - treatment plan and CISO oversight"
        elif band == "Medium":
            position = "Tolerable with monitoring and named owner"
        else:
            position = "Acceptable with routine monitoring"
        band_rows.append([band, m["inherent_counts"][band], m["residual_counts"][band], position])
    story.append(_table(
        ["Risk band", "Inherent risks", "Residual risks", "Appetite position"],
        band_rows, [30, 28, 28, 92], center_cols={1, 2},
    ))

    story += _h2("4. Top risks by residual exposure")
    top_rows = [
        [r["risk_id"], r["title"], r["owner"], f"{r['inherent_score']} ({r['inherent_level']})",
         f"{r['residual_score']} ({r['residual_level']})", r["risk_response"], r["status"], _fmt_date(r["review_date"])]
        for r in risks[:8]
    ]
    story.append(_table(
        ["ID", "Risk", "Owner", "Inherent", "Residual", "Response", "Status", "Review"],
        top_rows, [14, 52, 23, 17, 17, 17, 20, 18], center_cols={0, 3, 4},
    ))

    story.append(PageBreak())
    story += _h2("5. Enterprise risk register")
    register_rows = [
        [r["risk_id"], r["title"], r["category"], r["owner"], r["inherent_score"], r["residual_score"],
         r["status"], _fmt_date(r["review_date"])]
        for r in risks
    ]
    story.append(_table(
        ["ID", "Risk", "Category", "Owner", "Inh.", "Res.", "Status", "Next review"],
        register_rows, [14, 50, 25, 23, 12, 12, 20, 22], center_cols={0, 4, 5},
    ))
    story.append(Spacer(1, 4))
    story.append(_p(
        "Inh. = inherent score (likelihood x impact before controls). Res. = residual score after current controls. "
        "Scores use a 1-5 scale for likelihood and impact.",
        "muted",
    ))

    story += _h2("6. Assessment methodology")
    story.append(_p(
        "Risks are identified through threat intelligence, internal audit findings, vendor assessments, incident lessons, "
        "control gap analysis and management input. Each risk is assessed on two dimensions: likelihood (1 = rare, "
        "5 = almost certain) and impact (1 = insignificant, 5 = severe). The inherent score is the product before "
        "considering controls. The residual score is the product after evaluating the design and operation of current controls. "
        "Risk owners confirm the assessment and treatment plan. The GRC function challenges scores, monitors review dates "
        "and reports the profile to the CISO and management."
    ))
    story.append(_bullets([
        "Low (1-4): accept and monitor; review at least annually.",
        "Medium (5-9): treat where cost-effective and monitor; review at least every six months.",
        "High (10-14): outside appetite; documented treatment plan, named owner and CISO oversight.",
        "Critical (15-25): outside appetite; immediate treatment, escalation to the CISO and management reporting.",
        "Residual risk cannot be higher than inherent risk. Residual High or Critical risk requires CISO approval before acceptance.",
    ]))

    story += _h2("7. Key observations and limitations")
    observations = []
    if m["outside_appetite_list"]:
        observations.append(
            "Outside appetite: " + ", ".join(f"{r['risk_id']} ({r['residual_score']} {r['residual_level']})" for r in m["outside_appetite_list"]) + "."
        )
    if m["pending_risk_acceptance"]:
        observations.append(
            "Pending CISO decision: " + ", ".join(f"{r['risk_id']} - {r['title']}" for r in m["pending_risk_acceptance"]) + "."
        )
    due_reviews = m["reviews_due_risks"]
    if due_reviews:
        observations.append(
            "Risk reviews due within 30 days or overdue: " + ", ".join(f"{r['risk_id']} ({_fmt_date(r['review_date'])})" for r in due_reviews) + "."
        )
    observations.append(
        "Treatment progress is tracked in the remediation register. Risk owners must update progress before the next management review."
    )
    story.append(_bullets(observations))
    story.append(Spacer(1, 4))
    story.append(_callout(
        "Limitations",
        "This report is an illustrative management document for a fictional company. Scores reflect the judgement of "
        "the named risk owners and the GRC function at the report date. It is not a certification opinion or legal advice.",
        "neutral",
    ))
    return _build_doc(story, "Risk Assessment Report", "Enterprise risk profile and assessment results")


# ===========================================================================
# 2. RISK TREATMENT PLAN
# ===========================================================================
def build_risk_treatment_plan() -> bytes:
    m = get_metrics()
    risks = sorted(m["risks"], key=_risk_sort_key)
    risk_actions = sorted(
        [a for a in m["actions"] if a["source_type"] == "Risk"],
        key=lambda a: (a["source_ref"], a["action_ref"]),
    )
    open_risk_actions = [a for a in risk_actions if a["status"] not in ("Done", "Closed", "Cancelled")]
    overdue = [a for a in open_risk_actions if action_overdue_days(a) > 0]
    w = _content_width_mm()
    story: list = []
    story.append(_title_block(
        "RISKOPS deliverable  |  Risk management",
        "Risk Treatment Plan",
        f"Treatment strategies, owners, actions and due dates linked to the enterprise risk register as of {m['as_of']}",
        w,
    ))
    story.append(Spacer(1, 7))
    story.append(_meta_grid([
        ("Company", "Nexora Technologies Pvt. Ltd."),
        ("Prepared by", "Aarav Mehta, GRC Analyst"),
        ("Plan owner", "Priya Raman, CISO"),
        ("Scope", "All risks in the enterprise risk register"),
        ("Status date", m["as_of"]),
        ("Classification", "Internal - Confidential"),
    ], w))
    story.append(Spacer(1, 8))

    story += _h2("1. Purpose and executive summary")
    story.append(_p(
        f"This plan sets out how Nexora will treat the {m['total_risks']} risks in the enterprise risk register. "
        f"Each risk has a named owner, a treatment strategy, a target completion date and one or more tracked actions. "
        f"The register currently links {len(risk_actions)} remediation actions to risks. {len(open_risk_actions)} of these "
        f"actions are open or in progress, {len(overdue)} are overdue, and {len(risk_actions) - len(open_risk_actions)} are complete. "
        f"{m['outside_appetite']} risks remain outside appetite and need continued CISO oversight."
    ))
    story.append(Spacer(1, 3))
    story.append(_kpi_row([
        ("Risk-linked actions", len(risk_actions), "Tracked in the remediation register", "#0B1F3A"),
        ("Open or in progress", len(open_risk_actions), f"Average progress {round(sum(a['progress'] for a in open_risk_actions) / len(open_risk_actions), 1) if open_risk_actions else 0}%", "#2563EB"),
        ("Overdue", len(overdue), "Past due date and not complete", "#B91C1C" if overdue else "#15803D"),
        ("Risks outside appetite", m["outside_appetite"], "Residual High or Critical", "#B45309" if m["outside_appetite"] else "#15803D"),
    ], w))
    story.append(Spacer(1, 7))
    if overdue:
        story.append(_callout(
            "Overdue treatment actions need escalation",
            "; ".join(f"{a['action_ref']} ({a['source_ref']}, owner {a['owner']}, {action_overdue_days(a)} days overdue)" for a in overdue) + ".",
            "bad",
        ))
        story.append(Spacer(1, 6))

    story += _h2("2. Treatment plan by risk")
    treatment_rows = [
        [r["risk_id"], r["title"], r["risk_response"], f"{r['residual_score']} {r['residual_level']}",
         _fmt_date(r["target_date"]), r["treatment_summary"] or "-"]
        for r in risks
    ]
    story.append(_table(
        ["ID", "Risk", "Response", "Residual", "Target date", "Treatment summary"],
        treatment_rows, [14, 38, 17, 17, 18, 74], center_cols={0, 2, 3, 4}, font_size="cell_small",
    ))

    story.append(PageBreak())
    story += _h2("3. Linked treatment actions")
    action_rows = [
        [a["action_ref"], a["source_ref"], a["title"], a["owner"], a["priority"], _fmt_date(a["due_date"]),
         a["status"], f"{a['progress']}%"]
        for a in risk_actions
    ]
    story.append(_table(
        ["Action", "Risk", "Action title", "Owner", "Priority", "Due", "Status", "Progress"],
        action_rows, [14, 13, 58, 23, 16, 17, 19, 18], center_cols={0, 1, 4, 5, 7}, font_size="cell_small",
    ))

    story += _h2("4. Risk acceptance decisions")
    acceptance_rows = []
    for r in risks:
        if r["acceptance_status"] != "Not Requested" or r["status"] == "Accepted":
            acceptance_rows.append([
                r["risk_id"], r["title"], f"{r['residual_score']} {r['residual_level']}", r["status"],
                r["acceptance_status"], r["approved_by"] or "-", _fmt_date(r["approved_at"]),
            ])
    if acceptance_rows:
        story.append(_table(
            ["ID", "Risk", "Residual", "Risk status", "Acceptance", "Approved by", "Approved at"],
            acceptance_rows, [14, 52, 18, 22, 22, 28, 22], center_cols={0, 2, 4, 6},
        ))
    else:
        story.append(_p("No risk acceptance decisions are recorded."))
    story.append(Spacer(1, 4))
    story.append(_p(
        "A risk acceptance request is raised by the risk owner or GRC and decided by the CISO. Approval changes the risk "
        "status to Accepted. Reopening an accepted risk for further treatment clears the previous approval and requires a new decision.",
        "muted",
    ))

    story += _h2("5. Governance, monitoring and escalation")
    story.append(_bullets([
        "Risk owners update action progress at least monthly and confirm the residual score when treatment is complete.",
        "The GRC function reviews the register monthly, checks overdue actions and reports the profile to the CISO.",
        "Actions that pass their due date are escalated to the CISO and the relevant department head. Repeated delays need a revised plan and a new due date approved by the CISO.",
        "Residual High or Critical risk is reported to management each quarter and remains outside appetite until it is treated or formally accepted.",
        "Treatment completion does not close a risk automatically. The risk owner must reassess the residual score and record the decision.",
    ]))
    return _build_doc(story, "Risk Treatment Plan", "Treatment strategies, actions and due dates")


# ===========================================================================
# 3. ISO 27001 CONTROL ASSESSMENT
# ===========================================================================
def build_iso_control_assessment() -> bytes:
    m = get_metrics()
    controls = _sorted_controls(m["controls"])
    themes = coverage_by_theme(controls)
    nist = coverage_by_nist_function(controls)
    w = _content_width_mm()
    story: list = []
    story.append(_title_block(
        "RISKOPS deliverable  |  Compliance",
        "ISO/IEC 27001:2022 Control Assessment",
        f"Annex A implementation status, gap analysis and NIST CSF 2.0 alignment as of {m['as_of']}",
        w,
    ))
    story.append(Spacer(1, 7))
    story.append(_meta_grid([
        ("Company", "Nexora Technologies Pvt. Ltd."),
        ("Prepared by", "Aarav Mehta, GRC Analyst"),
        ("Control owner", "Priya Raman, CISO"),
        ("Framework", "ISO/IEC 27001:2022 Annex A (93 controls)"),
        ("NIST mapping", "NIST Cybersecurity Framework 2.0 (primary category)"),
        ("Classification", "Internal - Confidential"),
    ], w))
    story.append(Spacer(1, 8))

    story += _h2("1. Executive summary")
    story.append(_p(
        f"The assessment covers all {m['total_controls']} controls in ISO/IEC 27001:2022 Annex A. "
        f"{m['applicable_controls']} controls are applicable to the Nexora ISMS scope and {m['not_applicable']} are excluded "
        f"with a documented justification in the Statement of Applicability. Of the applicable controls, {m['implemented']} "
        f"are implemented, {m['partial']} are partially implemented and {m['not_implemented']} are not implemented. "
        f"Implemented coverage is {m['compliance_coverage']}% of applicable controls. Evidence is registered for "
        f"{m['implemented_with_evidence']} of {m['implemented']} implemented controls ({m['evidence_coverage']}% evidence coverage). "
        f"The open gap register contains {len(m['control_gap_list'])} control gaps and {len(m['evidence_gap_list'])} evidence gaps."
    ))
    story.append(Spacer(1, 3))
    story.append(_kpi_row([
        ("Applicable", m["applicable_controls"], f"{m['not_applicable']} excluded", "#0B1F3A"),
        ("Implemented", m["implemented"], "Control design and operation in place", "#15803D"),
        ("Partial", m["partial"], "Needs completion", "#B45309"),
        ("Not implemented", m["not_implemented"], "No control in place", "#B91C1C"),
        ("Coverage", f"{m['compliance_coverage']}%", "Implemented / applicable", "#2563EB"),
        ("Evidence", f"{m['evidence_coverage']}%", "Implemented with evidence", "#0F766E"),
    ], w))
    story.append(Spacer(1, 7))
    story.append(_callout(
        "Assessment conclusion",
        f"The ISMS has a substantial control baseline, but it is not yet ready for a Stage 1 certification audit without "
        f"closing the {m['major_open_findings']} open major nonconformity findings and the overdue remediation actions. "
        f"Priority gaps are privileged access reviews, backup restoration testing, security monitoring, data loss prevention "
        f"and evidence for implemented controls.",
        "warn" if m["compliance_coverage"] < 85 else "good",
    ))

    story += _h2("2. Coverage by ISO/IEC 27001:2022 theme")
    theme_rows = [
        [t["theme"], t["applicable"], t["implemented"], t["partial"], t["not_implemented"], f"{t['coverage']}%"]
        for t in themes
    ]
    story.append(_table(
        ["Theme", "Applicable", "Implemented", "Partial", "Not implemented", "Coverage"],
        theme_rows, [45, 25, 27, 25, 30, 26], center_cols={1, 2, 3, 4, 5},
    ))

    story += _h2("3. Alignment with NIST Cybersecurity Framework 2.0")
    nist_rows = [
        [f"{n['name']} ({n['code']})", n["applicable"], n["implemented"], f"{n['coverage']}%"]
        for n in nist
    ]
    story.append(_table(
        ["NIST CSF 2.0 function", "Applicable controls", "Implemented", "Coverage"],
        nist_rows, [64, 38, 38, 38], center_cols={1, 2, 3},
    ))
    story.append(Spacer(1, 3))
    story.append(_p(
        "Each Annex A control is mapped to one primary NIST CSF 2.0 function and category. The mapping is indicative and "
        "supports executive reporting across Govern, Identify, Protect, Detect, Respond and Recover.",
        "muted",
    ))

    story.append(PageBreak())
    story += _h2("4. Compliance gap register")
    gap_rows = [
        [c["control_id"], c["title"], c["status"], c["owner"], c["gap_notes"] or "-"]
        for c in _sorted_controls(m["control_gap_list"])
    ]
    story.append(_table(
        ["Control", "Control title", "Status", "Owner", "Gap description"],
        gap_rows, [16, 46, 24, 24, 68], center_cols={0}, font_size="cell_small",
    ))

    story += _h2("5. Evidence gaps for implemented controls")
    ev_rows = [
        [c["control_id"], c["title"], c["owner"], c["status"], c["gap_notes"] or "Evidence not registered."]
        for c in _sorted_controls(m["evidence_gap_list"])
    ]
    if ev_rows:
        story.append(_table(
            ["Control", "Control title", "Owner", "Status", "Action needed"],
            ev_rows, [16, 54, 28, 26, 54], center_cols={0}, font_size="cell_small",
        ))
    else:
        story.append(_p("Every implemented control has at least one evidence reference."))

    story += _h2("6. Recommended next steps")
    story.append(_bullets([
        "Close overdue remediation actions first: A-013 (privileged access review), A-022 (vendor MFA evidence), A-031 (Vendor Security Policy approval), A-004 (backup restoration test), A-017 (CloudTrail regional coverage) and A-028 (threat intelligence process).",
        "Complete the four not-implemented controls: data masking (A.8.11), data leakage prevention (A.8.12), monitoring activities (A.8.16) and web filtering (A.8.23).",
        "Register evidence for the eight implemented controls that have no evidence reference, starting with management responsibilities (A.5.4) and information transfer (A.5.14).",
        "Approve the Vendor Security Policy (P-008) and the Data Classification and Handling Policy (P-006) before the next internal audit cycle.",
        "Re-perform the control self-assessment after remediation and update the Statement of Applicability for management review.",
    ]))
    return _build_doc(story, "ISO/IEC 27001:2022 Control Assessment", "Control implementation status and gap analysis")


# ===========================================================================
# 4. VENDOR SECURITY ASSESSMENT
# ===========================================================================
def build_vendor_security_assessment(vendor_ref: str | None = None) -> bytes:
    m = get_metrics()
    vendors = sorted(m["vendors"], key=lambda v: v["vendor_id"])
    findings = sorted(m["vendor_finding_list"], key=lambda f: f["finding_id"])
    if vendor_ref:
        vendors = [v for v in vendors if v["vendor_id"] == vendor_ref]
        if not vendors:
            raise ValueError(f"Vendor {vendor_ref} was not found.")
        findings = [f for f in findings if f["vendor_ref"] == vendor_ref]
        title_suffix = f"{vendors[0]['name']} ({vendor_ref})"
    else:
        title_suffix = "All vendors in the third-party register"
    active = [v for v in vendors if v["onboarding_status"] != "Offboarded"]
    high_risk = [v for v in active if v["onboarding_status"] not in ("Prospect", "Rejected") and v["risk_rating"] in ("High", "Critical")]
    pending = [v for v in vendors if v["acceptance_status"] == "Pending"]
    open_findings = [f for f in findings if f["status"] != "Closed"]
    w = _content_width_mm()
    story: list = []
    story.append(_title_block(
        "RISKOPS deliverable  |  Third-party risk",
        "Vendor Security Assessment",
        f"{title_suffix}  |  Assessment results and findings as of {m['as_of']}",
        w,
    ))
    story.append(Spacer(1, 7))
    story.append(_meta_grid([
        ("Company", "Nexora Technologies Pvt. Ltd."),
        ("Prepared by", "Aarav Mehta, GRC Analyst"),
        ("Policy owner", "Zoya Khan, Head of Procurement"),
        ("Approval authority", "Priya Raman, CISO (High/Critical residual risk)"),
        ("Scope", title_suffix),
        ("Classification", "Internal - Confidential"),
    ], w))
    story.append(Spacer(1, 8))

    story += _h2("1. Executive summary")
    story.append(_p(
        f"The vendor register contains {len(vendors)} vendor(s), of which {len(active)} are active and "
        f"{len([v for v in vendors if v['onboarding_status'] == 'Offboarded'])} are offboarded. "
        f"{len(high_risk)} active vendor(s) carry High or Critical residual risk after the security questionnaire. "
        f"{len(pending)} vendor(s) have a risk acceptance request awaiting a CISO decision. "
        f"{len(open_findings)} vendor finding(s) are open and {len(findings) - len(open_findings)} are closed. "
        f"Vendors with High or Critical residual risk cannot be approved without documented CISO risk acceptance."
    ))
    story.append(Spacer(1, 3))
    story.append(_kpi_row([
        ("Active vendors", len(active), f"{len(vendors)} in register", "#0B1F3A"),
        ("High / Critical residual", len(high_risk), "Active, assessed vendors", "#B91C1C" if high_risk else "#15803D"),
        ("Pending acceptance", len(pending), "Awaiting CISO decision", "#B45309" if pending else "#15803D"),
        ("Open findings", len(open_findings), f"{len(findings)} total findings", "#2563EB"),
    ], w))
    story.append(Spacer(1, 7))

    story += _h2("2. Assessment methodology and rating scale")
    story.append(_p(
        "Each vendor is tiered by business criticality and data access sensitivity. Inherent risk is derived from a "
        "criticality x data-access matrix. The security questionnaire contains 16 weighted questions across access control, "
        "data protection, security governance, vulnerability management, incident response, business continuity, supply chain, "
        "secure development and privacy. Answers score Yes = 100%, Partial = 50% and No = 0%; N/A answers are excluded from "
        "the denominator. The security score is the weighted result (higher is better). The risk score is 100 minus the "
        "security score (higher is worse)."
    ))
    scale_rows = [
        ["Low", "0.0 - 24.9", "75.1 - 100.0", "Approve after standard due diligence. Reassess annually."],
        ["Medium", "25.0 - 44.9", "55.1 - 75.0", "Approve with standard contract clauses. Reassess annually."],
        ["High", "45.0 - 64.9", "35.1 - 55.0", "CISO risk acceptance required before use. Reassess every six months."],
        ["Critical", "65.0 - 100.0", "0.0 - 35.0", "Do not onboard unless the CISO accepts the risk with strong compensating controls."],
    ]
    story.append(_table(
        ["Rating", "Risk score", "Security score", "Required action"],
        scale_rows, [24, 28, 30, 96], center_cols={0, 1, 2},
    ))

    story += _h2("3. Vendor register and assessment results")
    vendor_rows = [
        [v["vendor_id"], v["name"], v["category"], v["data_access"], v["inherent_risk"],
         _fmt_score(v["security_score"]), _fmt_score(v["risk_score"]), v["risk_rating"] or "Not assessed",
         v["onboarding_status"]]
        for v in vendors
    ]
    story.append(_table(
        ["ID", "Vendor", "Category", "Data access", "Inherent", "Security", "Risk", "Rating", "Status"],
        vendor_rows, [12, 34, 24, 24, 16, 15, 15, 14, 24], center_cols={0, 4, 5, 6, 7}, font_size="cell_small",
    ))
    story.append(Spacer(1, 3))
    story.append(_p(
        "Security and risk scores are percentages. 'Not assessed' means the vendor is still a prospect and no questionnaire has been scored.",
        "muted",
    ))

    if high_risk:
        story += _h2("4. High and critical residual risk vendors")
        for v in high_risk:
            vendor_findings = [f for f in findings if f["vendor_ref"] == v["vendor_id"]]
            story.append(_h3(f"{v['vendor_id']} - {v['name']} ({v['risk_rating']} residual risk)"))
            story.append(_p(
                f"{v['service_description'] or ''} Inherent risk: {v['inherent_risk']}. Security score: {_fmt_score(v['security_score'])}. "
                f"Risk score: {_fmt_score(v['risk_score'])}. Status: {v['onboarding_status']}. Acceptance: {v['acceptance_status']}. "
                f"Last assessed: {_fmt_date(v['assessment_date'])}. Next reassessment: {_fmt_date(v['reassessment_date'])}.",
                "body_small",
            ))
            if v.get("acceptance_justification"):
                story.append(_callout(
                    f"Risk acceptance justification ({v['acceptance_status']})",
                    v["acceptance_justification"],
                    "warn" if v["acceptance_status"] == "Pending" else ("good" if v["acceptance_status"] == "Approved" else "bad"),
                ))
                story.append(Spacer(1, 4))
            if vendor_findings:
                f_rows = [
                    [f["finding_id"], f["title"], f["severity"], f["status"], f["owner"], _fmt_date(f["due_date"])]
                    for f in vendor_findings
                ]
                story.append(_table(
                    ["Finding", "Title", "Severity", "Status", "Owner", "Due"],
                    f_rows, [16, 72, 18, 26, 26, 20], center_cols={0, 2, 5}, font_size="cell_small",
                ))
                story.append(Spacer(1, 5))

    if pending:
        story += _h2("5. Pending risk acceptance decisions")
        pending_rows = [
            [v["vendor_id"], v["name"], f"{v['risk_score']:.1f}% ({v['risk_rating']})", v["acceptance_status"],
             v["acceptance_justification"] or "-"]
            for v in pending
        ]
        story.append(_table(
            ["ID", "Vendor", "Residual risk", "Acceptance", "Business justification and compensating controls"],
            pending_rows, [14, 38, 24, 22, 80], center_cols={0, 2, 3}, font_size="cell_small",
        ))
        story.append(Spacer(1, 3))
        story.append(_p(
            "Decision required from the CISO: approve the risk and set the vendor to Conditional, or reject the request and keep the vendor out of use.",
            "muted",
        ))

    story += _h2("6. Vendor findings register")
    if findings:
        finding_rows = [
            [f["finding_id"], f["vendor_ref"], f["title"], f["severity"], f["status"], f["owner"],
             _fmt_date(f["due_date"]), _fmt_date(f["closed_date"])]
            for f in findings
        ]
        story.append(_table(
            ["Finding", "Vendor", "Finding title", "Severity", "Status", "Owner", "Due", "Closed"],
            finding_rows, [15, 15, 55, 16, 25, 22, 15, 15], center_cols={0, 1, 3, 6, 7}, font_size="cell_small",
        ))
    else:
        story.append(_p("No vendor findings are recorded for this scope."))

    story += _h2("7. Reassessment calendar")
    calendar_rows = []
    for v in vendors:
        if v["onboarding_status"] in ("Prospect", "Rejected", "Offboarded") or not v.get("reassessment_date"):
            continue
        remaining = days_until(v["reassessment_date"])
        calendar_rows.append([
            v["vendor_id"], v["name"], v["risk_rating"] or "-", _fmt_date(v["assessment_date"]),
            _fmt_date(v["reassessment_date"]), f"{remaining} days" if remaining is not None and remaining >= 0 else f"{abs(remaining or 0)} days overdue",
            v["onboarding_status"],
        ])
    if calendar_rows:
        story.append(_table(
            ["ID", "Vendor", "Residual rating", "Last assessed", "Next reassessment", "Timing", "Status"],
            calendar_rows, [14, 42, 22, 24, 28, 24, 24], center_cols={0, 2, 3, 4, 5}, font_size="cell_small",
        ))
    else:
        story.append(_p("No reassessment dates are scheduled for the selected vendors."))

    story += _h2("8. Conclusion and required decisions")
    decisions = []
    for v in pending:
        decisions.append(f"Decide the pending risk acceptance for {v['vendor_id']} {v['name']} ({v['risk_rating']} residual risk).")
    for v in high_risk:
        if v["acceptance_status"] != "Pending":
            decisions.append(f"Confirm the risk treatment and acceptance position for {v['vendor_id']} {v['name']}.")
    if open_findings:
        decisions.append("Track open vendor findings to closure and obtain evidence before the next reassessment.")
    if not decisions:
        decisions.append("No CISO decision is pending. Continue annual and six-monthly reassessments as scheduled.")
    story.append(_bullets(decisions))
    return _build_doc(story, "Vendor Security Assessment", "Third-party risk assessment results and findings")


# ===========================================================================
# 5. INTERNAL AUDIT REPORT
# ===========================================================================
def build_internal_audit_report(audit_ref: str | None = None) -> bytes:
    audits = db.query("SELECT * FROM audits ORDER BY audit_ref")
    if not audits:
        raise ValueError("No audits exist. Seed the database first.")
    if audit_ref is None:
        audit_ref = "AUD-001" if any(a["audit_ref"] == "AUD-001" for a in audits) else audits[0]["audit_ref"]
    audit = next((a for a in audits if a["audit_ref"] == audit_ref), None)
    if audit is None:
        raise ValueError(f"Audit {audit_ref} was not found.")
    findings = db.query("SELECT * FROM audit_findings WHERE audit_ref = ? ORDER BY finding_ref", (audit_ref,))
    actions = db.query("SELECT * FROM remediation_actions WHERE source_type='Audit' ORDER BY action_ref")
    today = date.today()
    open_findings = [f for f in findings if f["status"] != "Closed"]
    overdue_findings = [f for f in open_findings if f["due_date"] and (days_until(f["due_date"], today) or 0) < 0]
    by_class = {cls: len([f for f in findings if f["classification"] == cls]) for cls in ("Major NC", "Minor NC", "Observation", "OFI")}
    w = _content_width_mm()
    story: list = []
    story.append(_title_block(
        "RISKOPS deliverable  |  Internal audit",
        "Internal Audit Report",
        f"{audit['audit_ref']}  |  {audit['title']}  |  Status: {audit['status']} as of {today_iso()}",
        w,
    ))
    story.append(Spacer(1, 7))
    story.append(_meta_grid([
        ("Audit reference", audit["audit_ref"]),
        ("Lead auditor", audit["lead_auditor"]),
        ("Auditee", audit["auditee"] or "-"),
        ("Audit status", audit["status"]),
        ("Planned dates", f"{_fmt_date(audit['planned_start'])} to {_fmt_date(audit['planned_end'])}"),
        ("Actual end", _fmt_date(audit["actual_end"])),
        ("Criteria", audit["criteria"]),
        ("Report date", today_iso()),
        ("Classification", "Internal - Confidential"),
    ], w))
    story.append(Spacer(1, 8))

    story += _h2("1. Audit conclusion")
    if audit.get("conclusion"):
        tone = _status_tone(audit["conclusion"])
        story.append(_callout(
            f"Overall conclusion ({audit['status']})",
            audit["conclusion"],
            tone,
        ))
    else:
        story.append(_callout(
            f"Audit in progress ({audit['status']})",
            "This audit has not reached a conclusion. The report shows the current scope, planned dates and any findings raised so far. "
            "A conclusion will be issued when fieldwork and reporting are complete.",
            "info",
        ))
    story.append(Spacer(1, 7))
    story.append(_kpi_row([
        ("Findings", len(findings), "Raised in this audit", "#0B1F3A"),
        ("Major NC", by_class["Major NC"], "Critical severity", "#B91C1C" if by_class["Major NC"] else "#15803D"),
        ("Minor NC", by_class["Minor NC"], "High severity", "#B45309" if by_class["Minor NC"] else "#15803D"),
        ("Open findings", len(open_findings), f"{len(overdue_findings)} overdue", "#2563EB"),
    ], w))
    story.append(Spacer(1, 7))

    story += _h2("2. Scope, objective, criteria and methodology")
    story.append(_h3("Scope"))
    story.append(_p(audit["scope"] or "-"))
    story.append(_h3("Objective"))
    story.append(_p(audit["objective"] or "-"))
    story.append(_h3("Criteria"))
    story.append(_p(audit["criteria"] or "-"))
    story.append(_h3("Methodology"))
    story.append(_p(audit["methodology"] or "-"))

    story += _h2("3. Findings register")
    if findings:
        finding_rows = [
            [f["finding_ref"], f["title"], f["classification"], f["criterion_ref"] or "-", f["owner"],
             _fmt_date(f["due_date"]), f["status"]]
            for f in findings
        ]
        story.append(_table(
            ["Ref", "Finding", "Classification", "Criterion", "Owner", "Due", "Status"],
            finding_rows, [14, 58, 24, 20, 22, 16, 24], center_cols={0, 2, 3, 5}, font_size="cell_small",
        ))
    else:
        story.append(_p("No findings have been raised in this audit."))
    story.append(Spacer(1, 4))
    story.append(_p(
        "Classification: Major NC = major nonconformity (Critical severity); Minor NC = minor nonconformity (High); "
        "Observation = improvement opportunity with medium severity; OFI = opportunity for improvement (Low). "
        "Findings are closed only after the Internal Auditor verifies the corrective action evidence.",
        "muted",
    ))

    story.append(PageBreak())
    story += _h2("4. Detailed findings and corrective actions")
    if not findings:
        story.append(_p("No detailed findings to report."))
    for f in findings:
        linked = [a for a in actions if a["source_ref"] == f["finding_ref"]]
        story.append(_h3(f"{f['finding_ref']} - {f['title']} ({f['classification']}, {f['severity']})"))
        story.append(_p(
            f"Owner: {f['owner']}  |  Criterion: {f['criterion_ref'] or '-'}  |  Due: {_fmt_date(f['due_date'])}  |  "
            f"Status: {f['status']}" + (f"  |  Closed: {_fmt_date(f['closed_date'])}" if f.get("closed_date") else ""),
            "muted",
        ))
        story.append(_p(f"Finding: {f['description'] or '-'}", "body_small"))
        story.append(_p(f"Root cause: {f['root_cause'] or '-'}", "body_small"))
        story.append(_p(f"Evidence reviewed: {f['evidence_ref'] or '-'}", "body_small"))
        if linked:
            action_rows = [
                [a["action_ref"], a["title"], a["owner"], _fmt_date(a["due_date"]), a["status"], f"{a['progress']}%"]
                for a in linked
            ]
            story.append(_table(
                ["Action", "Corrective action", "Owner", "Due", "Status", "Progress"],
                action_rows, [14, 78, 26, 18, 24, 18], center_cols={0, 3, 5}, font_size="cell_small",
            ))
        else:
            story.append(_p("No corrective action has been recorded for this finding. A corrective action is required before closure.", "body_small"))
        if f.get("closure_note"):
            story.append(Spacer(1, 3))
            story.append(_callout("Verification and closure", f["closure_note"], "good"))
        story.append(Spacer(1, 6))

    story += _h2("5. Audit programme context")
    other_rows = [
        [a["audit_ref"], a["title"], a["status"], _fmt_date(a["planned_start"]), _fmt_date(a["planned_end"]),
         _fmt_date(a["actual_end"])]
        for a in audits
    ]
    story.append(_table(
        ["Ref", "Audit", "Status", "Planned start", "Planned end", "Actual end"],
        other_rows, [16, 66, 24, 24, 24, 24], center_cols={0, 2, 3, 4, 5}, font_size="cell_small",
    ))

    story += _h2("6. Sign-off and distribution")
    story.append(_meta_grid([
        ("Prepared by", f"{audit['lead_auditor']}, Internal Audit"),
        ("Reviewed by", "Priya Raman, CISO"),
        ("Distribution", "Audit Committee; auditee; process owners"),
        ("Classification", "Internal - Confidential"),
    ], w))
    story.append(Spacer(1, 5))
    story.append(_callout(
        "Limitations",
        "This internal audit report is an illustrative deliverable for a fictional company. It reflects sample testing at the "
        "report date and does not replace an independent certification audit. Findings are based on the evidence available "
        "during fieldwork.",
        "neutral",
    ))
    return _build_doc(story, "Internal Audit Report", f"{audit['audit_ref']} - {audit['title']}")


# ===========================================================================
# 6. STATEMENT OF APPLICABILITY
# ===========================================================================
def build_soa_report() -> bytes:
    m = get_metrics()
    controls = _sorted_controls(m["controls"])
    themes = coverage_by_theme(controls)
    excluded = [c for c in controls if c["applicable"] == 0]
    w = _content_width_mm(landscape_mode=True)
    story: list = []
    story.append(_title_block(
        "RISKOPS deliverable  |  ISO/IEC 27001:2022",
        "Statement of Applicability",
        f"Control applicability, justification, implementation status and evidence references as of {m['as_of']}",
        w,
    ))
    story.append(Spacer(1, 7))
    story.append(_meta_grid([
        ("Company", "Nexora Technologies Pvt. Ltd."),
        ("Document owner", "Priya Raman, CISO"),
        ("Prepared by", "Aarav Mehta, GRC Analyst"),
        ("ISMS scope", "Cloud-hosted customer platform, corporate IT and Bengaluru office"),
        ("Version / status", "1.0 - Draft for Stage 1 readiness review"),
        ("Classification", "Internal - Confidential"),
    ], w))
    story.append(Spacer(1, 8))

    story += _h2("1. Purpose and summary")
    story.append(_p(
        f"This Statement of Applicability (SoA) records all {m['total_controls']} controls in ISO/IEC 27001:2022 Annex A, "
        f"whether each control is applicable to the Nexora ISMS, the justification for inclusion or exclusion, the current "
        f"implementation status, the control owner and the evidence reference. {m['applicable_controls']} controls are applicable "
        f"and {m['not_applicable']} are excluded. Of the applicable controls, {m['implemented']} are implemented, {m['partial']} "
        f"are partially implemented and {m['not_implemented']} are not implemented. Implemented coverage is {m['compliance_coverage']}%."
    ))
    story.append(Spacer(1, 3))
    story.append(_kpi_row([
        ("Annex A controls", m["total_controls"], "ISO/IEC 27001:2022", "#0B1F3A"),
        ("Applicable", m["applicable_controls"], "Included in the ISMS", "#2563EB"),
        ("Excluded", m["not_applicable"], "Justification recorded", "#64748B"),
        ("Implemented", m["implemented"], "Control in operation", "#15803D"),
        ("Partial / not implemented", m["partial"] + m["not_implemented"], "Open gaps", "#B45309"),
        ("Coverage", f"{m['compliance_coverage']}%", "Implemented / applicable", "#0F766E"),
    ], w))
    story.append(Spacer(1, 7))

    story += _h2("2. Exclusions from the ISMS scope")
    exclusion_rows = [
        [c["control_id"], c["title"], c["soa_justification"] or "-"] for c in excluded
    ]
    story.append(_table(
        ["Control", "Control title", "Justification for exclusion"],
        exclusion_rows, [22, 78, 165], center_cols={0}, font_size="cell_small",
    ))

    story += _h2("3. Coverage by theme")
    theme_rows = [
        [t["theme"], t["applicable"], t["implemented"], t["partial"], t["not_implemented"], f"{t['coverage']}%"]
        for t in themes
    ]
    story.append(_table(
        ["Theme", "Applicable", "Implemented", "Partial", "Not implemented", "Coverage"],
        theme_rows, [70, 38, 38, 38, 42, 39], center_cols={1, 2, 3, 4, 5},
    ))

    story.append(PageBreak())
    story += _h2("4. Statement of Applicability - full control record")
    soa_rows = []
    for c in controls:
        soa_rows.append([
            c["control_id"], c["title"], c["nist_category"], "Yes" if c["applicable"] else "No",
            c["status"], c["owner"] or "-", c.get("evidence_ref") or "-", c["soa_justification"] or "-",
        ])
    story.append(_table(
        ["Control", "Control title", "NIST CSF", "Applicable", "Implementation status", "Owner", "Evidence", "Justification"],
        soa_rows, [17, 55, 19, 19, 32, 32, 18, 73], center_cols={0, 2, 3, 6}, font_size="cell_small",
    ))
    story.append(Spacer(1, 4))
    story.append(_p(
        "Status values: Implemented, Partially Implemented, Not Implemented, Not Applicable. Evidence references link to the "
        "ISMS evidence register. Controls marked Not Applicable are excluded from the coverage calculation.",
        "muted",
    ))

    story += _h2("5. Approval and maintenance")
    story.append(_p(
        "The SoA is maintained by the GRC function and reviewed whenever a significant change occurs to the ISMS scope, "
        "the risk assessment or the control environment. It is approved by the CISO and reviewed at least annually as part "
        "of management review. This version is a draft prepared for the Stage 1 certification readiness review.",
        "body_small",
    ))
    signoff = [
        ["Role", "Name", "Signature", "Date"],
        ["CISO (approver)", "Priya Raman", "", ""],
        ["GRC Analyst (preparer)", "Aarav Mehta", "", ""],
        ["Internal Audit (reviewer)", "Rohan Iyer", "", ""],
    ]
    story.append(_table(
        ["Role", "Name", "Signature", "Date"],
        signoff[1:], [70, 65, 80, 50], center_cols={3},
    ))
    return _build_doc(story, "Statement of Applicability", "ISO/IEC 27001:2022 Annex A applicability and implementation", landscape_mode=True)


# ===========================================================================
# 7. MANAGEMENT SUMMARY REPORT
# ===========================================================================
def build_management_summary() -> bytes:
    m = get_metrics()
    posture = m["posture"]
    risks = sorted(m["risks"], key=_risk_sort_key)
    themes = coverage_by_theme(m["controls"])
    w = _content_width_mm()
    story: list = []
    story.append(_title_block(
        "RISKOPS deliverable  |  Executive reporting",
        "Management Summary Report",
        f"GRC posture, key risks, compliance position and decisions requested as of {m['as_of']}",
        w,
    ))
    story.append(Spacer(1, 7))
    story.append(_meta_grid([
        ("Prepared for", "Executive Leadership Team and Audit Committee"),
        ("Prepared by", "Aarav Mehta, GRC Analyst"),
        ("Report owner", "Priya Raman, CISO"),
        ("Company", "Nexora Technologies Pvt. Ltd. (250 employees)"),
        ("As of", m["as_of"]),
        ("Classification", "Internal - Confidential"),
    ], w))
    story.append(Spacer(1, 8))

    story += _h2("1. Overall GRC posture")
    tone = posture["tone"]
    story.append(_callout(
        f"Overall posture: {posture['label']} (score {posture['score']} / 100)",
        f"The posture indicator reflects {m['residual_critical_high']} residual High or Critical risks, "
        f"{m['compliance_coverage']}% implemented control coverage, {m['open_findings']} open audit findings "
        f"({m['major_open_findings']} major) and {m['overdue_actions']} overdue remediation actions. "
        f"The score is a transparent communication aid built from the deductions below; it is not a certification result.",
        tone,
    ))
    story.append(Spacer(1, 6))
    deduction_rows = [
        [driver, f"-{value:g}", basis]
        for driver, value, basis in [
            ("Residual High/Critical risks", posture["deductions"]["Residual High/Critical risks"], f"{m['residual_critical_high']} risks x 2 points, capped at 24"),
            ("Compliance coverage gap", posture["deductions"]["Compliance coverage gap"], f"({100 - m['compliance_coverage']:.1f}% gap) x 0.35, capped at 18"),
            ("Overdue remediation actions", posture["deductions"]["Overdue remediation actions"], f"{m['overdue_actions']} actions x 1.5 points, capped at 15"),
            ("Open major audit findings", posture["deductions"]["Open major audit findings"], f"{m['major_open_findings']} findings x 3 points, capped at 12"),
            ("Overdue audit findings", posture["deductions"]["Overdue audit findings"], f"{m['overdue_findings']} findings x 1 point, capped at 6"),
            ("Pending vendor risk acceptances", posture["deductions"]["Pending vendor risk acceptances"], f"{len(m['pending_vendor_acceptance'])} requests x 1 point, capped at 5"),
        ]
    ]
    story.append(_table(
        ["Posture driver", "Deduction", "Basis"],
        deduction_rows, [62, 24, 92], center_cols={1},
    ))
    story.append(Spacer(1, 6))
    story.append(_kpi_row([
        ("Total risks", m["total_risks"], f"{m['outside_appetite']} outside appetite", "#0B1F3A"),
        ("Critical / High residual", m["residual_critical_high"], f"Inherent: {m['inherent_critical_high']}", "#B91C1C" if m["residual_critical_high"] else "#15803D"),
        ("Compliance coverage", f"{m['compliance_coverage']}%", f"{m['implemented']} of {m['applicable_controls']} applicable", "#2563EB"),
        ("Open audit findings", m["open_findings"], f"{m['major_open_findings']} major NC", "#B45309" if m["open_findings"] else "#15803D"),
        ("Overdue remediation", m["overdue_actions"], f"{m['open_actions']} actions open", "#B91C1C" if m["overdue_actions"] else "#15803D"),
        ("Pending vendor acceptance", len(m["pending_vendor_acceptance"]), f"{m['high_risk_vendor_count']} high-risk vendors", "#B45309" if m["pending_vendor_acceptance"] else "#15803D"),
    ], w))

    story += _h2("2. Risk profile")
    story.append(_p(
        f"The register holds {m['total_risks']} risks. {m['inherent_critical_high']} are Critical or High before controls; "
        f"{m['residual_critical_high']} remain Critical or High after current controls. {m['outside_appetite']} risks are outside "
        f"appetite and need active treatment or CISO acceptance. {m['risks_in_treatment']} risks are in treatment, "
        f"{m['risks_accepted']} have an approved acceptance and {len(m['pending_risk_acceptance'])} acceptance request is pending."
    ))
    top_rows = [
        [r["risk_id"], r["title"], r["owner"], f"{r['inherent_score']} {r['inherent_level']}",
         f"{r['residual_score']} {r['residual_level']}", r["status"], _fmt_date(r["review_date"])]
        for r in risks[:6]
    ]
    story.append(_table(
        ["ID", "Risk", "Owner", "Inherent", "Residual", "Status", "Next review"],
        top_rows, [14, 58, 24, 20, 20, 22, 20], center_cols={0, 3, 4, 6},
    ))

    story += _h2("3. Compliance and ISO/IEC 27001 readiness")
    story.append(_p(
        f"{m['implemented']} of {m['applicable_controls']} applicable Annex A controls are implemented ({m['compliance_coverage']}%). "
        f"{m['partial']} controls are partially implemented and {m['not_implemented']} are not implemented. Evidence is registered "
        f"for {m['implemented_with_evidence']} of {m['implemented']} implemented controls ({m['evidence_coverage']}%). "
        f"{m['not_applicable']} controls are excluded with justification in the Statement of Applicability."
    ))
    theme_rows = [
        [t["theme"], t["applicable"], t["implemented"], f"{t['coverage']}%", t["partial"] + t["not_implemented"]]
        for t in themes
    ]
    story.append(_table(
        ["ISO 27001 theme", "Applicable", "Implemented", "Coverage", "Open gaps"],
        theme_rows, [58, 30, 30, 30, 30], center_cols={1, 2, 3, 4},
    ))

    story += _h2("4. Internal audit position")
    story.append(_p(
        f"{m['audits_active']} audits are active, {m['audits_planned']} are planned and {m['audits_completed']} are completed. "
        f"The audit programme has raised {m['total_findings']} findings: {m['findings_by_classification']['Major NC']} major "
        f"nonconformities, {m['findings_by_classification']['Minor NC']} minor nonconformities, "
        f"{m['findings_by_classification']['Observation']} observations and {m['findings_by_classification']['OFI']} opportunities "
        f"for improvement. {m['open_findings']} findings remain open and {m['overdue_findings']} are overdue."
    ))
    audit_rows = []
    for audit in m["audits"]:
        audit_findings = [f for f in m["findings"] if f["audit_ref"] == audit["audit_ref"]]
        audit_rows.append([
            audit["audit_ref"], audit["title"], audit["status"], len(audit_findings),
            len([f for f in audit_findings if f["status"] != "Closed"]),
            len([f for f in audit_findings if f["classification"] == "Major NC" and f["status"] != "Closed"]),
        ])
    story.append(_table(
        ["Ref", "Audit", "Status", "Findings", "Open", "Open major NC"],
        audit_rows, [16, 74, 24, 20, 20, 24], center_cols={0, 2, 3, 4, 5}, font_size="cell_small",
    ))

    story.append(PageBreak())
    story += _h2("5. Vendor risk position")
    story.append(_p(
        f"The vendor register contains {m['total_vendors']} vendors, of which {m['active_vendors']} are active. "
        f"{m['approved_vendors']} are approved, {m['conditional_vendors']} are conditional and {m['high_risk_vendor_count']} active "
        f"assessed vendors carry High or Critical residual risk. {len(m['pending_vendor_acceptance'])} risk acceptance request(s) "
        f"await a CISO decision. {m['open_vendor_findings']} vendor findings are open."
    ))
    vendor_rows = [
        [v["vendor_id"], v["name"], v["inherent_risk"], f"{v['risk_score']:.1f}% ({v['risk_rating']})" if v.get("risk_rating") else "Not assessed",
         v["onboarding_status"], v["acceptance_status"]]
        for v in m["high_risk_vendors"]
    ]
    if vendor_rows:
        story.append(_table(
            ["ID", "Vendor", "Inherent", "Residual risk", "Onboarding status", "Acceptance"],
            vendor_rows, [14, 54, 24, 34, 28, 24], center_cols={0, 2, 3, 5},
        ))
    else:
        story.append(_p("No active vendor currently carries High or Critical residual risk."))

    story += _h2("6. Policy and remediation position")
    story.append(_p(
        f"{m['approved_policies']} of {m['total_policies']} policies are approved. {len(m['pending_policy_approvals'])} policy "
        f"is awaiting approval, {len(m['overdue_policy_reviews'])} policy review(s) are overdue and {len(m['due_soon_policy_reviews'])} "
        f"review(s) are due within 30 days. The remediation register holds {m['open_actions']} open actions with an average "
        f"progress of {m['avg_open_progress']}%. {m['overdue_actions']} actions are overdue and {m['due_soon_actions']} are due within seven days."
    ))
    overdue_rows = [
        [a["action_ref"], a["title"], a["owner"], a["priority"], _fmt_date(a["due_date"]), f"{action_overdue_days(a)} days"]
        for a in sorted(m["overdue_action_list"], key=lambda a: action_overdue_days(a), reverse=True)[:8]
    ]
    if overdue_rows:
        story.append(_table(
            ["Action", "Overdue action", "Owner", "Priority", "Due", "Overdue"],
            overdue_rows, [14, 74, 26, 18, 20, 26], center_cols={0, 3, 4, 5}, font_size="cell_small",
        ))
    else:
        story.append(_p("No remediation actions are overdue."))

    story += _h2("7. Decisions requested")
    decisions = []
    for r in m["pending_risk_acceptance"]:
        decisions.append(f"Approve or reject the pending risk acceptance for {r['risk_id']} - {r['title']} (residual {r['residual_score']} {r['residual_level']}).")
    for v in m["pending_vendor_acceptance"]:
        decisions.append(f"Approve or reject the vendor risk acceptance for {v['vendor_id']} {v['name']} ({v['risk_rating']} residual risk, score {v['risk_score']:.1f}%).")
    for p in m["pending_policy_approvals"]:
        decisions.append(f"Approve policy {p['policy_ref']} - {p['title']} v{p['version']} or return it to draft.")
    ready = [f for f in m["open_finding_list"] if f["status"] == "Ready for Verification"]
    for f in ready:
        decisions.append(f"Verify closure evidence for audit finding {f['finding_ref']} - {f['title']}.")
    if not decisions:
        decisions.append("No formal approval decisions are pending. Continue monitoring overdue actions and policy reviews.")
    story.append(_bullets(decisions))

    story += _h2("8. Priorities for the next 30 days")
    priorities = []
    if m["overdue_action_list"]:
        priorities.append("Escalate overdue remediation actions: " + ", ".join(a["action_ref"] for a in sorted(m["overdue_action_list"], key=lambda a: action_overdue_days(a), reverse=True)) + ".")
    if m["major_open_findings"]:
        priorities.append(f"Close the {m['major_open_findings']} open major nonconformity findings, starting with privileged access review (F-101) and backup restoration testing (F-102).")
    if m["control_gap_list"]:
        priorities.append(f"Progress the {len(m['control_gap_list'])} open control gaps, especially monitoring activities (A.8.16), data loss prevention (A.8.12) and data masking (A.8.11).")
    if m["evidence_gap_list"]:
        priorities.append(f"Register evidence for the {len(m['evidence_gap_list'])} implemented controls that have no evidence reference.")
    if m["overdue_policy_reviews"]:
        priorities.append("Complete overdue policy reviews: " + ", ".join(f"{p['policy_ref']} {p['title']}" for p in m["overdue_policy_reviews"]) + ".")
    if m["vendor_reassessment_due"]:
        priorities.append("Complete vendor reassessments due within 30 days: " + ", ".join(f"{v['vendor_id']} {v['name']}" for v in m["vendor_reassessment_due"]) + ".")
    priorities.append("Hold the monthly GRC review and update the risk register, remediation progress and evidence register before the next management report.")
    story.append(_bullets(priorities))

    story += _h2("9. Basis of preparation")
    story.append(_p(
        "This summary is generated from the RISKOPS GRC platform database as of the report date. Risk scores use likelihood x "
        "impact on a 1-5 scale. Compliance coverage is implemented controls divided by applicable controls. The posture score "
        "is a transparent management heuristic, not an external benchmark. All company names, people, vendors and findings are "
        "fictional and created for a GRC portfolio demonstration.",
        "muted",
    ))
    return _build_doc(story, "Management Summary Report", "GRC posture, key risks and decisions requested")


# ===========================================================================
# Registry and sample generation
# ===========================================================================
REPORTS = [
    {
        "key": "risk_assessment", "title": "Risk Assessment Report", "filename": "01_Risk_Assessment_Report.pdf",
        "description": "Enterprise risk profile, heat map, top risks, full register and scoring methodology.",
        "builder": build_risk_assessment_report,
    },
    {
        "key": "risk_treatment", "title": "Risk Treatment Plan", "filename": "02_Risk_Treatment_Plan.pdf",
        "description": "Treatment strategy by risk, linked actions, overdue items and acceptance decisions.",
        "builder": build_risk_treatment_plan,
    },
    {
        "key": "iso_control_assessment", "title": "ISO 27001 Control Assessment", "filename": "03_ISO_27001_Control_Assessment.pdf",
        "description": "Annex A coverage, NIST CSF 2.0 alignment, gap register and evidence gaps.",
        "builder": build_iso_control_assessment,
    },
    {
        "key": "vendor_assessment", "title": "Vendor Security Assessment", "filename": "04_Vendor_Security_Assessment.pdf",
        "description": "Vendor scores, high-risk vendors, pending acceptances, findings and reassessment calendar.",
        "builder": build_vendor_security_assessment,
    },
    {
        "key": "internal_audit", "title": "Internal Audit Report", "filename": "05_Internal_Audit_Report.pdf",
        "description": "Audit scope, conclusion, findings register, detailed findings and corrective actions.",
        "builder": build_internal_audit_report,
    },
    {
        "key": "soa", "title": "Statement of Applicability", "filename": "06_Statement_of_Applicability.pdf",
        "description": "All 93 Annex A controls with applicability, justification, status, owner and evidence.",
        "builder": build_soa_report,
    },
    {
        "key": "management_summary", "title": "Management Summary Report", "filename": "07_Management_Summary_Report.pdf",
        "description": "Executive posture, KPIs, decisions requested and priorities for the next 30 days.",
        "builder": build_management_summary,
    },
]

REPORT_BY_KEY = {item["key"]: item for item in REPORTS}


def generate_report(key: str, **kwargs: Any) -> bytes:
    """Build one report by registry key. Extra keyword arguments go to the builder."""
    if key not in REPORT_BY_KEY:
        raise ValueError(f"Unknown report key: {key}")
    return REPORT_BY_KEY[key]["builder"](**kwargs)


def write_sample_reports(output_dir: str | Path | None = None) -> list[Path]:
    """Generate the seven portfolio deliverables as PDF files."""
    out = Path(output_dir) if output_dir else GENERATED_DIR
    out.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for item in REPORTS:
        data = item["builder"]()
        path = out / item["filename"]
        path.write_bytes(data)
        written.append(path)
    return written


if __name__ == "__main__":
    paths = write_sample_reports()
    for path in paths:
        print(f"Wrote {path} ({path.stat().st_size:,} bytes)")
