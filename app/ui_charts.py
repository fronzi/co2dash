"""
Plotly figure builders for the co2dash GUI. Pure functions (no Streamlit) so they
can be unit-tested. Visual identity: a precise 'laboratory instrument' palette —
electrochemistry teal, a carbon/energy amber, and clear feasibility semantics.
"""
from __future__ import annotations
import numpy as np
import plotly.graph_objects as go

# --- design tokens ------------------------------------------------------------
INK = "#14242E"; MUTED = "#5C6B73"; GRID = "#E3E8EC"
TEAL = "#0E7C86"; TEAL_BR = "#14A3B0"; AMBER = "#C77D17"
GREEN = "#1E8E5A"; RED = "#C0392B"
# cheap -> expensive (teal -> amber -> red)
MAC_SCALE = [[0.0, "#0E7C86"], [0.45, "#5BB6A6"], [0.7, AMBER], [1.0, "#9B2D20"]]


def _style(fig: go.Figure, height: int = 320) -> go.Figure:
    fig.update_layout(
        font=dict(family="Inter, system-ui, sans-serif", color=INK, size=13),
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        margin=dict(l=56, r=20, t=34, b=44), height=height,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0),
        hoverlabel=dict(font_family="JetBrains Mono, monospace"))
    fig.update_xaxes(gridcolor=GRID, zerolinecolor=GRID, linecolor=GRID)
    fig.update_yaxes(gridcolor=GRID, zerolinecolor=GRID, linecolor=GRID)
    return fig


def cost_waterfall(fixed: float, co2: float, elec: float, h2: float) -> go.Figure:
    """LCOP build-up as a waterfall ($/kg)."""
    labels = ["Capital + fixed", "CO₂ feed", "Electricity", "H₂", "LCOP"]
    vals = [fixed, co2, elec, h2, 0]
    fig = go.Figure(go.Waterfall(
        orientation="v", measure=["relative", "relative", "relative", "relative", "total"],
        x=labels, y=vals, connector=dict(line=dict(color=GRID)),
        increasing=dict(marker=dict(color=TEAL)),
        totals=dict(marker=dict(color=INK)),
        text=[f"{v:.2f}" for v in [fixed, co2, elec, h2, fixed+co2+elec+h2]],
        textposition="outside"))
    fig.update_yaxes(title_text="$/kg product")
    return _style(fig)


def cost_waterfall_terms(costs: dict) -> go.Figure:
    """LCOP build-up from decision.cost_breakdown ($/kg). Zero terms are kept
    out of the chart (they are still listed in the exported table)."""
    from co2dash.report import COST_TERM_LABELS as names
    items = [(names.get(k, k), float(v)) for k, v in costs.items() if abs(v) > 1e-12]
    total = float(sum(costs.values()))
    fig = go.Figure(go.Waterfall(
        orientation="v", measure=["relative"] * len(items) + ["total"],
        x=[n for n, _ in items] + ["LCOP"], y=[v for _, v in items] + [0],
        connector=dict(line=dict(color=GRID)),
        increasing=dict(marker=dict(color=TEAL)),
        totals=dict(marker=dict(color=INK)),
        text=[f"{v:.3f}" for _, v in items] + [f"{total:.3f}"],
        textposition="outside", cliponaxis=False))
    fig.update_yaxes(title_text="Cost ($ per kg product)",
                     range=[0, total * 1.18 if total > 0 else 1])
    return _style(fig)


def region_bars(regions, net, breakeven_label="net abatement = 0") -> go.Figure:
    """Net abatement by grid region (kg CO2 per kg product), sign shown by
    colour AND by position relative to the zero line."""
    order = np.argsort(net)
    regions = [regions[i] for i in order]; net = [net[i] for i in order]
    fig = go.Figure(go.Bar(
        y=regions, x=net, orientation="h",
        marker=dict(color=[GREEN if v > 0 else RED for v in net]),
        text=[f"{v:+.2f}" for v in net], textposition="outside", cliponaxis=False,
        hovertemplate="%{y}<br>net %{x:+.3f} kg CO₂/kg<extra></extra>"))
    fig.add_vline(x=0, line=dict(color=INK, width=1.5),
                  annotation_text=breakeven_label, annotation_position="top")
    fig.update_xaxes(title_text="Net abatement (kg CO₂ per kg product)")
    return _style(fig, height=max(300, 34 * len(regions) + 90))


def mac_distribution(mac: np.ndarray, carbon_price: float,
                     p05: float, median: float, p95: float,
                     scale: float = 1.0, unit: str = "$/kg CO₂") -> go.Figure:
    """Histogram of the finite MAC draws. `scale` converts the stored $/kg
    (e.g. 1000 for $/t). Draws above the 99th percentile are stacked into the
    last bin — say so wherever this figure is shown."""
    finite = np.isfinite(mac)
    data = mac[finite] * scale
    carbon_price, median = carbon_price * scale, median * scale
    if data.size:
        hi = np.percentile(data, 99)
        data = np.clip(data, None, hi)
    fig = go.Figure()
    fig.add_trace(go.Histogram(x=data, nbinsx=50, marker=dict(color=TEAL_BR, opacity=0.85),
                               name="MAC draws", hovertemplate="MAC %{x:,.3g} " + unit + "<extra></extra>"))
    fig.add_vrect(x0=float(np.min(data)) if data.size else 0, x1=carbon_price,
                  fillcolor=GREEN, opacity=0.08, line_width=0)
    # the two labels sit on opposite sides of their lines, away from each other,
    # so they cannot collide when the median is close to the carbon price
    cp_left = carbon_price <= median
    fig.add_vline(x=carbon_price, line=dict(color=GREEN, dash="dash", width=2),
                  annotation_text="carbon price", annotation_font_color=GREEN,
                  annotation_position="top left" if cp_left else "top right")
    fig.add_vline(x=median, line=dict(color=INK, width=2),
                  annotation_text="median",
                  annotation_position="top right" if cp_left else "top left")
    fig.update_xaxes(title_text=f"Marginal abatement cost ({unit})")
    fig.update_yaxes(title_text="Monte-Carlo draws (count)")
    return _style(fig)


