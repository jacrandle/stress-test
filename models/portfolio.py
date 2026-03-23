"""PortfolioSimulator: multi-deal monthly timeline simulation."""

from dataclasses import dataclass, field
from typing import List, Dict, Optional, Union
import pandas as pd
import numpy as np

from models.deal import DealInputs, DealModel
from models.product_b import ProductBNote
from models.refinance import RefiEngine
from config import PORTFOLIO_CAPITAL_CONFIG, PRODUCT_B_PCT_EQUITY_CAP


@dataclass
class PlannedDeal:
    target_close_month: int
    ebitda: float
    purchase_multiple: float
    leverage: float
    seller_equity_percent: float
    product_b_amount: Union[float, str]  # float or "auto"
    product_a_amount: Union[float, str]  # float or "auto"
    expected_refi_month: int             # absolute month in portfolio timeline
    growth_rate: float = 0.08
    company_name: str = "Unknown"

    @classmethod
    def from_dict(cls, d: dict) -> "PlannedDeal":
        return cls(**d)


class ActiveDeal:
    """A deal that has been closed and is active in the portfolio."""

    def __init__(self, planned: PlannedDeal, close_month: int, deal_id: int):
        self.planned = planned
        self.close_month = close_month
        self.deal_id = deal_id
        self.company_name = planned.company_name

        # Build DealInputs from planned params
        inputs = DealInputs(
            company_name=planned.company_name,
            ebitda=planned.ebitda,
            revenue=planned.ebitda * 6,  # rough proxy
            purchase_multiple=planned.purchase_multiple,
            leverage_multiple=planned.leverage,
            seller_equity_percent=planned.seller_equity_percent,
            product_b_amount=None if planned.product_b_amount == "auto" else planned.product_b_amount,
            product_a_contribution=None if planned.product_a_amount == "auto" else planned.product_a_amount,
            base_growth=planned.growth_rate,
        )
        self.model = DealModel(inputs)

        # Product B note issued at close
        self.product_b_note = ProductBNote(
            principal=self.model.product_b,
            rate=inputs.product_b_rate,
            term_months=inputs.product_b_term,
            issue_month=close_month,
        )

        self.refi_executed = False
        self.refi_month: Optional[int] = None
        self.accumulated_fcf = 0.0

    def month_offset(self, portfolio_month: int) -> int:
        """Months since deal closed."""
        return portfolio_month - self.close_month

    def is_active(self, portfolio_month: int) -> bool:
        return portfolio_month >= self.close_month

    def fcf_at_month(self, portfolio_month: int) -> float:
        """LSG FCF for a given portfolio month."""
        offset = self.month_offset(portfolio_month)
        if offset <= 0:
            return 0.0
        growth = self.planned.growth_rate
        ebitda_m = self.planned.ebitda * (1 + growth) ** (offset / 12) / 12
        r = self.model.inputs.senior_debt_rate / 12
        n = self.model.inputs.senior_debt_amort * 12
        pv = self.model.senior_debt
        senior_pmt = pv * r / (1 - (1 + r) ** (-n)) if r > 0 else pv / n
        capex = ebitda_m * self.model.inputs.maintenance_capex_pct
        msa = self.model.inputs.msa_fee / 12
        pre_tax = ebitda_m - senior_pmt - capex - msa
        taxes = max(0.0, pre_tax * self.model.inputs.tax_rate)
        return max(0.0, (pre_tax - taxes) * self.model.inputs.owner_split)

    def equity_value_at_month(self, portfolio_month: int) -> float:
        """Approximate equity value = EBITDA at month * purchase_multiple - senior debt remaining."""
        offset = self.month_offset(portfolio_month)
        if offset <= 0:
            return 0.0
        ebitda_grown = self.planned.ebitda * (1 + self.planned.growth_rate) ** (offset / 12)
        debt_balance = self.model._senior_debt_balance(offset)
        return ebitda_grown * self.planned.purchase_multiple - debt_balance


