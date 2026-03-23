"""SensitivityEngine: grid analysis and scenario generation."""

from typing import Dict, List, Tuple
import pandas as pd

from config import (
    SENSITIVITY_GROWTH_RATES, SENSITIVITY_REFI_LEVERAGES, SENSITIVITY_REFI_TIMINGS,
    DSCR_HARD_FAIL, DSCR_CONDITIONAL, PRODUCT_B_PCT_EQUITY_CAP,
    VERDICT_HARD_PASS, VERDICT_CONDITIONAL, VERDICT_HARD_FAIL,
)
from models.deal import DealModel
from models.refinance import RefiEngine


class SensitivityEngine:
    """Run multi-dimensional sensitivity analysis on a deal."""

    GROWTH_RATES = SENSITIVITY_GROWTH_RATES
    REFI_LEVERAGES = SENSITIVITY_REFI_LEVERAGES
    REFI_TIMINGS = SENSITIVITY_REFI_TIMINGS

    def __init__(self):
        self._refi_engine = RefiEngine()

    def _classify(self, can_repay: bool, dscr: float, product_b_pct_equity: float) -> str:
        """Classify a scenario as HARD_PASS, CONDITIONAL, or HARD_FAIL."""
        if dscr < DSCR_HARD_FAIL:
            return VERDICT_HARD_FAIL
        if not can_repay:
            return VERDICT_HARD_FAIL
        if dscr < DSCR_CONDITIONAL:
            return VERDICT_CONDITIONAL
        if product_b_pct_equity >= PRODUCT_B_PCT_EQUITY_CAP:
            return VERDICT_CONDITIONAL
        return VERDICT_HARD_PASS

    def run_matrix(self, deal: DealModel) -> Dict:
        """
        3D sensitivity grid over growth_rate x refi_leverage x refi_timing.

        Returns a dict with:
        - grid: {growth_rate: {refi_leverage: {refi_timing: result_dict}}}
        - summary: DataFrame with all combinations flattened
        - pass_rate: fraction of scenarios that PASS (HARD_PASS or CONDITIONAL)
        """
        dscr = deal.compute_dscr()
        prod_b_pct = deal.product_b_as_pct_equity()

        results = []
        grid: Dict = {}

        for g in self.GROWTH_RATES:
            grid[g] = {}
            for lev in self.REFI_LEVERAGES:
                grid[g][lev] = {}
                for timing in self.REFI_TIMINGS:
                    accumulated_fcf = self._refi_engine.compute_accumulated_fcf(
                        deal, timing, g
                    )
                    refi_result = self._refi_engine.compute_refi(
                        deal=deal,
                        refi_month=timing,
                        growth_rate=g,
                        refi_leverage=lev,
                        accumulated_fcf=accumulated_fcf,
                    )
                    verdict = self._classify(refi_result.can_repay, dscr, prod_b_pct)
                    cell = {
                        "growth_rate": g,
                        "refi_leverage": lev,
                        "refi_timing": timing,
                        "verdict": verdict,
                        "can_repay": refi_result.can_repay,
                        "dscr": dscr,
                        "product_b_balance": refi_result.product_b_balance,
                        "total_capacity": refi_result.total_repayment_capacity,
                        "surplus": refi_result.surplus,
                        "shortfall": refi_result.shortfall,
                        "incremental_proceeds": refi_result.incremental_proceeds,
                        "accumulated_fcf": accumulated_fcf,
                    }
                    grid[g][lev][timing] = cell
                    results.append(cell)

        df = pd.DataFrame(results)
        total = len(df)
        passing = (df["verdict"].isin([VERDICT_HARD_PASS, VERDICT_CONDITIONAL])).sum()

        return {
            "grid": grid,
            "summary": df,
            "pass_rate": passing / total if total > 0 else 0.0,
            "hard_pass_rate": (df["verdict"] == VERDICT_HARD_PASS).sum() / total if total > 0 else 0.0,
        }

    def run_scenarios(self, deal: DealModel) -> Dict:
        """
        Run four named scenarios: base, conservative, bear, stress, severe.

        Returns a dict of {scenario_name: refi_result + verdict}
        """
        scenarios = {
            "base": deal.inputs.base_growth,
            "conservative": 0.05,
            "bear": deal.inputs.bear_growth,
            "stress": deal.inputs.stress_growth,
            "severe": deal.inputs.severe_stress,
        }

        results = {}
        dscr = deal.compute_dscr()
        prod_b_pct = deal.product_b_as_pct_equity()

        for name, growth in scenarios.items():
            refi_result = self._refi_engine.compute_refi_full(
                deal=deal,
                growth_rate=growth,
            )
            verdict = self._classify(refi_result.can_repay, dscr, prod_b_pct)
            fcf_df = deal.compute_monthly_fcf(months=36, growth_rate=growth)
            results[name] = {
                "growth_rate": growth,
                "verdict": verdict,
                "refi_result": refi_result,
                "fcf_summary": {
                    "total_lsg_fcf_36mo": fcf_df["lsg_fcf"].sum(),
                    "avg_monthly_fcf": fcf_df["lsg_fcf"].mean(),
                    "min_monthly_fcf": fcf_df["lsg_fcf"].min(),
                    "monthly_fcf": fcf_df["lsg_fcf"].tolist(),
                },
            }

        return results
