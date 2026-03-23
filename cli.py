#!/usr/bin/env python3
"""
LSG Capital Stack Stress Testing Engine — CLI
Commands: deal, stress, portfolio, dashboard, templates
"""

import sys
import os
import json
from pathlib import Path
from typing import Optional

import click
import yaml
from rich.console import Console

console = Console()

# ── Helpers ──────────────────────────────────────────────────────────────────

def _load_deal_templates(yaml_path: str = "data/deal_inputs.yaml") -> dict:
    with open(yaml_path) as f:
        return yaml.safe_load(f)


def _load_scenarios(yaml_path: str = "data/scenarios.yaml") -> dict:
    with open(yaml_path) as f:
        return yaml.safe_load(f)


def _load_portfolio_plan(plan_name: str) -> dict:
    path = f"data/portfolio_plans/{plan_name}.yaml"
    if not os.path.exists(path):
        raise click.ClickException(f"Portfolio plan not found: {path}")
    with open(path) as f:
        return yaml.safe_load(f)


def _build_deal_from_cli(**kwargs) -> "DealModel":
    from models.deal import DealInputs, DealModel
    inputs = DealInputs(
        company_name=kwargs.get("company_name", "CLI Deal"),
        ebitda=kwargs["ebitda"],
        revenue=kwargs.get("revenue", kwargs["ebitda"] * 6),
        purchase_multiple=kwargs.get("multiple", 4.0),
        leverage_multiple=kwargs.get("leverage", 3.0),
        seller_equity_percent=kwargs.get("seller_equity", 0.0),
        senior_debt_rate=kwargs.get("senior_rate", 0.08),
        product_b_rate=kwargs.get("product_b_rate", 0.13),
        product_b_term=kwargs.get("product_b_term", 24),
        refi_month=kwargs.get("refi_month", 20),
        refi_max_leverage=kwargs.get("refi_leverage", 3.5),
    )
    return DealModel(inputs)


# ── CLI Group ─────────────────────────────────────────────────────────────────

@click.group()
@click.version_option("1.0.0", prog_name="LSG Stress Tester")
def cli():
    """LSG Capital Stack Stress Testing Engine."""
    pass


# ── deal command ──────────────────────────────────────────────────────────────

@cli.command()
@click.option("--ebitda", required=True, type=float, help="Annual EBITDA ($)")
@click.option("--multiple", default=4.0, type=float, help="Purchase multiple (default 4.0x)")
@click.option("--leverage", default=3.0, type=float, help="Senior debt leverage multiple (default 3.0x)")
@click.option("--seller-equity", default=0.0, type=float, help="Seller equity rollover %")
@click.option("--seller-note", default=0.0, type=float, help="Seller note amount ($)")
@click.option("--senior-rate", default=0.08, type=float, help="Senior debt rate (default 8%)")
@click.option("--product-b-rate", default=0.13, type=float, help="Product B rate (default 13%)")
@click.option("--refi-month", default=20, type=int, help="Refinance month (default 20)")
@click.option("--refi-leverage", default=3.5, type=float, help="Max refi leverage (default 3.5x)")
@click.option("--name", default="CLI Deal", help="Deal name")
@click.option("--output", default=None, help="Output directory for reports")
def deal(ebitda, multiple, leverage, seller_equity, seller_note, senior_rate,
         product_b_rate, refi_month, refi_leverage, name, output):
    """Quick deal analysis from command line parameters."""
    from models.deal import DealInputs, DealModel
    from analysis.stress_test import StressTester
    from output.reports import print_deal_summary

    inputs = DealInputs(
        company_name=name,
        ebitda=ebitda,
        revenue=ebitda * 6,
        purchase_multiple=multiple,
        leverage_multiple=leverage,
        seller_equity_percent=seller_equity,
        seller_note_amount=seller_note,
        senior_debt_rate=senior_rate,
        product_b_rate=product_b_rate,
        refi_month=refi_month,
        refi_max_leverage=refi_leverage,
    )
    deal_model = DealModel(inputs)

    console.print(f"\n[bold cyan]Running stress test for:[/bold cyan] {name}")
    console.print(f"  EBITDA: ${ebitda:,.0f} | Multiple: {multiple}x | Leverage: {leverage}x")
    console.print(f"  Purchase Price: ${deal_model.purchase_price:,.0f}")
    console.print(f"  Capital Stack: Senior ${deal_model.senior_debt:,.0f} | ProductB ${deal_model.product_b:,.0f} | ProductA ${deal_model.product_a:,.0f}\n")

    tester = StressTester()
    result = tester.run(deal_model)
    print_deal_summary(result)

    if output:
        _save_deal_outputs(result, output)


