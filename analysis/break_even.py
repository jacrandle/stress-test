"""BreakEvenAnalyzer: binary search for break-even parameters."""

from dataclasses import dataclass
from typing import Optional

from models.deal import DealInputs, DealModel
from models.refinance import RefiEngine
from config import DSCR_HARD_FAIL


@dataclass
class BreakEvenResult:
    """Break-even values for key deal parameters."""
    min_ebitda_for_dscr: float           # Minimum EBITDA to achieve DSCR >= 1.25
    min_growth_for_repay: float          # Minimum growth rate for Product B repayment
    max_product_b_repayable: float       # Max Product B principal repayable at base growth
    max_leverage_for_dscr: float         # Max leverage that still achieves DSCR >= 1.25
    break_even_growth_rate: float        # Growth rate where repayment barely works
    notes: list


class BreakEvenAnalyzer:
    """
    Uses binary search to find break-even values for:
    - Minimum EBITDA for DSCR compliance
    - Minimum growth rate for Product B repayment
    - Maximum Product B amount that can be repaid
    - Maximum leverage while maintaining DSCR
    """

    def __init__(self, tolerance: float = 100.0, max_iterations: int = 60):
        self.tolerance = tolerance
        self.max_iterations = max_iterations
        self._refi_engine = RefiEngine()

    def analyze(self, deal: DealModel) -> BreakEvenResult:
        notes = []

        min_ebitda = self._find_min_ebitda_for_dscr(deal)
        min_growth = self._find_min_growth_for_repay(deal)
        max_product_b = self._find_max_product_b(deal)
        max_leverage = self._find_max_leverage_for_dscr(deal)

        if min_growth > deal.inputs.base_growth:
            notes.append(f"Deal requires {min_growth:.1%} growth to repay Product B, above base case {deal.inputs.base_growth:.1%}")
        if min_ebitda > deal.inputs.ebitda:
            notes.append(f"Current EBITDA ${deal.inputs.ebitda:,.0f} below break-even ${min_ebitda:,.0f}")
        if max_product_b < deal.product_b:
            notes.append(f"Product B ${deal.product_b:,.0f} exceeds max repayable ${max_product_b:,.0f}")

        return BreakEvenResult(
            min_ebitda_for_dscr=min_ebitda,
            min_growth_for_repay=min_growth,
            max_product_b_repayable=max_product_b,
            max_leverage_for_dscr=max_leverage,
            break_even_growth_rate=min_growth,
            notes=notes,
        )

    def _find_min_ebitda_for_dscr(self, deal: DealModel, target_dscr: float = DSCR_HARD_FAIL) -> float:
        """Binary search for minimum EBITDA to achieve target DSCR."""
        lo, hi = 0.0, deal.inputs.ebitda * 3

        for _ in range(self.max_iterations):
            mid = (lo + hi) / 2
            test_inputs = self._clone_inputs(deal, ebitda=mid)
            test_deal = DealModel(test_inputs)
            if test_deal.compute_dscr() >= target_dscr:
                hi = mid
            else:
                lo = mid
            if hi - lo < self.tolerance:
                break

        return hi

    def _find_min_growth_for_repay(self, deal: DealModel) -> float:
        """Binary search for minimum annual growth rate where Product B can be repaid."""
        lo, hi = -0.30, 0.30

        # First check if even at max growth it's repayable
        refi_hi = self._refi_engine.compute_refi_full(deal, growth_rate=hi)
        if not refi_hi.can_repay:
            return hi  # Can't repay even at 30% growth

        # Check if repayable at lo (base case might already work)
        refi_lo = self._refi_engine.compute_refi_full(deal, growth_rate=lo)
        if refi_lo.can_repay:
            return lo

        for _ in range(self.max_iterations):
            mid = (lo + hi) / 2
            refi = self._refi_engine.compute_refi_full(deal, growth_rate=mid)
            if refi.can_repay:
                hi = mid
            else:
                lo = mid
            if hi - lo < 0.001:
                break

        return hi

    def _find_max_product_b(self, deal: DealModel, growth_rate: float = None) -> float:
        """Binary search for maximum Product B principal that can be repaid."""
        if growth_rate is None:
            growth_rate = deal.inputs.base_growth

        lo, hi = 0.0, 5_000_000.0

        for _ in range(self.max_iterations):
            mid = (lo + hi) / 2
            test_inputs = self._clone_inputs(deal, product_b_amount=mid)
            test_deal = DealModel(test_inputs)
            acc_fcf = self._refi_engine.compute_accumulated_fcf(
                test_deal, deal.inputs.refi_month, growth_rate
            )
            refi = self._refi_engine.compute_refi(
                deal=test_deal,
                refi_month=deal.inputs.refi_month,
                growth_rate=growth_rate,
                refi_leverage=deal.inputs.refi_max_leverage,
                accumulated_fcf=acc_fcf,
            )
            if refi.can_repay:
                lo = mid
            else:
                hi = mid
            if hi - lo < self.tolerance:
                break

        return lo

    def _find_max_leverage_for_dscr(self, deal: DealModel, target_dscr: float = DSCR_HARD_FAIL) -> float:
        """Binary search for maximum leverage multiple that maintains target DSCR."""
        lo, hi = 0.5, 6.0

        for _ in range(self.max_iterations):
            mid = (lo + hi) / 2
            test_inputs = self._clone_inputs(deal, leverage_multiple=mid)
            test_deal = DealModel(test_inputs)
            if test_deal.compute_dscr() >= target_dscr:
                lo = mid
            else:
                hi = mid
            if hi - lo < 0.01:
                break

        return lo

    def _clone_inputs(self, deal: DealModel, **overrides) -> DealInputs:
        """Create a copy of DealInputs with specified field overrides."""
        import dataclasses
        d = dataclasses.asdict(deal.inputs)
        d.update(overrides)
        return DealInputs(**d)