class PortfolioSimulator:
    """
    Simulates a portfolio of deals over a monthly timeline.
    Tracks Product B stacking risk, FCF, capital deployment, and refi events.
    """

    def __init__(self, deals: List[PlannedDeal], capital_config: dict = None):
        self.planned_deals = deals
        self.capital_config = capital_config or PORTFOLIO_CAPITAL_CONFIG
        self._refi_engine = RefiEngine()

    @classmethod
    def from_yaml(cls, plan: dict) -> "PortfolioSimulator":
        deals = [PlannedDeal.from_dict(d) for d in plan["deals"]]
        capital_config = plan.get("capital_config", PORTFOLIO_CAPITAL_CONFIG)
        return cls(deals, capital_config)

    def run(self, months: int = 180, growth_override: float = None) -> pd.DataFrame:
        """
        Run the portfolio simulation for `months` periods.

        Returns a DataFrame with one row per month:
        active_deals, portfolio_ebitda, portfolio_fcf, total_senior_debt,
        total_product_b, product_b_pct_equity, refi_events, new_b_issued,
        retained_earnings, cash_reserve, intrinsic_value_per_share, flags
        """
        active_deals: List[ActiveDeal] = []
        deal_counter = 0
        planned_sorted = sorted(self.planned_deals, key=lambda d: d.target_close_month)

        rows = []
        cash_reserve = 0.0
        retained_earnings = 0.0
        product_a_deployed = 0.0
        product_b_deployed = 0.0

        # Track which planned deals have been closed
        closed_idx = set()

        for m in range(1, months + 1):
            refi_events = []
            new_b_issued = 0.0
            flags = []

            # Close new deals this month
            for i, pd_deal in enumerate(planned_sorted):
                if i not in closed_idx and pd_deal.target_close_month <= m:
                    deal_counter += 1
                    ad = ActiveDeal(pd_deal, pd_deal.target_close_month, deal_counter)
                    # Apply growth override if provided
                    if growth_override is not None:
                        ad.planned = PlannedDeal(
                            **{**pd_deal.__dict__, "growth_rate": growth_override}
                        )
                    active_deals.append(ad)
                    closed_idx.add(i)
                    new_b_issued += ad.model.product_b
                    product_a_deployed += ad.model.product_a
                    product_b_deployed += ad.model.product_b

            # Compute monthly FCF and Product B balances
            total_fcf = 0.0
            total_ebitda = 0.0
            total_senior_debt = 0.0
            total_product_b = 0.0
            total_equity_value = 0.0

            for ad in active_deals:
                if not ad.is_active(m):
                    continue

                fcf_m = ad.fcf_at_month(m)
                total_fcf += fcf_m
                ad.accumulated_fcf += fcf_m

                offset = ad.month_offset(m)
                ebitda_m = ad.planned.ebitda * (1 + ad.planned.growth_rate) ** (offset / 12)
                total_ebitda += ebitda_m

                total_senior_debt += ad.model._senior_debt_balance(offset)
                total_product_b += ad.product_b_note.balance_at_month(m)
                total_equity_value += ad.equity_value_at_month(m)

                # Check if refi should execute
                if (
                    not ad.refi_executed
                    and m == ad.planned.expected_refi_month
                    and ad.model.product_b > 0
                ):
                    refi_result = self._refi_engine.compute_refi(
                        deal=ad.model,
                        refi_month=offset,
                        growth_rate=ad.planned.growth_rate if growth_override is None else growth_override,
                        refi_leverage=ad.model.inputs.refi_max_leverage,
                        accumulated_fcf=ad.accumulated_fcf,
                    )
                    if refi_result.can_repay:
                        ad.refi_executed = True
                        ad.refi_month = m
                        repay_event = ad.product_b_note.repay(m, refi_result.product_b_balance)
                        refi_events.append({
                            "deal_id": ad.deal_id,
                            "company": ad.company_name,
                            "month": m,
                            "amount": refi_result.product_b_balance,
                            "surplus": refi_result.surplus,
                        })
                        # Surplus goes to cash reserve
                        cash_reserve += refi_result.surplus
                    else:
                        flags.append(f"REFI_FAIL:{ad.company_name}@m{m} short ${refi_result.shortfall:,.0f}")

                # Check Product B maturity risk
                if ad.product_b_note.is_past_maturity(m) and not ad.refi_executed:
                    flags.append(f"MATURITY_RISK:{ad.company_name}@m{m}")

            retained_earnings += total_fcf
            cash_reserve += total_fcf  # FCF flows into cash

            prod_b_pct_equity = total_product_b / total_equity_value if total_equity_value > 0 else 0.0

            if prod_b_pct_equity > PRODUCT_B_PCT_EQUITY_CAP:
                flags.append(f"PROD_B_CAP_BREACH:{prod_b_pct_equity:.1%}")

            # Intrinsic value per "share" = equity value - product B overhang
            intrinsic_value = total_equity_value - total_product_b

            rows.append({
                "month": m,
                "active_deals": len([ad for ad in active_deals if ad.is_active(m)]),
                "portfolio_ebitda": total_ebitda,
                "portfolio_fcf": total_fcf,
                "total_senior_debt": total_senior_debt,
                "total_product_b": total_product_b,
                "total_equity_value": total_equity_value,
                "product_b_pct_equity": prod_b_pct_equity,
                "refi_count": len(refi_events),
                "new_b_issued": new_b_issued,
                "retained_earnings": retained_earnings,
                "cash_reserve": cash_reserve,
                "intrinsic_value": intrinsic_value,
                "product_a_deployed": product_a_deployed,
                "product_b_deployed": product_b_deployed,
                "flags": "; ".join(flags) if flags else "",
            })

        return pd.DataFrame(rows)

    def run_scenario(self, scenario: dict) -> pd.DataFrame:
        """Run with a scenario dict (from scenarios.yaml)."""
        growth = scenario.get("growth_rate", 0.08)
        refi_delay = scenario.get("refi_delay_months", 0)

        # Apply refi delay by shifting expected_refi_month
        adjusted = []
        for pd_deal in self.planned_deals:
            adjusted.append(PlannedDeal(
                target_close_month=pd_deal.target_close_month,
                ebitda=pd_deal.ebitda,
                purchase_multiple=pd_deal.purchase_multiple,
                leverage=pd_deal.leverage,
                seller_equity_percent=pd_deal.seller_equity_percent,
                product_b_amount=pd_deal.product_b_amount,
                product_a_amount=pd_deal.product_a_amount,
                expected_refi_month=pd_deal.expected_refi_month + refi_delay,
                growth_rate=growth,
                company_name=pd_deal.company_name,
            ))

        sim = PortfolioSimulator(adjusted, self.capital_config)
        return sim.run(months=180, growth_override=growth)

    def run_all_scenarios(self) -> Dict[str, pd.DataFrame]:
        """Run base, conservative, stress, severe, catastrophic scenarios."""
        scenarios = {
            "base": {"growth_rate": 0.08, "refi_delay_months": 0},
            "conservative": {"growth_rate": 0.05, "refi_delay_months": 0},
            "stress": {"growth_rate": 0.0, "refi_delay_months": 3},
            "severe": {"growth_rate": -0.10, "refi_delay_months": 6},
            "catastrophic": {"growth_rate": -0.20, "refi_delay_months": 12},
        }
        return {name: self.run_scenario(s) for name, s in scenarios.items()}