# ── stress command ────────────────────────────────────────────────────────────

@cli.command()
@click.option("--input", "input_path", default="data/deal_inputs.yaml", help="YAML input file")
@click.option("--deal", "deal_key", default=None, help="Deal template key (e.g. ellis_county_hh)")
@click.option("--output", default="reports/", help="Output directory")
@click.option("--excel/--no-excel", default=True, help="Generate Excel workbook")
@click.option("--all-deals/--single", default=False, help="Run all templates")
def stress(input_path, deal_key, output, excel, all_deals):
    """Full stress test from YAML deal template."""
    from models.deal import DealInputs, DealModel
    from analysis.stress_test import StressTester
    from output.reports import print_deal_summary

    templates = _load_deal_templates(input_path)

    if all_deals:
        keys = list(templates.keys())
    elif deal_key:
        if deal_key not in templates:
            raise click.ClickException(f"Deal '{deal_key}' not found. Available: {list(templates.keys())}")
        keys = [deal_key]
    else:
        keys = [list(templates.keys())[0]]
        console.print(f"[yellow]No --deal specified, using first template: {keys[0]}[/yellow]")

    tester = StressTester()

    for key in keys:
        console.print(f"\n[bold cyan]═══ Stress Test: {key} ═══[/bold cyan]")
        inputs = DealInputs.from_dict(templates[key])
        deal_model = DealModel(inputs)
        result = tester.run(deal_model)
        print_deal_summary(result)

        if excel:
            from output.excel import generate_stress_test_workbook
            out_path = f"{output}{key}_stress_test.xlsx"
            path = generate_stress_test_workbook(result, out_path)
            console.print(f"  [green]Excel saved:[/green] {path}")


# ── portfolio command ─────────────────────────────────────────────────────────

@cli.command()
@click.option("--plan", default="conservative", help="Portfolio plan (conservative/aggressive/big_deal_first)")
@click.option("--scenarios", default="all", help="Scenarios to run (all/base/stress/...)")
@click.option("--months", default=120, type=int, help="Simulation months (default 120)")
@click.option("--output", default="reports/", help="Output directory")
@click.option("--excel/--no-excel", default=True, help="Generate Excel workbook")
def portfolio(plan, scenarios, months, output, excel):
    """Portfolio simulation with stacking risk analysis."""
    from models.portfolio import PortfolioSimulator, PlannedDeal
    from analysis.stack_test import StackTester
    from output.reports import print_portfolio_summary, print_stack_test_summary

    plan_data = _load_portfolio_plan(plan)
    console.print(f"\n[bold cyan]Portfolio Plan:[/bold cyan] {plan_data.get('name', plan)}")
    console.print(f"  {plan_data.get('description', '')}")
    console.print(f"  Deals: {len(plan_data['deals'])} | Simulation: {months} months\n")

    sim = PortfolioSimulator.from_yaml(plan_data)

    if scenarios == "all":
        results = sim.run_all_scenarios()
    else:
        df = sim.run(months=months)
        results = {scenarios: df}

    print_portfolio_summary(results, plan_data.get("name", plan))

    # Stack test
    stack_tester = StackTester(sim)
    stack_results = stack_tester.run_all_scenarios() if scenarios == "all" else {
        scenarios: stack_tester.run_single_scenario(scenarios, list(results.values())[0])
    }
    print_stack_test_summary(stack_results)

    if excel:
        from output.excel import generate_portfolio_workbook
        out_path = f"{output}portfolio_{plan}_simulation.xlsx"
        path = generate_portfolio_workbook(results, plan_data.get("name", plan), out_path)
        console.print(f"  [green]Excel saved:[/green] {path}")


# ── dashboard command ─────────────────────────────────────────────────────────

