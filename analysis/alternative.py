"""AlternativeStructure: recommend restructuring changes when a deal fails."""

from dataclasses import dataclass
from typing import List, Optional

from models.deal import DealInputs, DealModel
from models.refinance import RefiEngine
from config import DSCR_HARD_FAIL, DSCR_CONDITIONAL, PRODUCT_B_PCT_EQUITY_CAP


@dataclass
class Recommendation:
    change: str
    description: str
    new_value: Optional[float] = None
    delta: Optional[float] = None
    impact: str = ""


@dataclass
class AlternativeResult:
    original_verdict: str
    recommendations: List[Recommendation]
    restructured_deal: Optional[DealInputs] = None
    restructured_verdict: Optional[str] = None
    is_fixable: bool = False


class AlternativeStructure:
    """
    When a deal fails, recommend concrete structural changes to make it pass.
    Suggestions: reduce Product B, increase seller equity, reduce purchase price,
    increase refi leverage, reduce seller note, or wait for higher EBITDA.
    """

    def __init__(self):
        self._refi_engine = RefiEngine()

    def recommend(self, deal: DealModel, original_verdict: str) -> AlternativeResult:
        recommendations: List[Recommendation] = []
        inputs = deal.inputs
        dscr = deal.compute_dscr()
        prod_b_pct = deal.product_b_as_pct_equity()

        # DSCR fix: reduce leverage
        if dscr < DSCR_HARD_FAIL:
            import dataclasses
            lo, hi = 0.5, inputs.leverage_multiple
            for _ in range(50):
                mid = (lo + hi) / 2
                d = dataclasses.asdict(inputs)
                d["leverage_multiple"] = mid
                d["senior_debt_amount"] = None
                test = DealModel(DealInputs(**d))
                if test.compute_dscr() >= DSCR_CONDITIONAL:
                    hi = mid
                else:
                    lo = mid
                if hi - lo < 0.05:
                    break
            fix_lev = hi
            recommendations.append(Recommendation(
                change="Reduce Leverage Multiple",
                description=f"Reduce leverage from {inputs.leverage_multiple:.2f}x to {fix_lev:.2f}x",
                new_value=fix_lev,
                delta=fix_lev - inputs.leverage_multiple,
                impact=f"DSCR improves from {dscr:.2f}x to ≥{DSCR_CONDITIONAL:.2f}x",
            ))

        # Product B > 30% equity: reduce it or increase equity
        if prod_b_pct >= PRODUCT_B_PCT_EQUITY_CAP:
            target_b = deal.equity_value() * 0.25
            delta = target_b - deal.product_b
            recommendations.append(Recommendation(
                change="Reduce Product B Amount",
                description=f"Reduce Product B from ${deal.product_b:,.0f} to ${target_b:,.0f}",
                new_value=target_b,
                delta=delta,
                impact=f"Product B drops from {prod_b_pct:.1%} to 25% of equity",
            ))

        # Product B repayment: check if refi leverage increase helps
        refi_base = self._refi_engine.compute_refi_full(deal, growth_rate=inputs.base_growth)
        if not refi_base.can_repay:
            shortfall = refi_base.shortfall
            recommendations.append(Recommendation(
                change="Increase Refi Leverage",
                description=f"Increase refi leverage from {inputs.refi_max_leverage:.1f}x to {inputs.refi_max_leverage + 0.5:.1f}x",
                new_value=inputs.refi_max_leverage + 0.5,
                delta=0.5,
                impact=f"Reduces repayment shortfall by increasing incremental proceeds",
            ))
            recommendations.append(Recommendation(
                change="Increase Seller Equity Rollover",
                description=f"Increase seller equity from {inputs.seller_equity_percent:.0f}% to {inputs.seller_equity_percent + 10:.0f}%",
                new_value=inputs.seller_equity_percent + 10,
                delta=10.0,
                impact=f"Reduces capital needed from Product B, gap reduces by ~${deal.purchase_price * 0.10:,.0f}",
            ))
            recommendations.append(Recommendation(
                change="Reduce Purchase Price",
                description=f"Negotiate purchase multiple from {inputs.purchase_multiple:.1f}x to {inputs.purchase_multiple - 0.5:.1f}x",
                new_value=inputs.purchase_multiple - 0.5,
                delta=-0.5,
                impact=f"Reduces total capital stack by ${inputs.ebitda * 0.5:,.0f}",
            ))
            recommendations.append(Recommendation(
                change="Extend Product B Term",
                description=f"Extend Product B term from {inputs.product_b_term} to {inputs.product_b_term + 6} months",
                new_value=inputs.product_b_term + 6,
                delta=6,
                impact="Allows more FCF accumulation before repayment deadline",
            ))

        # Build a restructured deal using the top fix
        restructured = self._build_restructured(deal, recommendations)

        return AlternativeResult(
            original_verdict=original_verdict,
            recommendations=recommendations,
            restructured_deal=restructured,
            restructured_verdict=self._assess_verdict(restructured) if restructured else None,
            is_fixable=bool(restructured) and self._assess_verdict(restructured) != "HARD_FAIL",
        )

    def _build_restructured(self, deal: DealModel, recs: List[Recommendation]) -> Optional[DealInputs]:
        """Apply the most impactful recommendations to build a restructured deal."""
        import dataclasses
        d = dataclasses.asdict(deal.inputs)

        for rec in recs:
            if rec.change == "Reduce Leverage Multiple":
                d["leverage_multiple"] = rec.new_value
                d["senior_debt_amount"] = None
            elif rec.change == "Reduce Product B Amount":
                d["product_b_amount"] = rec.new_value
            elif rec.change == "Increase Seller Equity Rollover":
                d["seller_equity_percent"] = rec.new_value
            elif rec.change == "Increase Refi Leverage":
                d["refi_max_leverage"] = rec.new_value
            # Only apply up to 3 changes to avoid over-engineering
            if recs.index(rec) >= 2:
                break

        return DealInputs(**d)

    def _assess_verdict(self, inputs: Optional[DealInputs]) -> str:
        if inputs is None:
            return "HARD_FAIL"
        from config import VERDICT_HARD_PASS, VERDICT_CONDITIONAL, VERDICT_HARD_FAIL
        model = DealModel(inputs)
        dscr = model.compute_dscr()
        prod_b_pct = model.product_b_as_pct_equity()
        refi = self._refi_engine.compute_refi_full(model)

        if dscr < DSCR_HARD_FAIL or not refi.can_repay:
            return VERDICT_HARD_FAIL
        if dscr < DSCR_CONDITIONAL or prod_b_pct >= PRODUCT_B_PCT_EQUITY_CAP:
            return VERDICT_CONDITIONAL
        return VERDICT_HARD_PASS
