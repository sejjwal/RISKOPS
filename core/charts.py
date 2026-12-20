"""Plotly charts shared by the dashboard and module pages."""
from __future__ import annotations

from collections import Counter
from typing import Iterable, Mapping

import plotly.graph_objects as go

NAVY = "#0B1F3A"
TEAL = "#0F766E"
BLUE = "#2563EB"
INK = "#1E293B"
MUTED = "#64748B"
GRID = "#E2E8F0"
LEVEL_COLORS = {"Critical": "#DC2626", "High": "#F97316", "Medium": "#EAB308", "Low": "#16A34A"}
STATUS_COLORS = {
    "Open": "#2563EB", "In Remediation": "#F59E0B", "Ready for Verification": "#8B5CF6", "Closed": "#16A34A",
    "In Progress": "#F59E0B", "Blocked": "#DC2626", "Done": "#0EA5E9", "Cancelled": "#94A3B8",
}
SOURCE_COLORS = {"Risk": "#0F766E", "Audit": "#2563EB", "Vendor": "#7C3AED", "Control": "#D97706", "Policy": "#DB2777", "Manual": "#64748B"}

CHART_CONFIG = {"displayModeBar": False, "responsive": True}


def _base_layout(fig: go.Figure, height: int = 360, showlegend: bool = True) -> go.Figure:
    fig.update_layout(
        height=height,
        margin=dict(l=10, r=16, t=18, b=10),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Inter, Segoe UI, sans-serif", size=12, color=INK),
        showlegend=showlegend,
        legend=dict(orientation="h", yanchor="bottom", y=-0.22, xanchor="left", x=0, font=dict(size=11, color=INK)),
        hoverlabel=dict(bgcolor="white", bordercolor=GRID, font=dict(size=12, color=INK)),
    )
    return fig


def risk_heatmap_fig(risks: Iterable[Mapping], mode: str = "Residual") -> go.Figure:
    """5x5 heat map. Cell colour is the risk band; text shows counts and IDs."""
    risks = list(risks)
    l_field = "residual_likelihood" if mode == "Residual" else "likelihood"
    i_field = "residual_impact" if mode == "Residual" else "impact"
    z, text, custom, hover = [], [], [], []
    for impact in range(1, 6):
        z_row, text_row, custom_row, hover_row = [], [], [], []
        for likelihood in range(1, 6):
            score = likelihood * impact
            ids = [r["risk_id"] for r in risks if int(r[l_field]) == likelihood and int(r[i_field]) == impact]
            z_row.append(score)
            text_row.append(f"<b>{len(ids)}</b>" + (f"<br><span style='font-size:9.5px'>{', '.join(ids)}</span>" if ids else ""))
            custom_row.append(", ".join(ids) if ids else "No risks")
            hover_row.append(f"{mode} likelihood {likelihood} x impact {impact} = {score} ({len(ids)} risk{'s' if len(ids) != 1 else ''})")
        z.append(z_row); text.append(text_row); custom.append(custom_row); hover.append(hover_row)
    colorscale = [
        [0.00, "#DCFCE7"], [0.155, "#DCFCE7"], [0.156, "#FEF9C3"], [0.355, "#FEF9C3"],
        [0.356, "#FFEDD5"], [0.555, "#FFEDD5"], [0.556, "#FEE2E2"], [1.00, "#FEE2E2"],
    ]
    fig = go.Figure(go.Heatmap(
        z=z, x=["1 Rare", "2 Unlikely", "3 Possible", "4 Likely", "5 Almost Certain"],
        y=["1 Insignificant", "2 Minor", "3 Moderate", "4 Major", "5 Severe"],
        text=text, customdata=custom, hovertext=hover, hoverinfo="text",
        texttemplate="%{text}", textfont=dict(size=11, color=INK),
        colorscale=colorscale, zmin=1, zmax=25, showscale=False, xgap=4, ygap=4,
        hovertemplate="%{hovertext}<extra></extra>",
    ))
    _base_layout(fig, height=430, showlegend=False)
    fig.update_xaxes(title=dict(text="Likelihood", font=dict(size=11, color=MUTED)), side="bottom", showgrid=False, tickfont=dict(size=10.5))
    fig.update_yaxes(title=dict(text="Impact", font=dict(size=11, color=MUTED)), showgrid=False, tickfont=dict(size=10.5))
    return fig


def risk_level_donut(risks: Iterable[Mapping], field: str = "residual_level") -> go.Figure:
    counts = Counter(r[field] for r in risks)
    labels = [level for level in ("Critical", "High", "Medium", "Low") if counts.get(level)]
    values = [counts[level] for level in labels]
    total = sum(values)
    fig = go.Figure(go.Pie(
        labels=labels, values=values, hole=0.64, sort=False,
        marker=dict(colors=[LEVEL_COLORS[level] for level in labels], line=dict(color="white", width=2)),
        textinfo="none", hovertemplate="%{label}: %{value} risks (%{percent})<extra></extra>",
    ))
    fig.add_annotation(text=f"<b>{total}</b><br><span style='font-size:10px;color:{MUTED}'>risks</span>", showarrow=False, font=dict(size=22, color=NAVY))
    _base_layout(fig, height=300)
    return fig