@cli.command()
@click.option("--plan", default="conservative", help="Portfolio plan to visualize")
@click.option("--deal", "deal_key", default="ellis_county_hh", help="Deal template for single-deal charts")
@click.option("--output", default="dashboard/", help="Output directory")
def dashboard(plan, deal_key, output):
    """Generate self-contained React/Recharts dashboard HTML."""
    from models.deal import DealInputs, DealModel
    from models.portfolio import PortfolioSimulator
    from analysis.stress_test import StressTester

    console.print(f"\n[bold cyan]Generating dashboard...[/bold cyan]")

    # Load deal
    templates = _load_deal_templates()
    if deal_key not in templates:
        deal_key = list(templates.keys())[0]
    inputs = DealInputs.from_dict(templates[deal_key])
    deal_model = DealModel(inputs)

    tester = StressTester()
    result = tester.run(deal_model)

    # Load portfolio
    plan_data = _load_portfolio_plan(plan)
    sim = PortfolioSimulator.from_yaml(plan_data)
    portfolio_results = sim.run_all_scenarios()

    # Serialize to JSON for dashboard
    data = _serialize_dashboard_data(result, portfolio_results)

    out_dir = Path(output)
    out_dir.mkdir(parents=True, exist_ok=True)

    # Write data.js
    data_js_path = out_dir / "data.js"
    with open(data_js_path, "w") as f:
        f.write(f"const DASHBOARD_DATA = {json.dumps(data, indent=2, default=str)};\n")

    # Generate HTML
    html_path = out_dir / "index.html"
    _generate_dashboard_html(str(html_path))

    console.print(f"  [green]Dashboard data:[/green] {data_js_path}")
    console.print(f"  [green]Dashboard HTML:[/green] {html_path}")
    console.print(f"\n  Open in browser: [bold]open {html_path}[/bold]")


# ── templates command ─────────────────────────────────────────────────────────

@cli.command()
@click.option("--input", "input_path", default="data/deal_inputs.yaml", help="YAML templates file")
def templates(input_path):
    """List available deal templates."""
    from output.reports import print_templates_list
    tmpl = _load_deal_templates(input_path)
    print_templates_list(tmpl)


# ── Helper functions ──────────────────────────────────────────────────────────

def _save_deal_outputs(result, output_dir: str) -> None:
    from output.excel import generate_stress_test_workbook
    Path(output_dir).mkdir(parents=True, exist_ok=True)
    safe_name = result.deal_name.replace(" ", "_").lower()
    excel_path = f"{output_dir}{safe_name}_stress_test.xlsx"
    generate_stress_test_workbook(result, excel_path)
    console.print(f"  [green]Excel saved:[/green] {excel_path}")


