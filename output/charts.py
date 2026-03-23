"""Plotly chart generation for LSG stress testing engine."""

from typing import Dict, List, Optional
import pandas as pd

try:
    import plotly.graph_objects as go
    import plotly.express as px
    from plotly.subplots import make_subplots
    HAS_PLOTLY = True
except ImportError:
    HAS_PLOTLY = False

from config import VERDICT_HARD_PASS, VERDICT_CONDITIONAL, VERDICT_HARD_FAIL

# Color palette
COLORS = {
    "senior_debt": "#1565C0",
    "seller_equity": "#43A047",
    "seller_note": "#7B1FA2",
    "product_b": "#E53935",
    "product_a": "#FB8C00",
    "pass": "#4CAF50",
    "conditional": "#FFC107",
    "fail": "#F44336",
    "base": "#1565C0",
    "conservative": "#43A047",
    "stress": "#FFA000",
    "severe": "#F44336",
    "catastrophic": "#880E4F",
}


def _check_plotly():
    if not HAS_PLOTLY:
        raise ImportError("plotly is required. Install with: pip install plotly")


def capital_stack_chart(result) -> "go.Figure":
    """Stacked bar chart showing capital stack composition."""
    _check_plotly()
    cs = result.capital_stack
    components = [
        ("Senior Debt", cs["senior_debt"], COLORS["senior_debt"]),
        ("Seller Equity", cs["seller_equity"], COLORS["seller_equity"]),
        ("Seller Note", cs["seller_note"], COLORS["seller_note"]),
        ("Product B", cs["product_b"], COLORS["product_b"]),
        ("Product A", cs["product_a"], COLORS["product_a"]),
    ]

    fig = go.Figure()
    for name, amount, color in components:
        fig.add_trace(go.Bar(
            name=name,
            x=[result.deal_name],
            y=[amount],
            marker_color=color,
            text=f"${amount:,.0f}",
            textposition="inside",
        ))

    fig.update_layout(
        barmode="stack",
        title=f"Capital Stack — {result.deal_name}",
        yaxis_title="Amount ($)",
        xaxis_title="",
        height=500,
        template="plotly_white",
        legend=dict(orientation="h", yanchor="bottom", y=-0.3),
    )
    return fig


def product_b_timeline_chart(result) -> "go.Figure":
    """Area chart showing Product B % of equity over time with 30% cap line."""
    _check_plotly()

    # Use scenario data to show Product B balance over 36 months
    fcf_df = result.cash_flow_waterfall
    months = fcf_df["month"].tolist()

    from models.product_b import ProductBNote
    note = ProductBNote(
        principal=result.product_b,
        rate=0.13,
        term_months=24,
        issue_month=0,
    )
    equity_value = result.equity_value

    pb_balances = [note.balance_at_month(m) for m in months]
    pb_pcts = [b / equity_value * 100 if equity_value > 0 else 0 for b in pb_balances]

    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=months,
        y=pb_pcts,
        fill="tozeroy",
        name="Product B % of Equity",
        line=dict(color=COLORS["product_b"], width=2),
        fillcolor="rgba(229, 57, 53, 0.2)",
    ))
    fig.add_hline(y=30, line_dash="dash", line_color="red",
                  annotation_text="30% Cap", annotation_position="right")
    fig.add_hline(y=25, line_dash="dot", line_color="orange",
                  annotation_text="25% Warning", annotation_position="right")

    fig.update_layout(
        title="Product B Balance as % of Equity",
        xaxis_title="Month",
        yaxis_title="Product B % of Equity",
        yaxis_ticksuffix="%",
        height=400,
        template="plotly_white",
    )
    return fig


def fcf_waterfall_chart(result) -> "go.Figure":
    """Monthly FCF waterfall showing components."""
    _check_plotly()
    df = result.cash_flow_waterfall.head(24)  # First 24 months

    fig = go.Figure()
    fig.add_trace(go.Bar(
        x=df["month"],
        y=df["ebitda_monthly"],
        name="EBITDA",
        marker_color=COLORS["base"],
    ))
    fig.add_trace(go.Bar(
        x=df["month"],
        y=-df["senior_debt_service"],
        name="Senior Debt Service",
        marker_color=COLORS["senior_debt"],
    ))
    fig.add_trace(go.Bar(
        x=df["month"],
        y=-df["maintenance_capex"],
        name="CapEx",
        marker_color=COLORS["seller_note"],
    ))
    fig.add_trace(go.Bar(
        x=df["month"],
        y=-df["taxes"],
        name="Taxes",
        marker_color="gray",
    ))
    fig.add_trace(go.Scatter(
        x=df["month"],
        y=df["lsg_fcf"],
        name="LSG FCF",
        mode="lines+markers",
        line=dict(color=COLORS["pass"], width=3),
    ))

    fig.update_layout(
        barmode="relative",
        title="Monthly FCF Waterfall (Base Case, 24 Months)",
        xaxis_title="Month",
        yaxis_title="Amount ($)",
        height=450,
        template="plotly_white",
        legend=dict(orientation="h", yanchor="bottom", y=-0.3),
    )
    return fig


