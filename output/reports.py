"""Rich terminal reports for deal stress tests and portfolio simulations."""

from typing import Dict, Optional
import pandas as pd
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.text import Text
from rich import box

from config import VERDICT_HARD_PASS, VERDICT_CONDITIONAL, VERDICT_HARD_FAIL

console = Console()


def _verdict_color(verdict: str) -> str:
    return {
        VERDICT_HARD_PASS: "bold green",
        VERDICT_CONDITIONAL: "bold yellow",
        VERDICT_HARD_FAIL: "bold red",
    }.get(verdict, "white")


def _fmt_dollar(v: float) -> str:
    return f"${v:,.0f}"


def _fmt_pct(v: float) -> str:
    return f"{v:.1%}"


def _fmt_x(v: float) -> str:
    return f"{v:.2f}x"


def print_deal_summary(result) -> None:
    """Print a full stress test result to terminal."""
    verdict_color = _verdict_color(result.verdict)

    # ── Header ───────────────────────────────────────────────────────────────
    title = Text(f" {result.deal_name} — Stress Test Report ", style=f"bold white on {'green' if result.verdict == VERDICT_HARD_PASS else 'red' if result.verdict == VERDICT_HARD_FAIL else 'yellow'}")
    verdict_text = Text(f"  {result.verdict}  ", style=f"bold white on {'green' if result.verdict == VERDICT_HARD_PASS else 'red' if result.verdict == VERDICT_HARD_FAIL else 'yellow'}")
    console.print()
    console.print(Panel(title, expand=False))
    console.print(f"  Verdict: ", end="")
    console.print(verdict_text)
    console.print()

    # ── Capital Stack ─────────────────────────────────────────────────────────
    cs = result.capital_stack
    stack_table = Table(title="Capital Stack", box=box.SIMPLE_HEAVY, show_header=True)
    stack_table.add_column("Component", style="cyan", min_width=20)
    stack_table.add_column("Amount", justify="right", style="white")
    stack_table.add_column("% of Total", justify="right", style="white")

    stack_table.add_row("Purchase Price", _fmt_dollar(cs["purchase_price"]), "100.0%")
    stack_table.add_row("Senior Debt", _fmt_dollar(cs["senior_debt"]), _fmt_pct(cs["senior_debt_pct"]))
    stack_table.add_row("Seller Equity", _fmt_dollar(cs["seller_equity"]), _fmt_pct(cs["seller_equity_pct"]))
    stack_table.add_row("Seller Note", _fmt_dollar(cs["seller_note"]), _fmt_pct(cs["seller_note_pct"]))
    stack_table.add_row("Product B", _fmt_dollar(cs["product_b"]), _fmt_pct(cs["product_b_pct"]))
    stack_table.add_row("Product A", _fmt_dollar(cs["product_a"]), _fmt_pct(cs["product_a_pct"]))
    console.print(stack_table)

    # ── Key Metrics ───────────────────────────────────────────────────────────
    metrics_table = Table(title="Key Metrics", box=box.SIMPLE_HEAVY)
    metrics_table.add_column("Metric", style="cyan", min_width=28)
    metrics_table.add_column("Value", justify="right")
    metrics_table.add_column("Status", justify="center")

    dscr_status = "✓" if result.dscr >= 1.5 else ("⚠" if result.dscr >= 1.25 else "✗")
    dscr_color = "green" if result.dscr >= 1.5 else ("yellow" if result.dscr >= 1.25 else "red")
    metrics_table.add_row("DSCR", _fmt_x(result.dscr), Text(dscr_status, style=dscr_color))

    fcf_status = "✓" if result.annual_fcf > 0 else "✗"
    fcf_color = "green" if result.annual_fcf > 0 else "red"
    metrics_table.add_row("Annual FCF (Base)", _fmt_dollar(result.annual_fcf), Text(fcf_status, style=fcf_color))

    pb_status = "✓" if result.product_b_pct_equity < 0.25 else ("⚠" if result.product_b_pct_equity < 0.30 else "✗")
    pb_color = "green" if result.product_b_pct_equity < 0.25 else ("yellow" if result.product_b_pct_equity < 0.30 else "red")
    metrics_table.add_row("Product B % of Equity", _fmt_pct(result.product_b_pct_equity), Text(pb_status, style=pb_color))

    metrics_table.add_row("Equity Value", _fmt_dollar(result.equity_value), "")
    console.print(metrics_table)

    # ── Scenario Results ──────────────────────────────────────────────────────
    scenario_table = Table(title="Scenario Analysis", box=box.SIMPLE_HEAVY)
    scenario_table.add_column("Scenario", style="cyan", min_width=16)
    scenario_table.add_column("Growth", justify="right")
    scenario_table.add_column("Verdict", justify="center")
    scenario_table.add_column("Repay?", justify="center")
    scenario_table.add_column("Surplus / Shortfall", justify="right")
    scenario_table.add_column("FCF 36mo", justify="right")

    for name, s in result.scenarios.items():
        r = s["refi_result"]
        v = s["verdict"]
        vc = _verdict_color(v)
        repay_icon = "✓" if r.can_repay else "✗"
        repay_color = "green" if r.can_repay else "red"
        surplus_str = _fmt_dollar(r.surplus) if r.can_repay else f"-{_fmt_dollar(r.shortfall)}"
        surplus_color = "green" if r.can_repay else "red"
        scenario_table.add_row(
            name.title(),
            _fmt_pct(s["growth_rate"]),
            Text(v, style=vc),
            Text(repay_icon, style=repay_color),
            Text(surplus_str, style=surplus_color),
            _fmt_dollar(s["fcf_summary"]["total_lsg_fcf_36mo"]),
        )
    console.print(scenario_table)

    # ── Sensitivity Summary ───────────────────────────────────────────────────
    sens = result.sensitivity
    console.print(f"\n  [bold]Sensitivity Matrix[/bold]: Pass Rate [cyan]{sens['pass_rate']:.0%}[/cyan] | Hard Pass Rate [green]{sens['hard_pass_rate']:.0%}[/green]")

    # ── Break-Even ────────────────────────────────────────────────────────────
    be = result.break_even
    be_table = Table(title="Break-Even Analysis", box=box.SIMPLE_HEAVY)
    be_table.add_column("Parameter", style="cyan", min_width=30)
    be_table.add_column("Break-Even Value", justify="right")

    be_table.add_row("Min EBITDA for DSCR ≥ 1.25", _fmt_dollar(be.min_ebitda_for_dscr))
    be_table.add_row("Min Growth for Product B Repayment", _fmt_pct(be.min_growth_for_repay))
    be_table.add_row("Max Product B Repayable (Base)", _fmt_dollar(be.max_product_b_repayable))
    be_table.add_row("Max Leverage for DSCR ≥ 1.25", _fmt_x(be.max_leverage_for_dscr))
    console.print(be_table)

    # ── Flags ─────────────────────────────────────────────────────────────────
    if result.flags:
        console.print("\n  [bold red]Flags:[/bold red]")
        for f in result.flags:
            console.print(f"  • [red]{f}[/red]")

    # ── Alternatives ──────────────────────────────────────────────────────────
    if result.alternatives:
        alt = result.alternatives
        console.print(f"\n  [bold yellow]Restructuring Recommendations (fixable: {alt.is_fixable}):[/bold yellow]")
        for rec in alt.recommendations:
            console.print(f"  → [cyan]{rec.change}[/cyan]: {rec.description}")
            if rec.impact:
                console.print(f"    Impact: [dim]{rec.impact}[/dim]")

    console.print()


