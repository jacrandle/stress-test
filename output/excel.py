"""Excel workbook generator using openpyxl."""

from pathlib import Path
from typing import Dict, Optional
import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import (
    Font, PatternFill, Alignment, Border, Side, numbers
)
from openpyxl.utils import get_column_letter
from openpyxl.chart import BarChart, LineChart, Reference
from openpyxl.chart.series import DataPoint

from config import VERDICT_HARD_PASS, VERDICT_CONDITIONAL, VERDICT_HARD_FAIL


# ── Color constants ──────────────────────────────────────────────────────────
COLOR_PASS = "FF4CAF50"       # Green
COLOR_CONDITIONAL = "FFFFC107"  # Amber
COLOR_FAIL = "FFF44336"       # Red
COLOR_HEADER = "FF1565C0"     # Dark blue
COLOR_HEADER_FONT = "FFFFFFFF"
COLOR_LIGHT_BLUE = "FFE3F2FD"
COLOR_ALT_ROW = "FFF5F5F5"


def _verdict_fill(verdict: str) -> PatternFill:
    color = {
        VERDICT_HARD_PASS: COLOR_PASS,
        VERDICT_CONDITIONAL: COLOR_CONDITIONAL,
        VERDICT_HARD_FAIL: COLOR_FAIL,
    }.get(verdict, "FFFFFFFF")
    return PatternFill("solid", fgColor=color)


def _header_style(cell, bold=True):
    cell.font = Font(bold=bold, color=COLOR_HEADER_FONT, size=11)
    cell.fill = PatternFill("solid", fgColor=COLOR_HEADER)
    cell.alignment = Alignment(horizontal="center", vertical="center")


def _auto_width(ws, min_width=10, max_width=40):
    for col in ws.columns:
        length = max(
            len(str(cell.value or "")) for cell in col
        )
        col_letter = get_column_letter(col[0].column)
        ws.column_dimensions[col_letter].width = max(min_width, min(max_width, length + 2))


def generate_stress_test_workbook(result, output_path: str) -> str:
    """Generate a full Excel workbook from a StressTestResult."""
    wb = Workbook()
    wb.remove(wb.active)  # Remove default sheet

    _add_summary_sheet(wb, result)
    _add_capital_stack_sheet(wb, result)
    _add_fcf_waterfall_sheet(wb, result)
    _add_scenario_sheet(wb, result)
    _add_sensitivity_sheet(wb, result)
    _add_break_even_sheet(wb, result)

    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(str(path))
    return str(path)


def _add_summary_sheet(wb: Workbook, result) -> None:
    ws = wb.create_sheet("Summary")

    # Title
    ws.merge_cells("A1:F1")
    ws["A1"] = f"LSG Capital Stack Stress Test — {result.deal_name}"
    ws["A1"].font = Font(bold=True, size=14)
    ws["A1"].alignment = Alignment(horizontal="center")

    # Verdict
    ws.merge_cells("A2:F2")
    ws["A2"] = f"Verdict: {result.verdict}"
    ws["A2"].fill = _verdict_fill(result.verdict)
    ws["A2"].font = Font(bold=True, size=12)
    ws["A2"].alignment = Alignment(horizontal="center")

    # Core metrics
    headers = ["Metric", "Value"]
    for col, h in enumerate(headers, 1):
        _header_style(ws.cell(4, col))
        ws.cell(4, col).value = h

    metrics = [
        ("DSCR", f"{result.dscr:.2f}x"),
        ("Annual FCF (Base)", f"${result.annual_fcf:,.0f}"),
        ("Purchase Price", f"${result.purchase_price:,.0f}"),
        ("Senior Debt", f"${result.senior_debt:,.0f}"),
        ("Product B", f"${result.product_b:,.0f}"),
        ("Product A", f"${result.product_a:,.0f}"),
        ("Seller Equity", f"${result.seller_equity:,.0f}"),
        ("Product B % Equity", f"{result.product_b_pct_equity:.1%}"),
        ("Equity Value", f"${result.equity_value:,.0f}"),
    ]
    for i, (k, v) in enumerate(metrics, 5):
        ws.cell(i, 1).value = k
        ws.cell(i, 2).value = v
        if i % 2 == 0:
            for col in [1, 2]:
                ws.cell(i, col).fill = PatternFill("solid", fgColor=COLOR_ALT_ROW)

    # Flags
    if result.flags:
        row = 5 + len(metrics) + 1
        ws.cell(row, 1).value = "Flags"
        ws.cell(row, 1).font = Font(bold=True, color="FFF44336")
        for j, flag in enumerate(result.flags, row + 1):
            ws.cell(j, 1).value = f"• {flag}"
            ws.cell(j, 1).font = Font(color="FFF44336")

    _auto_width(ws)