def envelope_heatmap(X, Y, mac, feasible, xlabel, ylabel,
                     scale: float = 1.0, unit: str = "$/kg CO₂") -> go.Figure:
    """MAC over two levers. Colour is capped at the 95th percentile of the
    finite values; cells with no net abatement are left blank."""
    Z = mac.copy() * scale
    fin = np.isfinite(Z)
    if fin.any():
        Z = np.where(fin, Z, np.nan)
        cap = np.nanpercentile(Z[fin], 95)
        Z = np.clip(Z, None, cap)
    x = X[0, :]; y = Y[:, 0]
    fig = go.Figure()
    fig.add_trace(go.Heatmap(z=Z, x=x, y=y, colorscale=MAC_SCALE,
                             colorbar=dict(title="MAC<br>" + unit),
                             hovertemplate=f"{xlabel} %{{x:.3g}}<br>{ylabel} %{{y:.3g}}"
                                           "<br>MAC %{z:,.3g}<extra></extra>"))
    fig.add_trace(go.Contour(z=feasible.astype(float), x=x, y=y,
                             showscale=False, contours=dict(start=0.5, end=0.5, size=1,
                             coloring="lines"), line=dict(color="white", width=3),
                             colorscale=[[0, "white"], [1, "white"]],
                             hoverinfo="skip", name="feasibility boundary"))
    fig.update_xaxes(title_text=xlabel)
    fig.update_yaxes(title_text=ylabel)
    return _style(fig, height=420)


def sobol_tornado(names, s1, st) -> go.Figure:
    fig = go.Figure()
    fig.add_trace(go.Bar(y=names, x=st, orientation="h", name="ST (total)",
                         marker=dict(color=AMBER)))
    fig.add_trace(go.Bar(y=names, x=s1, orientation="h", name="S1 (first-order)",
                         marker=dict(color=TEAL)))
    fig.update_layout(barmode="group", yaxis=dict(autorange="reversed"))
    fig.update_xaxes(title_text="Sobol index (share of output variance)")
    return _style(fig, height=300)


def reliability_diagram(levels, before, after) -> go.Figure:
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=[0, 1], y=[0, 1], mode="lines",
                             line=dict(color=MUTED, dash="dot"), name="ideal"))
    fig.add_trace(go.Scatter(x=levels, y=before, mode="lines+markers",
                             line=dict(color=RED, dash="dash"),
                             marker=dict(symbol="x", size=9), name="before calibration"))
    fig.add_trace(go.Scatter(x=levels, y=after, mode="lines+markers",
                             line=dict(color=GREEN),
                             marker=dict(symbol="circle", size=8), name="after calibration"))
    fig.update_xaxes(title_text="Nominal coverage (fraction)", range=[0, 1])
    fig.update_yaxes(title_text="Empirical coverage (fraction)", range=[0, 1])
    return _style(fig, height=320)


def headroom_cost_bars(cases, conventional: float) -> go.Figure:
    """Cost per kg split by term, one stacked bar per headroom case, with the
    conventional product price as a reference line. Shows where the cost sits
    and how little of it a catalyst can touch."""
    from co2dash.report import COST_TERM_LABELS as names
    keys = [k for k in cases[0].costs if any(abs(c.costs.get(k, 0.0)) > 1e-12 for c in cases)]
    shades = [TEAL, "#5BB6A6", AMBER, "#9B2D20", INK, MUTED, "#7A8C96", "#B9C6CD"]
    fig = go.Figure()
    for i, k in enumerate(keys):
        fig.add_trace(go.Bar(
            y=[c.name for c in cases], x=[c.costs.get(k, 0.0) for c in cases],
            name=names.get(k, k), orientation="h",
            marker=dict(color=shades[i % len(shades)]),
            hovertemplate=f"{names.get(k, k)}: %{{x:.3f}} $/kg<extra></extra>"))
    fig.add_vline(x=conventional, line=dict(color=RED, width=2, dash="dash"),
                  annotation_text=f"conventional price {conventional:.2f}",
                  annotation_position="top")
    fig.update_xaxes(title_text="Cost ($ per kg product)")
    fig.update_yaxes(autorange="reversed")
    fig = _style(fig, height=340)
    fig.update_layout(barmode="relative", margin=dict(t=30, b=110),
                      legend=dict(orientation="h", yanchor="top", y=-0.3, x=0))
    return fig


def pilot_vs_equilibrium(ids, per_pass, limits) -> go.Figure:
    """Measured carbon to methanol per pass for each catalyst, with the
    equilibrium limit at its own measurement condition as a marker."""
    fig = go.Figure()
    fig.add_trace(go.Bar(x=ids, y=per_pass, name="measured (mean)",
                         marker=dict(color=TEAL),
                         hovertemplate="%{x}: %{y:.1%}<extra>measured</extra>"))
    fig.add_trace(go.Scatter(x=ids, y=limits, mode="markers", name="equilibrium limit",
                             marker=dict(symbol="line-ew-open", size=28, color=RED,
                                         line=dict(width=3)),
                             hovertemplate="%{x}: %{y:.1%}<extra>equilibrium</extra>"))
    fig.update_yaxes(title_text="Carbon to methanol per pass", tickformat=".0%",
                     rangemode="tozero")
    return _style(fig, height=300)