def print_portfolio_summary(results: Dict[str, pd.DataFrame], plan_name: str) -> None:
    """Print portfolio simulation results."""
    console.print()
    console.print(Panel(f"[bold white] Portfolio Simulation: {plan_name} [/bold white]", expand=False))

    summary_table = Table(title="Scenario Comparison (Month 60)", box=box.SIMPLE_HEAVY)
    summary_table.add_column("Scenario", style="cyan", min_width=16)
    summary_table.add_column("Active Deals", justify="right")
    summary_table.add_column("Portfolio EBITDA", justify="right")
    summary_table.add_column("Portfolio FCF", justify="right")
    summary_table.add_column("Total Product B", justify="right")
    summary_table.add_column("B% Equity", justify="right")
    summary_table.add_column("Flags", justify="left")

    for name, df in results.items():
        m60 = df[df["month"] == min(60, df["month"].max())].iloc[-1]
        b_pct = m60["product_b_pct_equity"]
        b_color = "green" if b_pct < 0.25 else ("yellow" if b_pct < 0.30 else "red")
        summary_table.add_row(
            name.title(),
            str(int(m60["active_deals"])),
            _fmt_dollar(m60["portfolio_ebitda"]),
            _fmt_dollar(m60["portfolio_fcf"]),
            _fmt_dollar(m60["total_product_b"]),
            Text(_fmt_pct(b_pct), style=b_color),
            str(m60["flags"])[:40] if m60["flags"] else "—",
        )

    console.print(summary_table)
    console.print()


def print_stack_test_summary(results) -> None:
    """Print StackTester results."""
    console.print()
    console.print(Panel("[bold white] Portfolio Stacking Risk Analysis [/bold white]", expand=False))

    for scenario_name, r in results.items():
        vc = _verdict_color(r.verdict)
        console.print(f"  [bold]{scenario_name.title()}[/bold]: ", end="")
        console.print(Text(r.verdict, style=vc), end="")
        console.print(f" — {r.summary}")

        if r.breach_months:
            console.print(f"    [red]Breach months: {r.breach_months[:10]}{'...' if len(r.breach_months) > 10 else ''}[/red]")
        if r.warning_months:
            console.print(f"    [yellow]Warning months: {r.warning_months[:10]}{'...' if len(r.warning_months) > 10 else ''}[/yellow]")

    console.print()


def print_templates_list(templates: dict) -> None:
    """Print available deal templates."""
    table = Table(title="Available Deal Templates", box=box.SIMPLE_HEAVY)
    table.add_column("Template ID", style="cyan", min_width=20)
    table.add_column("Company", style="white", min_width=30)
    table.add_column("EBITDA", justify="right")
    table.add_column("Multiple", justify="right")
    table.add_column("Leverage", justify="right")

    for key, d in templates.items():
        table.add_row(
            key,
            d.get("company_name", "—"),
            _fmt_dollar(d.get("ebitda", 0)),
            f"{d.get('purchase_multiple', 0):.1f}x",
            f"{d.get('leverage_multiple', 0):.1f}x",
        )
    console.print(table)