def _add_capital_stack_sheet(wb: Workbook, result) -> None:
    ws = wb.create_sheet("Capital Stack")
    cs = result.capital_stack

    headers = ["Component", "Amount ($)", "% of Total"]
    for col, h in enumerate(headers, 1):
        _header_style(ws.cell(1, col))
        ws.cell(1, col).value = h

    rows = [
        ("Purchase Price", cs["purchase_price"], 1.0),
        ("Senior Debt", cs["senior_debt"], cs["senior_debt_pct"]),
        ("Seller Equity", cs["seller_equity"], cs["seller_equity_pct"]),
        ("Seller Note", cs["seller_note"], cs["seller_note_pct"]),
        ("Product B", cs["product_b"], cs["product_b_pct"]),
        ("Product A", cs["product_a"], cs["product_a_pct"]),
    ]
    for i, (name, amt, pct) in enumerate(rows, 2):
        ws.cell(i, 1).value = name
        ws.cell(i, 2).value = amt
        ws.cell(i, 2).number_format = "#,##0"
        ws.cell(i, 3).value = pct
        ws.cell(i, 3).number_format = "0.0%"

    _auto_width(ws)


def _add_fcf_waterfall_sheet(wb: Workbook, result) -> None:
    ws = wb.create_sheet("FCF Waterfall")
    df: pd.DataFrame = result.cash_flow_waterfall

    headers = list(df.columns)
    for col, h in enumerate(headers, 1):
        _header_style(ws.cell(1, col))
        ws.cell(1, col).value = h

    for i, row in enumerate(df.itertuples(index=False), 2):
        for j, val in enumerate(row, 1):
            cell = ws.cell(i, j)
            cell.value = val
            if isinstance(val, float):
                cell.number_format = "#,##0"
        if i % 2 == 0:
            for j in range(1, len(headers) + 1):
                ws.cell(i, j).fill = PatternFill("solid", fgColor=COLOR_ALT_ROW)

    _auto_width(ws)


def _add_scenario_sheet(wb: Workbook, result) -> None:
    ws = wb.create_sheet("Scenarios")

    headers = ["Scenario", "Growth Rate", "Verdict", "Can Repay?", "Surplus/Shortfall", "FCF 36mo"]
    for col, h in enumerate(headers, 1):
        _header_style(ws.cell(1, col))
        ws.cell(1, col).value = h

    for i, (name, s) in enumerate(result.scenarios.items(), 2):
        r = s["refi_result"]
        ws.cell(i, 1).value = name.title()
        ws.cell(i, 2).value = s["growth_rate"]
        ws.cell(i, 2).number_format = "0.0%"
        ws.cell(i, 3).value = s["verdict"]
        ws.cell(i, 3).fill = _verdict_fill(s["verdict"])
        ws.cell(i, 4).value = "Yes" if r.can_repay else "No"
        ws.cell(i, 5).value = r.surplus if r.can_repay else -r.shortfall
        ws.cell(i, 5).number_format = "#,##0"
        ws.cell(i, 6).value = s["fcf_summary"]["total_lsg_fcf_36mo"]
        ws.cell(i, 6).number_format = "#,##0"

    _auto_width(ws)


def _add_sensitivity_sheet(wb: Workbook, result) -> None:
    ws = wb.create_sheet("Sensitivity")
    df: pd.DataFrame = result.sensitivity["summary"]

    headers = ["Growth Rate", "Refi Leverage", "Refi Timing", "Verdict", "Can Repay?", "Surplus", "DSCR"]
    for col, h in enumerate(headers, 1):
        _header_style(ws.cell(1, col))
        ws.cell(1, col).value = h

    for i, row in enumerate(df.itertuples(index=False), 2):
        ws.cell(i, 1).value = row.growth_rate
        ws.cell(i, 1).number_format = "0.0%"
        ws.cell(i, 2).value = row.refi_leverage
        ws.cell(i, 2).number_format = "0.0"
        ws.cell(i, 3).value = row.refi_timing
        ws.cell(i, 4).value = row.verdict
        ws.cell(i, 4).fill = _verdict_fill(row.verdict)
        ws.cell(i, 5).value = "Yes" if row.can_repay else "No"
        ws.cell(i, 6).value = row.surplus
        ws.cell(i, 6).number_format = "#,##0"
        ws.cell(i, 7).value = row.dscr
        ws.cell(i, 7).number_format = "0.00"

    _auto_width(ws)