def _serialize_dashboard_data(result, portfolio_results: dict) -> dict:
    """Convert results to JSON-serializable dict for dashboard."""
    cs = result.capital_stack

    # Capital stack
    capital_stack_data = [
        {"name": "Senior Debt", "value": round(cs["senior_debt"]), "pct": round(cs["senior_debt_pct"] * 100, 1)},
        {"name": "Seller Equity", "value": round(cs["seller_equity"]), "pct": round(cs["seller_equity_pct"] * 100, 1)},
        {"name": "Seller Note", "value": round(cs["seller_note"]), "pct": round(cs["seller_note_pct"] * 100, 1)},
        {"name": "Product B", "value": round(cs["product_b"]), "pct": round(cs["product_b_pct"] * 100, 1)},
        {"name": "Product A", "value": round(cs["product_a"]), "pct": round(cs["product_a_pct"] * 100, 1)},
    ]

    # FCF waterfall
    fcf_df = result.cash_flow_waterfall
    fcf_data = [
        {
            "month": int(row.month),
            "ebitda": round(row.ebitda_monthly),
            "senior_debt_service": round(row.senior_debt_service),
            "capex": round(row.maintenance_capex),
            "taxes": round(row.taxes),
            "lsg_fcf": round(row.lsg_fcf),
            "cumulative_fcf": round(row.cumulative_lsg_fcf),
        }
        for row in fcf_df.itertuples()
    ]

    # Scenarios
    scenarios_data = [
        {
            "name": name.title(),
            "growth_rate": round(s["growth_rate"] * 100, 1),
            "verdict": s["verdict"],
            "can_repay": s["refi_result"].can_repay,
            "surplus": round(s["refi_result"].surplus),
            "shortfall": round(s["refi_result"].shortfall),
            "fcf_36mo": round(s["fcf_summary"]["total_lsg_fcf_36mo"]),
        }
        for name, s in result.scenarios.items()
    ]

    # Sensitivity matrix (growth vs timing at default leverage)
    sens_df = result.sensitivity["summary"]
    leverages = sorted(sens_df["refi_leverage"].unique())
    mid_lev = leverages[len(leverages) // 2]
    sub = sens_df[sens_df["refi_leverage"] == mid_lev]
    sensitivity_data = [
        {
            "growth_rate": round(row.growth_rate * 100, 0),
            "refi_timing": int(row.refi_timing),
            "verdict": row.verdict,
            "surplus": round(row.surplus),
        }
        for row in sub.itertuples()
    ]

    # Portfolio data (monthly, base scenario only for dashboard)
    base_df = portfolio_results.get("base")
    portfolio_data = []
    if base_df is not None:
        for row in base_df.head(60).itertuples():
            portfolio_data.append({
                "month": int(row.month),
                "active_deals": int(row.active_deals),
                "portfolio_ebitda": round(row.portfolio_ebitda),
                "portfolio_fcf": round(row.portfolio_fcf),
                "total_product_b": round(row.total_product_b),
                "product_b_pct_equity": round(row.product_b_pct_equity * 100, 1),
                "intrinsic_value": round(row.intrinsic_value),
            })

    # Product B timeline
    from models.product_b import ProductBNote
    note = ProductBNote(
        principal=result.product_b,
        rate=0.13,
        term_months=24,
        issue_month=0,
    )
    equity_value = result.equity_value
    pb_timeline = [
        {
            "month": m,
            "balance": round(note.balance_at_month(m)),
            "pct_equity": round(note.balance_at_month(m) / equity_value * 100, 1) if equity_value > 0 else 0,
        }
        for m in range(0, 37)
    ]

    return {
        "deal_name": result.deal_name,
        "verdict": result.verdict,
        "dscr": round(result.dscr, 2),
        "annual_fcf": round(result.annual_fcf),
        "product_b_pct_equity": round(result.product_b_pct_equity * 100, 1),
        "equity_value": round(result.equity_value),
        "capital_stack": capital_stack_data,
        "fcf_waterfall": fcf_data,
        "scenarios": scenarios_data,
        "sensitivity": sensitivity_data,
        "portfolio": portfolio_data,
        "product_b_timeline": pb_timeline,
        "break_even": {
            "min_ebitda": round(result.break_even.min_ebitda_for_dscr),
            "min_growth_pct": round(result.break_even.min_growth_for_repay * 100, 1),
            "max_product_b": round(result.break_even.max_product_b_repayable),
            "max_leverage": round(result.break_even.max_leverage_for_dscr, 2),
        },
        "flags": result.flags,
    }


def _generate_dashboard_html(output_path: str) -> None:
    """Write the self-contained React dashboard HTML file."""
    html = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>LSG Capital Stack Stress Testing Dashboard</title>
  <script src="https://unpkg.com/react@18/umd/react.production.min.js"></script>
  <script src="https://unpkg.com/react-dom@18/umd/react-dom.production.min.js"></script>
  <script src="https://unpkg.com/recharts@2.10.3/umd/Recharts.js"></script>
  <script src="https://cdn.tailwindcss.com"></script>
  <script src="data.js"></script>
  <style>
    body { font-family: 'Inter', system-ui, sans-serif; background: #0f172a; color: #e2e8f0; }
    .card { background: #1e293b; border: 1px solid #334155; border-radius: 12px; padding: 20px; }
    .verdict-HARD_PASS { background: #14532d; color: #86efac; border: 1px solid #16a34a; }
    .verdict-CONDITIONAL { background: #78350f; color: #fcd34d; border: 1px solid #d97706; }
    .verdict-HARD_FAIL { background: #7f1d1d; color: #fca5a5; border: 1px solid #dc2626; }
    .metric-card { background: #1e293b; border: 1px solid #334155; border-radius: 8px; padding: 16px; text-align: center; }
  </style>
</head>
<body>
  <div id="root"></div>
  <script>
    const { useState, useEffect } = React;
    const {
      BarChart, Bar, LineChart, Line, AreaChart, Area,
      XAxis, YAxis, CartesianGrid, Tooltip, Legend, ResponsiveContainer,
      ReferenceLine, Cell, ScatterChart, Scatter
    } = Recharts;

    const D = DASHBOARD_DATA;
    const fmtDollar = v => '$' + Math.round(v).toLocaleString();
    const fmtPct = v => (typeof v === 'number' ? v.toFixed(1) : v) + '%';
    const fmtX = v => v.toFixed(2) + 'x';

    const COLORS = {
      senior_debt: '#1d4ed8', seller_equity: '#15803d', seller_note: '#7c3aed',
      product_b: '#dc2626', product_a: '#ea580c',
      HARD_PASS: '#4ade80', CONDITIONAL: '#fbbf24', HARD_FAIL: '#f87171',
      base: '#60a5fa', conservative: '#4ade80', stress: '#fbbf24', severe: '#f87171',
    };

    // ── Verdict Badge ──────────────────────────────────────────────────────────
    function VerdictBadge({ verdict }) {
      return React.createElement('span', {
        className: 'px-3 py-1 rounded-full text-sm font-bold verdict-' + verdict
      }, verdict.replace('_', ' '));
    }

    // ── Capital Stack Chart ────────────────────────────────────────────────────
    function CapitalStackChart() {
      const barColors = ['#1d4ed8', '#15803d', '#7c3aed', '#dc2626', '#ea580c'];
      return React.createElement('div', { className: 'card' },
        React.createElement('h3', { className: 'text-lg font-semibold mb-4 text-slate-200' }, 'Capital Stack'),
        React.createElement(ResponsiveContainer, { width: '100%', height: 300 },
          React.createElement(BarChart, { data: [{ name: D.deal_name, ...Object.fromEntries(D.capital_stack.map(c => [c.name, c.value])) }] },
            React.createElement(CartesianGrid, { strokeDasharray: '3 3', stroke: '#334155' }),
            React.createElement(XAxis, { dataKey: 'name', stroke: '#94a3b8' }),
            React.createElement(YAxis, { stroke: '#94a3b8', tickFormatter: v => '$' + (v/1e6).toFixed(1) + 'M' }),
            React.createElement(Tooltip, { formatter: (v, n) => [fmtDollar(v), n], contentStyle: { background: '#1e293b', border: '1px solid #334155' } }),
            React.createElement(Legend),
            ...D.capital_stack.map((c, i) =>
              React.createElement(Bar, { key: c.name, dataKey: c.name, stackId: 'a', fill: barColors[i], name: c.name })
            )
          )
        )
      );
    }

    // ── Product B Timeline ────────────────────────────────────────────────────
    function ProductBTimelineChart() {
      return React.createElement('div', { className: 'card' },
        React.createElement('h3', { className: 'text-lg font-semibold mb-4 text-slate-200' }, 'Product B Timeline'),
        React.createElement(ResponsiveContainer, { width: '100%', height: 300 },
          React.createElement(AreaChart, { data: D.product_b_timeline },
            React.createElement(CartesianGrid, { strokeDasharray: '3 3', stroke: '#334155' }),
            React.createElement(XAxis, { dataKey: 'month', stroke: '#94a3b8', label: { value: 'Month', position: 'insideBottom', offset: -5, fill: '#94a3b8' } }),
            React.createElement(YAxis, { stroke: '#94a3b8', tickFormatter: v => v + '%', domain: [0, 40] }),
            React.createElement(Tooltip, { formatter: (v) => [v.toFixed(1) + '%', 'Product B % Equity'], contentStyle: { background: '#1e293b', border: '1px solid #334155' } }),
            React.createElement(ReferenceLine, { y: 30, stroke: '#ef4444', strokeDasharray: '6 3', label: { value: '30% Cap', fill: '#ef4444', fontSize: 11 } }),
            React.createElement(ReferenceLine, { y: 25, stroke: '#f59e0b', strokeDasharray: '4 4', label: { value: '25% Warning', fill: '#f59e0b', fontSize: 11 } }),
            React.createElement(Area, { type: 'monotone', dataKey: 'pct_equity', stroke: '#dc2626', fill: 'rgba(220,38,38,0.2)', name: 'Product B %' })
          )
        )
      );
    }

    // ── FCF Waterfall ─────────────────────────────────────────────────────────
    function FCFWaterfallChart() {
      const data = D.fcf_waterfall.slice(0, 24);
      return React.createElement('div', { className: 'card' },
        React.createElement('h3', { className: 'text-lg font-semibold mb-4 text-slate-200' }, 'Monthly FCF Waterfall (24 Months)'),
        React.createElement(ResponsiveContainer, { width: '100%', height: 320 },
          React.createElement(BarChart, { data },
            React.createElement(CartesianGrid, { strokeDasharray: '3 3', stroke: '#334155' }),
            React.createElement(XAxis, { dataKey: 'month', stroke: '#94a3b8' }),
            React.createElement(YAxis, { stroke: '#94a3b8', tickFormatter: v => '$' + (v/1000).toFixed(0) + 'K' }),
            React.createElement(Tooltip, { formatter: (v, n) => [fmtDollar(v), n], contentStyle: { background: '#1e293b', border: '1px solid #334155' } }),
            React.createElement(Legend),
            React.createElement(Bar, { dataKey: 'ebitda', name: 'EBITDA', fill: '#3b82f6', stackId: 'a' }),
            React.createElement(Bar, { dataKey: 'senior_debt_service', name: 'Debt Service', fill: '#1d4ed8', stackId: 'b' }),
            React.createElement(Bar, { dataKey: 'capex', name: 'CapEx', fill: '#7c3aed', stackId: 'b' }),
            React.createElement(Bar, { dataKey: 'taxes', name: 'Taxes', fill: '#64748b', stackId: 'b' }),
            React.createElement(Line, { type: 'monotone', dataKey: 'lsg_fcf', name: 'LSG FCF', stroke: '#4ade80', strokeWidth: 2, dot: false })
          )
        )
      );
    }

    // ── Scenario Comparison ───────────────────────────────────────────────────
    function ScenarioChart() {
      const verdictColor = { HARD_PASS: '#4ade80', CONDITIONAL: '#fbbf24', HARD_FAIL: '#f87171' };
      return React.createElement('div', { className: 'card' },
        React.createElement('h3', { className: 'text-lg font-semibold mb-4 text-slate-200' }, 'Scenario Analysis'),
        React.createElement('div', { className: 'overflow-x-auto' },
          React.createElement('table', { className: 'w-full text-sm' },
            React.createElement('thead', null,
              React.createElement('tr', { className: 'border-b border-slate-700' },
                ['Scenario','Growth','Verdict','Repay?','Surplus/Shortfall','FCF 36mo'].map(h =>
                  React.createElement('th', { key: h, className: 'text-left py-2 pr-4 text-slate-400' }, h)
                )
              )
            ),
            React.createElement('tbody', null,
              D.scenarios.map(s =>
                React.createElement('tr', { key: s.name, className: 'border-b border-slate-800' },
                  React.createElement('td', { className: 'py-2 pr-4 font-medium' }, s.name),
                  React.createElement('td', { className: 'py-2 pr-4' }, fmtPct(s.growth_rate)),
                  React.createElement('td', { className: 'py-2 pr-4' },
                    React.createElement('span', { style: { color: verdictColor[s.verdict] } }, s.verdict.replace('_', ' '))
                  ),
                  React.createElement('td', { className: 'py-2 pr-4', style: { color: s.can_repay ? '#4ade80' : '#f87171' } }, s.can_repay ? '✓' : '✗'),
                  React.createElement('td', { className: 'py-2 pr-4', style: { color: s.can_repay ? '#4ade80' : '#f87171' } },
                    s.can_repay ? fmtDollar(s.surplus) : '-' + fmtDollar(s.shortfall)
                  ),
                  React.createElement('td', { className: 'py-2' }, fmtDollar(s.fcf_36mo))
                )
              )
            )
          )
        )
      );
    }

    // ── Portfolio Growth Chart ────────────────────────────────────────────────
    function PortfolioChart() {
      return React.createElement('div', { className: 'card' },
        React.createElement('h3', { className: 'text-lg font-semibold mb-4 text-slate-200' }, 'Portfolio Growth (Base Scenario)'),
        React.createElement(ResponsiveContainer, { width: '100%', height: 300 },
          React.createElement(LineChart, { data: D.portfolio },
            React.createElement(CartesianGrid, { strokeDasharray: '3 3', stroke: '#334155' }),
            React.createElement(XAxis, { dataKey: 'month', stroke: '#94a3b8' }),
            React.createElement(YAxis, { yAxisId: 'left', stroke: '#94a3b8', tickFormatter: v => '$' + (v/1e6).toFixed(1) + 'M' }),
            React.createElement(YAxis, { yAxisId: 'right', orientation: 'right', stroke: '#94a3b8', tickFormatter: v => v + '%' }),
            React.createElement(Tooltip, { formatter: (v, n) => n.includes('%') ? [v.toFixed(1)+'%', n] : [fmtDollar(v), n], contentStyle: { background: '#1e293b', border: '1px solid #334155' } }),
            React.createElement(Legend),
            React.createElement(Line, { yAxisId: 'left', type: 'monotone', dataKey: 'portfolio_ebitda', name: 'EBITDA', stroke: '#60a5fa', strokeWidth: 2, dot: false }),
            React.createElement(Line, { yAxisId: 'left', type: 'monotone', dataKey: 'portfolio_fcf', name: 'FCF', stroke: '#4ade80', strokeWidth: 2, dot: false }),
            React.createElement(Line, { yAxisId: 'right', type: 'monotone', dataKey: 'product_b_pct_equity', name: 'Product B %', stroke: '#dc2626', strokeWidth: 2, dot: false, strokeDasharray: '5 5' }),
            React.createElement(ReferenceLine, { yAxisId: 'right', y: 30, stroke: '#ef4444', strokeDasharray: '4 4' })
          )
        )
      );
    }

    // ── Sensitivity Heatmap ───────────────────────────────────────────────────
    function SensitivityHeatmap() {
      const growths = [...new Set(D.sensitivity.map(d => d.growth_rate))].sort((a,b)=>a-b);
      const timings = [...new Set(D.sensitivity.map(d => d.refi_timing))].sort((a,b)=>a-b);
      const map = {};
      D.sensitivity.forEach(d => { map[d.growth_rate + '_' + d.refi_timing] = d.verdict; });
      const cellColor = v => ({ HARD_PASS: '#14532d', CONDITIONAL: '#78350f', HARD_FAIL: '#7f1d1d' }[v] || '#1e293b');
      const cellText = v => ({ HARD_PASS: '#4ade80', CONDITIONAL: '#fbbf24', HARD_FAIL: '#f87171' }[v] || '#fff');
      return React.createElement('div', { className: 'card' },
        React.createElement('h3', { className: 'text-lg font-semibold mb-4 text-slate-200' }, 'Sensitivity: Growth vs Refi Timing'),
        React.createElement('div', { className: 'overflow-x-auto' },
          React.createElement('table', { className: 'text-xs' },
            React.createElement('thead', null,
              React.createElement('tr', null,
                React.createElement('th', { className: 'pr-3 text-slate-400 text-right' }, 'Growth \\ Timing'),
                ...timings.map(t => React.createElement('th', { key: t, className: 'px-3 py-1 text-slate-400' }, 'M' + t))
              )
            ),
            React.createElement('tbody', null,
              growths.map(g =>
                React.createElement('tr', { key: g },
                  React.createElement('td', { className: 'pr-3 text-right text-slate-400 font-mono' }, g + '%'),
                  ...timings.map(t => {
                    const v = map[g + '_' + t] || 'UNKNOWN';
                    const label = { HARD_PASS: 'PASS', CONDITIONAL: 'COND', HARD_FAIL: 'FAIL' }[v] || '?';
                    return React.createElement('td', {
                      key: t,
                      className: 'px-3 py-2 text-center font-bold rounded m-0.5',
                      style: { background: cellColor(v), color: cellText(v) }
                    }, label);
                  })
                )
              )
            )
          )
        )
      );
    }

    // ── Main Dashboard ────────────────────────────────────────────────────────
    function Dashboard() {
      const verdictBg = { HARD_PASS: '#14532d', CONDITIONAL: '#78350f', HARD_FAIL: '#7f1d1d' };
      return React.createElement('div', { className: 'min-h-screen p-6' },
        // Header
        React.createElement('div', { className: 'mb-8' },
          React.createElement('h1', { className: 'text-3xl font-bold text-white mb-1' },
            'LSG Capital Stack Stress Testing Dashboard'
          ),
          React.createElement('p', { className: 'text-slate-400' }, 'Deal: ' + D.deal_name)
        ),

        // Verdict + Key Metrics
        React.createElement('div', { className: 'grid grid-cols-2 md:grid-cols-5 gap-4 mb-6' },
          React.createElement('div', {
            className: 'metric-card col-span-2 md:col-span-1',
            style: { background: verdictBg[D.verdict] }
          },
            React.createElement('div', { className: 'text-xs text-slate-300 mb-1' }, 'VERDICT'),
            React.createElement('div', { className: 'text-xl font-bold' }, D.verdict.replace('_', ' '))
          ),
          React.createElement('div', { className: 'metric-card' },
            React.createElement('div', { className: 'text-xs text-slate-400 mb-1' }, 'DSCR'),
            React.createElement('div', { className: 'text-xl font-bold', style: { color: D.dscr >= 1.5 ? '#4ade80' : D.dscr >= 1.25 ? '#fbbf24' : '#f87171' } }, fmtX(D.dscr))
          ),
          React.createElement('div', { className: 'metric-card' },
            React.createElement('div', { className: 'text-xs text-slate-400 mb-1' }, 'Annual FCF'),
            React.createElement('div', { className: 'text-xl font-bold text-green-400' }, fmtDollar(D.annual_fcf))
          ),
          React.createElement('div', { className: 'metric-card' },
            React.createElement('div', { className: 'text-xs text-slate-400 mb-1' }, 'Product B % Equity'),
            React.createElement('div', { className: 'text-xl font-bold', style: { color: D.product_b_pct_equity < 25 ? '#4ade80' : D.product_b_pct_equity < 30 ? '#fbbf24' : '#f87171' } }, fmtPct(D.product_b_pct_equity))
          ),
          React.createElement('div', { className: 'metric-card' },
            React.createElement('div', { className: 'text-xs text-slate-400 mb-1' }, 'Equity Value'),
            React.createElement('div', { className: 'text-xl font-bold text-blue-400' }, fmtDollar(D.equity_value))
          )
        ),

        // Flags
        D.flags && D.flags.length > 0 && React.createElement('div', { className: 'card mb-6 border-red-800' },
          React.createElement('h3', { className: 'text-sm font-semibold text-red-400 mb-2' }, 'Flags'),
          React.createElement('ul', { className: 'space-y-1' },
            D.flags.map((f, i) => React.createElement('li', { key: i, className: 'text-sm text-red-300' }, '• ' + f))
          )
        ),

        // Row 1: Capital Stack + Product B Timeline
        React.createElement('div', { className: 'grid grid-cols-1 md:grid-cols-2 gap-6 mb-6' },
          React.createElement(CapitalStackChart),
          React.createElement(ProductBTimelineChart)
        ),

        // Row 2: FCF Waterfall + Scenario Table
        React.createElement('div', { className: 'grid grid-cols-1 md:grid-cols-2 gap-6 mb-6' },
          React.createElement(FCFWaterfallChart),
          React.createElement(ScenarioChart)
        ),

        // Row 3: Portfolio Growth
        React.createElement('div', { className: 'mb-6' },
          React.createElement(PortfolioChart)
        ),

        // Row 4: Sensitivity Heatmap + Break-Even
        React.createElement('div', { className: 'grid grid-cols-1 md:grid-cols-2 gap-6 mb-6' },
          React.createElement(SensitivityHeatmap),
          React.createElement('div', { className: 'card' },
            React.createElement('h3', { className: 'text-lg font-semibold mb-4 text-slate-200' }, 'Break-Even Analysis'),
            React.createElement('div', { className: 'space-y-3' },
              [
                ['Min EBITDA for DSCR ≥ 1.25', fmtDollar(D.break_even.min_ebitda)],
                ['Min Growth for B Repayment', fmtPct(D.break_even.min_growth_pct)],
                ['Max Product B Repayable', fmtDollar(D.break_even.max_product_b)],
                ['Max Leverage (DSCR ≥ 1.25)', fmtX(D.break_even.max_leverage)],
              ].map(([k, v]) =>
                React.createElement('div', { key: k, className: 'flex justify-between border-b border-slate-700 pb-2' },
                  React.createElement('span', { className: 'text-slate-400 text-sm' }, k),
                  React.createElement('span', { className: 'font-semibold text-white' }, v)
                )
              )
            )
          )
        ),

        // Footer
        React.createElement('div', { className: 'text-center text-slate-600 text-xs mt-8' },
          'LSG Capital Stack Stress Testing Engine • Generated ' + new Date().toLocaleDateString()
        )
      );
    }

    ReactDOM.createRoot(document.getElementById('root')).render(React.createElement(Dashboard));
  </script>
</body>
</html>"""

    with open(output_path, "w") as f:
        f.write(html)


if __name__ == "__main__":
    cli()