def coverage_bar(themes: list[Mapping], height: int = 300) -> go.Figure:
    fig = go.Figure(go.Bar(
        x=[t["coverage"] for t in themes], y=[t["theme"] for t in themes], orientation="h",
        marker=dict(color=[TEAL if t["coverage"] >= 70 else ("#0EA5E9" if t["coverage"] >= 50 else "#F59E0B") for t in themes], cornerradius=6),
        text=[f"{t['coverage']}%" for t in themes], textposition="outside", cliponaxis=False,
        customdata=[[t["implemented"], t["applicable"], t["partial"] + t["not_implemented"]] for t in themes],
        hovertemplate="%{y}<br>Implemented: %{customdata[0]} of %{customdata[1]}<br>Open gaps: %{customdata[2]}<extra></extra>",
    ))
    _base_layout(fig, height=height, showlegend=False)
    fig.update_xaxes(range=[0, 112], showgrid=True, gridcolor=GRID, zeroline=False, ticksuffix="%", tickfont=dict(size=10))
    fig.update_yaxes(autorange="reversed", showgrid=False, tickfont=dict(size=11))
    return fig


def nist_bar(nist: list[Mapping], height: int = 290) -> go.Figure:
    labels = [f"{n['name']} ({n['code']})" for n in nist]
    fig = go.Figure(go.Bar(
        x=[n["coverage"] for n in nist], y=labels, orientation="h",
        marker=dict(color="#2563EB", cornerradius=6), text=[f"{n['coverage']}%" for n in nist],
        textposition="outside", cliponaxis=False,
        customdata=[[n["implemented"], n["applicable"]] for n in nist],
        hovertemplate="%{y}<br>Implemented: %{customdata[0]} of %{customdata[1]}<extra></extra>",
    ))
    _base_layout(fig, height=height, showlegend=False)
    fig.update_xaxes(range=[0, 112], showgrid=True, gridcolor=GRID, zeroline=False, ticksuffix="%", tickfont=dict(size=10))
    fig.update_yaxes(autorange="reversed", showgrid=False, tickfont=dict(size=11))
    return fig


def status_donut(counts: Mapping[str, int], colors: Mapping[str, str] | None = None, center_label: str = "open", height: int = 300) -> go.Figure:
    colors = colors or STATUS_COLORS
    labels = [label for label, value in counts.items() if value]
    values = [counts[label] for label in labels]
    total = sum(values)
    fig = go.Figure(go.Pie(
        labels=labels, values=values, hole=0.64, sort=False,
        marker=dict(colors=[colors.get(label, "#94A3B8") for label in labels], line=dict(color="white", width=2)),
        textinfo="none", hovertemplate="%{label}: %{value} (%{percent})<extra></extra>",
    ))
    fig.add_annotation(text=f"<b>{total}</b><br><span style='font-size:10px;color:{MUTED}'>{center_label}</span>", showarrow=False, font=dict(size=22, color=NAVY))
    _base_layout(fig, height=height)
    return fig


def source_bar(source_counts: Mapping[str, int], height: int = 300) -> go.Figure:
    order = [s for s in ("Risk", "Audit", "Vendor", "Control", "Policy", "Manual") if source_counts.get(s)]
    values = [source_counts[s] for s in order]
    fig = go.Figure(go.Bar(
        x=values, y=order, orientation="h", marker=dict(color=[SOURCE_COLORS.get(s, TEAL) for s in order], cornerradius=6),
        text=values, textposition="outside", cliponaxis=False, hovertemplate="%{y}: %{x} open actions<extra></extra>",
    ))
    _base_layout(fig, height=height, showlegend=False)
    fig.update_xaxes(range=[0, max(values + [1]) + 3], showgrid=True, gridcolor=GRID, zeroline=False, dtick=2, tickfont=dict(size=10))
    fig.update_yaxes(autorange="reversed", showgrid=False, tickfont=dict(size=11))
    return fig


def posture_gauge(score: float, label: str, height: int = 240) -> go.Figure:
    """Executive posture gauge with fixed bands (red/amber/blue/green)."""
    color = "#DC2626" if score < 50 else "#D97706" if score < 70 else "#2563EB" if score < 85 else "#16A34A"
    fig = go.Figure(go.Indicator(
        mode="gauge+number", value=score,
        number=dict(suffix=" / 100", font=dict(size=27, color=NAVY, family="Inter, Segoe UI, sans-serif")),
        gauge=dict(
            axis=dict(range=[0, 100], tickwidth=0, tickcolor="white", dtick=25, tickfont=dict(size=9, color=MUTED)),
            bar=dict(color=color, thickness=0.30), bgcolor="#FFFFFF", borderwidth=0,
            steps=[
                dict(range=[0, 50], color="#FEE2E2"), dict(range=[50, 70], color="#FEF3C7"),
                dict(range=[70, 85], color="#DBEAFE"), dict(range=[85, 100], color="#DCFCE7"),
            ],
        ),
        title=dict(text=f"<span style='font-size:12px;color:{MUTED}'>Overall posture</span><br><b style='font-size:16px;color:{NAVY}'>{label}</b>", font=dict(size=14)),
        domain=dict(x=[0.05, 0.95], y=[0.0, 0.78]),
    ))
    fig.update_layout(height=height, margin=dict(l=22, r=22, t=18, b=4), paper_bgcolor="rgba(0,0,0,0)", font=dict(family="Inter, Segoe UI, sans-serif"))
    return fig