def _add_break_even_sheet(wb: Workbook, result) -> None:
    ws = wb.create_sheet("Break-Even")
    be = result.break_even

    headers = ["Parameter", "Break-Even Value"]
    for col, h in enumerate(headers, 1):
        _header_style(ws.cell(1, col))
        ws.cell(1, col).value = h

    rows = [
        ("Min EBITDA for DSCR ≥ 1.25", f"${be.min_ebitda_for_dscr:,.0f}"),
        ("Min Growth for Product B Repayment", f"{be.min_growth_for_repay:.1%}"),
        ("Max Product B Repayable (Base Growth)", f"${be.max_product_b_repayable:,.0f}"),
        ("Max Leverage for DSCR ≥ 1.25", f"{be.max_leverage_for_dscr:.2f}x"),
    ]
    for i, (k, v) in enumerate(rows, 2):
        ws.cell(i, 1).value = k
        ws.cell(i, 2).value = v

    if be.notes:
        ws.cell(len(rows) + 3, 1).value = "Notes:"
        ws.cell(len(rows) + 3, 1).font = Font(bold=True)
        for j, note in enumerate(be.notes, len(rows) + 4):
            ws.cell(j, 1).value = f"• {note}"

    _auto_width(ws)


def generate_portfolio_workbook(
    results: Dict[str, pd.DataFrame], plan_name: str, output_path: str
) -> str:
    """Generate Excel workbook for portfolio simulation results."""
    wb = Workbook()
    wb.remove(wb.active)

    # Summary sheet
    ws_sum = wb.create_sheet("Summary")
    ws_sum["A1"] = f"Portfolio Simulation: {plan_name}"
    ws_sum["A1"].font = Font(bold=True, size=14)

    headers = ["Scenario", "Max Deals", "Peak EBITDA", "Peak FCF", "Max Product B %", "Max Product B $"]
    for col, h in enumerate(headers, 1):
        _header_style(ws_sum.cell(3, col))
        ws_sum.cell(3, col).value = h

    for i, (name, df) in enumerate(results.items(), 4):
        ws_sum.cell(i, 1).value = name.title()
        ws_sum.cell(i, 2).value = int(df["active_deals"].max())
        ws_sum.cell(i, 3).value = df["portfolio_ebitda"].max()
        ws_sum.cell(i, 3).number_format = "#,##0"
        ws_sum.cell(i, 4).value = df["portfolio_fcf"].max()
        ws_sum.cell(i, 4).number_format = "#,##0"
        max_pct = df["product_b_pct_equity"].max()
        ws_sum.cell(i, 5).value = max_pct
        ws_sum.cell(i, 5).number_format = "0.0%"
        fill_color = COLOR_PASS if max_pct < 0.25 else (COLOR_CONDITIONAL if max_pct < 0.30 else COLOR_FAIL)
        ws_sum.cell(i, 5).fill = PatternFill("solid", fgColor=fill_color)
        ws_sum.cell(i, 6).value = df["total_product_b"].max()
        ws_sum.cell(i, 6).number_format = "#,##0"

    _auto_width(ws_sum)

    # Per-scenario sheets
    for name, df in results.items():
        ws = wb.create_sheet(name.title()[:31])
        headers = list(df.columns)
        for col, h in enumerate(headers, 1):
            _header_style(ws.cell(1, col))
            ws.cell(1, col).value = h
        for i, row in enumerate(df.itertuples(index=False), 2):
            for j, val in enumerate(row, 1):
                cell = ws.cell(i, j)
                cell.value = val
                if isinstance(val, float) and "pct" not in headers[j - 1]:
                    cell.number_format = "#,##0"
                elif isinstance(val, float):
                    cell.number_format = "0.0%"
        _auto_width(ws)

    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(str(path))
    return str(path)
