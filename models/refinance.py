"""RefiEvent + RefiEngine: refinance capacity calculation and Product B payoff."""

from dataclasses import dataclass
from typing import Optional

from models.deal import DealModel
from models.product_b import ProductBNote


@dataclass
class RefiResult:
    refi_month: int
    growth_rate: float
    ebitda_at_refi: float
    new_senior_debt: float
    old_debt_balance: float
    incremental_proceeds: float
    accumulated_fcf: float
    total_repayment_capacity: float
    product_b_balance: float
    surplus: float
    can_repay: bool
    shortfall: float
    refi_leverage: float
    new_refi_rate: float


class RefiEngine:
    """Computes refinance capacity and determines if Product B can be repaid."""

    def compute_refi(
        self,
        deal: DealModel,
        refi_month: int,
        growth_rate: float,
        refi_leverage: float,
        accumulated_fcf: float,
        refi_rate: Optional[float] = None,
    ) -> RefiResult:
        """
        Calculate refi proceeds and assess Product B repayment capacity.

        Args:
            deal: The DealModel instance
            refi_month: Month number when refinance occurs
            growth_rate: Annual EBITDA growth rate assumption
            refi_leverage: Max leverage for new senior debt
            accumulated_fcf: LSG FCF accumulated from deal close to refi_month
            refi_rate: New senior debt rate (default: deal inputs refi_rate)

        Returns:
            RefiResult with all relevant metrics
        """
        if refi_rate is None:
            refi_rate = deal.inputs.refi_rate

        # EBITDA grown to refi month
        ebitda_at_refi = deal.inputs.ebitda * (1 + growth_rate) ** (refi_month / 12)

        # New senior debt capacity
        new_senior_debt = ebitda_at_refi * refi_leverage

        # Remaining old debt balance at refi month
        old_debt_balance = deal._senior_debt_balance(refi_month)

        # Incremental proceeds from refi
        incremental_proceeds = max(0.0, new_senior_debt - old_debt_balance)

        # Total repayment capacity = refi proceeds + accumulated FCF
        total_capacity = incremental_proceeds + accumulated_fcf

        # Product B balance at refi month (compound accrual from issue_month=0)
        product_b_note = ProductBNote(
            principal=deal.product_b,
            rate=deal.inputs.product_b_rate,
            term_months=deal.inputs.product_b_term,
            issue_month=0,
        )
        product_b_balance = product_b_note.balance_at_month(refi_month)

        can_repay = total_capacity >= product_b_balance
        surplus = total_capacity - product_b_balance
        shortfall = max(0.0, -surplus)

        return RefiResult(
            refi_month=refi_month,
            growth_rate=growth_rate,
            ebitda_at_refi=ebitda_at_refi,
            new_senior_debt=new_senior_debt,
            old_debt_balance=old_debt_balance,
            incremental_proceeds=incremental_proceeds,
            accumulated_fcf=accumulated_fcf,
            total_repayment_capacity=total_capacity,
            product_b_balance=product_b_balance,
            surplus=surplus,
            can_repay=can_repay,
            shortfall=shortfall,
            refi_leverage=refi_leverage,
            new_refi_rate=refi_rate,
        )

    def compute_accumulated_fcf(self, deal: DealModel, months: int, growth_rate: float) -> float:
        """Compute total accumulated LSG FCF over a number of months."""
        fcf_df = deal.compute_monthly_fcf(months=months, growth_rate=growth_rate)
        return fcf_df["lsg_fcf"].sum()

    def compute_refi_full(
        self,
        deal: DealModel,
        refi_month: Optional[int] = None,
        growth_rate: Optional[float] = None,
        refi_leverage: Optional[float] = None,
    ) -> RefiResult:
        """
        Convenience method: compute refi using deal defaults where not specified,
        and automatically compute accumulated FCF.
        """
        if refi_month is None:
            refi_month = deal.inputs.refi_month
        if growth_rate is None:
            growth_rate = deal.inputs.base_growth
        if refi_leverage is None:
            refi_leverage = deal.inputs.refi_max_leverage

        accumulated_fcf = self.compute_accumulated_fcf(deal, refi_month, growth_rate)

        return self.compute_refi(
            deal=deal,
            refi_month=refi_month,
            growth_rate=growth_rate,
            refi_leverage=refi_leverage,
            accumulated_fcf=accumulated_fcf,
        )
