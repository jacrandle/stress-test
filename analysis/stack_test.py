"""StackTester: portfolio stacking risk analysis at every month."""

from dataclasses import dataclass
from typing import Dict, List

import pandas as pd

from models.portfolio import PortfolioSimulator, PlannedDeal
from config import PRODUCT_B_PCT_EQUITY_CAP, VERDICT_HARD_PASS, VERDICT_CONDITIONAL, VERDICT_HARD_FAIL


@dataclass
class StackRiskEvent:
    month: int
    product_b_pct_equity: float
    total_product_b: float
    total_equity_value: float
    severity: str  # SAFE / WARNING / BREACH
    details: str


@dataclass
class StackTestResult:
    scenario_name: str
    max_product_b_pct: float
    breach_months: List[int]
    warning_months: List[int]
    risk_events: List[StackRiskEvent]
    monthly_data: pd.DataFrame
    verdict: str
    summary: str


class StackTester:
    """
    Tests portfolio Product B stacking risk across scenarios.
    Flags months where Product B exceeds 25% (warning) or 30% (breach) of equity.
    """

    WARNING_THRESHOLD = 0.25
    BREACH_THRESHOLD = PRODUCT_B_PCT_EQUITY_CAP

    def __init__(self, simulator: PortfolioSimulator):
        self.simulator = simulator

    def run_single_scenario(self, scenario_name: str, monthly_data: pd.DataFrame) -> StackTestResult:
        """Analyze stacking risk from a pre-computed monthly portfolio DataFrame."""
        risk_events = []
        breach_months = []
        warning_months = []

        for _, row in monthly_data.iterrows():
            pct = row["product_b_pct_equity"]
            m = int(row["month"])
            total_b = row["total_product_b"]
            total_eq = row["total_equity_value"]

            if pct >= self.BREACH_THRESHOLD:
                severity = "BREACH"
                breach_months.append(m)
                risk_events.append(StackRiskEvent(
                    month=m,
                    product_b_pct_equity=pct,
                    total_product_b=total_b,
                    total_equity_value=total_eq,
                    severity=severity,
                    details=f"Product B {pct:.1%} exceeds 30% cap (${total_b:,.0f} / ${total_eq:,.0f})",
                ))
            elif pct >= self.WARNING_THRESHOLD:
                severity = "WARNING"
                warning_months.append(m)
                risk_events.append(StackRiskEvent(
                    month=m,
                    product_b_pct_equity=pct,
                    total_product_b=total_b,
                    total_equity_value=total_eq,
                    severity=severity,
                    details=f"Product B {pct:.1%} in warning zone (25–30% of equity)",
                ))

        max_pct = monthly_data["product_b_pct_equity"].max() if len(monthly_data) > 0 else 0.0

        if breach_months:
            verdict = VERDICT_HARD_FAIL
            summary = f"{len(breach_months)} months in breach (>{self.BREACH_THRESHOLD:.0%}), max {max_pct:.1%}"
        elif warning_months:
            verdict = VERDICT_CONDITIONAL
            summary = f"{len(warning_months)} months in warning zone (25–30%), max {max_pct:.1%}"
        else:
            verdict = VERDICT_HARD_PASS
            summary = f"Product B safely below 25% throughout. Max: {max_pct:.1%}"

        return StackTestResult(
            scenario_name=scenario_name,
            max_product_b_pct=max_pct,
            breach_months=breach_months,
            warning_months=warning_months,
            risk_events=risk_events,
            monthly_data=monthly_data,
            verdict=verdict,
            summary=summary,
        )

    def run_all_scenarios(self) -> Dict[str, StackTestResult]:
        """Run stacking risk analysis across all scenarios."""
        all_data = self.simulator.run_all_scenarios()
        results = {}
        for scenario_name, df in all_data.items():
            results[scenario_name] = self.run_single_scenario(scenario_name, df)
        return results

    def run_base(self) -> StackTestResult:
        """Run stacking risk analysis on base scenario only."""
        df = self.simulator.run()
        return self.run_single_scenario("base", df)

    def summary_table(self, results: Dict[str, StackTestResult]) -> pd.DataFrame:
        """Produce a summary comparison table across scenarios."""
        rows = []
        for name, r in results.items():
            rows.append({
                "scenario": name,
                "verdict": r.verdict,
                "max_product_b_pct": f"{r.max_product_b_pct:.1%}",
                "breach_months": len(r.breach_months),
                "warning_months": len(r.warning_months),
                "summary": r.summary,
            })
        return pd.DataFrame(rows)