def portfolio_growth_chart(results: Dict[str, pd.DataFrame]) -> "go.Figure":
    """Multi-line chart of portfolio EBITDA, FCF, and intrinsic value by scenario."""
    _check_plotly()

    scenario_colors = {
        "base": COLORS["base"],
        "conservative": COLORS["conservative"],
        "stress": COLORS["stress"],
        "severe": COLORS["severe"],
        "catastrophic": COLORS["catastrophic"],
    }

    fig = make_subplots(rows=2, cols=1,
                        subplot_titles=("Portfolio EBITDA by Scenario", "Portfolio FCF by Scenario"),
                        shared_xaxes=True)

    for name, df in results.items():
        color = scenario_colors.get(name, "#888")
        fig.add_trace(go.Scatter(
            x=df["month"], y=df["portfolio_ebitda"],
            name=f"{name.title()} EBITDA",
            line=dict(color=color, width=2),
        ), row=1, col=1)
        fig.add_trace(go.Scatter(
            x=df["month"], y=df["portfolio_fcf"],
            name=f"{name.title()} FCF",
            line=dict(color=color, width=2, dash="dash"),
            showlegend=False,
        ), row=2, col=1)

    fig.update_layout(
        title="Portfolio Growth by Scenario",
        height=600,
        template="plotly_white",
        legend=dict(orientation="h", yanchor="bottom", y=-0.15),
    )
    fig.update_yaxes(title_text="EBITDA ($)", row=1, col=1, tickformat="$,.0f")
    fig.update_yaxes(title_text="FCF ($)", row=2, col=1, tickformat="$,.0f")
    fig.update_xaxes(title_text="Month", row=2, col=1)
    return fig


def sensitivity_heatmap(result) -> "go.Figure":
    """Color-coded heatmap of sensitivity matrix (growth vs refi timing, at fixed leverage)."""
    _check_plotly()

    df = result.sensitivity["summary"]
    # Use the middle leverage value
    leverages = sorted(df["refi_leverage"].unique())
    mid_lev = leverages[len(leverages) // 2]
    sub = df[df["refi_leverage"] == mid_lev]

    # Pivot to matrix
    verdict_num = {VERDICT_HARD_PASS: 1, VERDICT_CONDITIONAL: 0, VERDICT_HARD_FAIL: -1}
    sub = sub.copy()
    sub["verdict_num"] = sub["verdict"].map(verdict_num)
    pivot = sub.pivot(index="growth_rate", columns="refi_timing", values="verdict_num")

    fig = go.Figure(go.Heatmap(
        z=pivot.values,
        x=[f"M{t}" for t in pivot.columns],
        y=[f"{g:.0%}" for g in pivot.index],
        colorscale=[[0, COLORS["fail"]], [0.5, COLORS["conditional"]], [1, COLORS["pass"]]],
        zmin=-1, zmax=1,
        text=[[{1: "PASS", 0: "COND", -1: "FAIL"}.get(v, "") for v in row] for row in pivot.values],
        texttemplate="%{text}",
        showscale=False,
    ))

    fig.update_layout(
        title=f"Sensitivity: Growth vs Refi Timing (Leverage {mid_lev:.1f}x)",
        xaxis_title="Refi Timing",
        yaxis_title="EBITDA Growth Rate",
        height=400,
        template="plotly_white",
    )
    return fig


def scenario_comparison_chart(result) -> "go.Figure":
    """Multi-line FCF by scenario over 36 months."""
    _check_plotly()

    scenario_colors = {
        "base": COLORS["base"],
        "conservative": COLORS["conservative"],
        "bear": COLORS["stress"],
        "stress": COLORS["severe"],
        "severe": COLORS["catastrophic"],
    }

    fig = go.Figure()
    for name, s in result.scenarios.items():
        monthly_fcf = s["fcf_summary"]["monthly_fcf"]
        months = list(range(1, len(monthly_fcf) + 1))
        color = scenario_colors.get(name, "#888")
        fig.add_trace(go.Scatter(
            x=months,
            y=monthly_fcf,
            name=name.title(),
            line=dict(color=color, width=2),
        ))

    fig.add_hline(y=0, line_dash="dash", line_color="black", line_width=1)
    fig.update_layout(
        title="Monthly LSG FCF by Scenario (36 Months)",
        xaxis_title="Month",
        yaxis_title="Monthly FCF ($)",
        yaxis_tickformat="$,.0f",
        height=400,
        template="plotly_white",
        legend=dict(orientation="h", yanchor="bottom", y=-0.25),
    )
    return fig


def product_b_stacking_chart(portfolio_results: Dict[str, pd.DataFrame]) -> "go.Figure":
    """Show Product B % of equity across portfolio scenarios."""
    _check_plotly()

    scenario_colors = {
        "base": COLORS["base"],
        "conservative": COLORS["conservative"],
        "stress": COLORS["stress"],
        "severe": COLORS["severe"],
        "catastrophic": COLORS["catastrophic"],
    }

    fig = go.Figure()
    for name, df in portfolio_results.items():
        color = scenario_colors.get(name, "#888")
        fig.add_trace(go.Scatter(
            x=df["month"],
            y=df["product_b_pct_equity"] * 100,
            name=name.title(),
            line=dict(color=color, width=2),
        ))

    fig.add_hline(y=30, line_dash="dash", line_color="red",
                  annotation_text="30% Cap", annotation_position="right")
    fig.add_hline(y=25, line_dash="dot", line_color="orange",
                  annotation_text="25% Warning", annotation_position="right")

    fig.update_layout(
        title="Portfolio Product B % of Equity by Scenario",
        xaxis_title="Month",
        yaxis_title="Product B % of Equity",
        yaxis_ticksuffix="%",
        height=400,
        template="plotly_white",
        legend=dict(orientation="h", yanchor="bottom", y=-0.25),
    )
    return fig


def save_chart(fig: "go.Figure", path: str) -> str:
    """Save a Plotly figure as HTML."""
    _check_plotly()
    from pathlib import Path
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    fig.write_html(str(p))
    return str(p)
