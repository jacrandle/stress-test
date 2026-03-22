"""StressTester: run all scenarios on one deal, produce pass/fail verdict."""

from dataclasses import dataclass, field
from typing import Dict, List, Optional

from models.deal import DealModel
from models.refinance import RefiEngine
from models.sensitivity import SensitivityEngine
from analysis.break_even import BreakEvenAnalyzer, BreakEvenResult
from analysis.alternative import AlternativeStructure, AlternativeResult
from config import (
    DSCR_HARD_FAIL, DSCR_CONDITIONAL, PRODUCT_B_PCT_EQUITY_CAP,
    PRODUCT_B_PCT_EQUITY_CONDITIONAL, DEFAULT_PRODUCT_B_MAX_AMOUNT,
    VERDICT_HARD_PASS, VERDICT_CONDITIONAL, VERDICT_HARD_FAIL,
)


@dataclass
class StressTestResult:
    deal_name: str
    verdict: str
    flags: List[str]

    # Core metrics
    dscr: float
    annual_fcf: float
    purchase_price: float
    senior_debt: float
    product_b: float
    product_a: float
    seller_equity: float
    seller_note: float
    product_b_pct_equity: float
    equity_value: float

    # Capital stack
    capital_stack: dict

    # Scenario results
    scenarios: Dict  # {scenario_name: {verdict, refi_result, fcf_summary}}

    # Sensitivity matrix
    sensitivity: Dict  # output of SensitivityEngine.run_matrix()

    # Monthly FCF waterfall (36 months, base case)
    cash_flow_waterfall: object  # pd.DataFrame

    # Break-even analysis
    break_even: BreakEvenResult

    # Alternatives (only populated when HARD_FAIL or CONDITIONAL)
    alternatives: Optional[AlternativeResult] = None


class StressTester:
    """
    Runs a comprehensive stress test on a single deal.
    Produces a StressTestResult with verdict, flags, and all supporting data.
    """

    def __init__(self):
        self._refi_engine = RefiEngine()
        self._sensitivity = SensitivityEngine()
        self._break_even = BreakEvenAnalyzer()
        self._alternative = AlternativeStructure()

    def run(self, deal: DealModel) -> StressTestResult:
        flags: List[str] = []

        # ── Core metrics ─────────────────────────────────────────────────────
        dscr = deal.compute_dscr()
        annual_fcf = deal.compute_annual_fcf()
        capital_stack = deal.compute_capital_stack()
        prod_b_pct = deal.product_b_as_pct_equity()

        # ── HARD_FAIL checks ─────────────────────────────────────────────────
        if dscr < DSCR_HARD_FAIL:
            flags.append(f"DSCR_FAIL: {dscr:.2f}x < {DSCR_HARD_FAIL}x required")
        if annual_fcf <= 0:
            flags.append(f"NEGATIVE_FCF: ${annual_fcf:,.0f}")
        if deal.product_b > DEFAULT_PRODUCT_B_MAX_AMOUNT:
            flags.append(f"PRODUCT_B_OVERSIZED: ${deal.product_b:,.0f} > ${DEFAULT_PRODUCT_B_MAX_AMOUNT:,.0f} cap")

        # ── Scenarios ────────────────────────────────────────────────────────
        scenarios = self._sensitivity.run_scenarios(deal)

        # Check base case repayment
        base_refi = scenarios["base"]["refi_result"]
        if not base_refi.can_repay:
            flags.append(f"BASE_REFI_FAIL: shortfall ${base_refi.shortfall:,.0f}")

        # ── CONDITIONAL checks ───────────────────────────────────────────────
        bear_refi = scenarios["bear"]["refi_result"]
        if base_refi.can_repay and not bear_refi.can_repay:
            flags.append("CONDITIONAL_BEAR: repayable in base but not zero-growth")

        if DSCR_HARD_FAIL <= dscr < DSCR_CONDITIONAL:
            flags.append(f"DSCR_CONDITIONAL: {dscr:.2f}x (1.25–1.50 range)")

        if PRODUCT_B_PCT_EQUITY_CONDITIONAL <= prod_b_pct < PRODUCT_B_PCT_EQUITY_CAP:
            flags.append(f"PROD_B_PCT_CONDITIONAL: {prod_b_pct:.1%} (25–30% range)")

        if prod_b_pct >= PRODUCT_B_PCT_EQUITY_CAP:
            flags.append(f"PROD_B_PCT_FAIL: {prod_b_pct:.1%} >= {PRODUCT_B_PCT_EQUITY_CAP:.0%} cap")

        # ── Sensitivity matrix ───────────────────────────────────────────────
        sensitivity = self._sensitivity.run_matrix(deal)

        # ── FCF waterfall (36 months, base case) ────────────────────────────
        fcf_waterfall = deal.compute_monthly_fcf(months=36, growth_rate=deal.inputs.base_growth)

        # ── Break-even analysis ──────────────────────────────────────────────
        break_even = self._break_even.analyze(deal)
        flags.extend(break_even.notes)

        # ── Final verdict ────────────────────────────────────────────────────
        verdict = self._determine_verdict(flags, dscr, prod_b_pct, base_refi.can_repay)

        # ── Alternatives (if failing or conditional) ─────────────────────────
        alternatives = None
        if verdict in (VERDICT_HARD_FAIL, VERDICT_CONDITIONAL):
            alternatives = self._alternative.recommend(deal, verdict)

        return StressTestResult(
            deal_name=deal.inputs.company_name,
            verdict=verdict,
            flags=flags,
            dscr=dscr,
            annual_fcf=annual_fcf,
            purchase_price=deal.purchase_price,
            senior_debt=deal.senior_debt,
            product_b=deal.product_b,
            product_a=deal.product_a,
            seller_equity=deal.seller_equity,
            seller_note=deal.seller_note,
            product_b_pct_equity=prod_b_pct,
            equity_value=deal.equity_value(),
            capital_stack=capital_stack,
            scenarios=scenarios,
            sensitivity=sensitivity,
            cash_flow_waterfall=fcf_waterfall,
            break_even=break_even,
            alternatives=alternatives,
        )

    def _determine_verdict(
        self, flags: List[str], dscr: float, prod_b_pct: float, base_can_repay: bool
    ) -> str:
        hard_fail_triggers = [
            dscr < DSCR_HARD_FAIL,
            not base_can_repay,
            any("NEGATIVE_FCF" in f for f in flags),
            any("PRODUCT_B_OVERSIZED" in f for f in flags),
            prod_b_pct >= PRODUCT_B_PCT_EQUITY_CAP,
        ]
        if any(hard_fail_triggers):
            return VERDICT_HARD_FAIL

        conditional_triggers = [
            any("CONDITIONAL_BEAR" in f for f in flags),
            DSCR_HARD_FAIL <= dscr < DSCR_CONDITIONAL,
            PRODUCT_B_PCT_EQUITY_CONDITIONAL <= prod_b_pct < PRODUCT_B_PCT_EQUITY_CAP,
        ]
        if any(conditional_triggers):
            return VERDICT_CONDITIONAL

        return VERDICT_HARD_PASS

    def verdict(self, result: StressTestResult) -> str:
        return result.verdict
