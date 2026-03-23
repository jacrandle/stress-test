"""DealInputs dataclass + DealModel: capital stack, FCF, DSCR calculations."""

from dataclasses import dataclass, field
from typing import Optional
import numpy as np
import pandas as pd

from config import (
    DEFAULT_SENIOR_DEBT_RATE, DEFAULT_SENIOR_DEBT_AMORT_YEARS,
    DEFAULT_LEVERAGE_MULTIPLE, DEFAULT_PURCHASE_MULTIPLE,
    DEFAULT_PRODUCT_B_RATE, DEFAULT_PRODUCT_B_TERM_MONTHS,
    DEFAULT_SELLER_NOTE_RATE, DEFAULT_SELLER_NOTE_TERM_YEARS,
    DEFAULT_MAINTENANCE_CAPEX_PCT, DEFAULT_TAX_RATE,
    DEFAULT_MSA_FEE, DEFAULT_OWNER_SPLIT,
    GROWTH_BASE, GROWTH_BEAR, GROWTH_STRESS, GROWTH_SEVERE,
    DEFAULT_REFI_MONTH, DEFAULT_REFI_MAX_LEVERAGE, DEFAULT_REFI_RATE,
)


@dataclass
class DealInputs:
    company_name: str
    ebitda: float
    revenue: float
    purchase_price: Optional[float] = None        # auto = ebitda * purchase_multiple
    purchase_multiple: float = DEFAULT_PURCHASE_MULTIPLE
    senior_debt_amount: Optional[float] = None    # auto = ebitda * leverage_multiple
    leverage_multiple: float = DEFAULT_LEVERAGE_MULTIPLE
    senior_debt_rate: float = DEFAULT_SENIOR_DEBT_RATE
    senior_debt_amort: int = DEFAULT_SENIOR_DEBT_AMORT_YEARS
    seller_equity_percent: float = 0.0
    seller_note_amount: float = 0.0
    seller_note_rate: float = DEFAULT_SELLER_NOTE_RATE
    seller_note_term: int = DEFAULT_SELLER_NOTE_TERM_YEARS
    product_b_amount: Optional[float] = None      # None/"auto" fills gap
    product_b_rate: float = DEFAULT_PRODUCT_B_RATE
    product_b_term: int = DEFAULT_PRODUCT_B_TERM_MONTHS
    product_a_contribution: Optional[float] = None  # None/"auto" fills remaining
    maintenance_capex_pct: float = DEFAULT_MAINTENANCE_CAPEX_PCT
    tax_rate: float = DEFAULT_TAX_RATE
    msa_fee: float = DEFAULT_MSA_FEE
    owner_split: float = DEFAULT_OWNER_SPLIT
    base_growth: float = GROWTH_BASE
    bear_growth: float = GROWTH_BEAR
    stress_growth: float = GROWTH_STRESS
    severe_stress: float = GROWTH_SEVERE
    refi_month: int = DEFAULT_REFI_MONTH
    refi_max_leverage: float = DEFAULT_REFI_MAX_LEVERAGE
    refi_rate: float = DEFAULT_REFI_RATE

    @classmethod
    def from_dict(cls, d: dict) -> "DealInputs":
        """Create from a dict (e.g., loaded from YAML), handling 'auto' strings."""
        clean = {}
        for k, v in d.items():
            if v == "auto":
                clean[k] = None
            else:
                clean[k] = v
        return cls(**clean)


class DealModel:
    """Computes capital stack, debt service, FCF waterfall, and DSCR for a deal."""

    def __init__(self, inputs: DealInputs):
        self.inputs = inputs
        self._purchase_price = self._resolve_purchase_price()
        self._senior_debt = self._resolve_senior_debt()
        self._seller_equity = self._purchase_price * (inputs.seller_equity_percent / 100.0)
        self._seller_note = inputs.seller_note_amount
        self._product_b = self._resolve_product_b()
        self._product_a = self._resolve_product_a()

    # ── Private resolution helpers ──────────────────────────────────────────

    def _resolve_purchase_price(self) -> float:
        if self.inputs.purchase_price is not None:
            return self.inputs.purchase_price
        return self.inputs.ebitda * self.inputs.purchase_multiple

    def _resolve_senior_debt(self) -> float:
        if self.inputs.senior_debt_amount is not None:
            return self.inputs.senior_debt_amount
        return self.inputs.ebitda * self.inputs.leverage_multiple

    def _resolve_product_b(self) -> float:
        if self.inputs.product_b_amount is not None:
            return self.inputs.product_b_amount
        # Fill the gap between purchase price and other sources
        gap = self._purchase_price - self._senior_debt - self._seller_equity - self._seller_note
        return max(0.0, gap) * 0.5  # Product B fills ~half the gap; Product A fills rest

    def _resolve_product_a(self) -> float:
        if self.inputs.product_a_contribution is not None:
            return self.inputs.product_a_contribution
        gap = self._purchase_price - self._senior_debt - self._seller_equity - self._seller_note - self._product_b
        return max(0.0, gap)

    # ── Public API ──────────────────────────────────────────────────────────

    def compute_capital_stack(self) -> dict:
        """Return capital stack amounts and percentages."""
        total = self._purchase_price
        stack = {
            "purchase_price": total,
            "senior_debt": self._senior_debt,
            "seller_equity": self._seller_equity,
            "seller_note": self._seller_note,
            "product_b": self._product_b,
            "product_a": self._product_a,
        }
        stack["senior_debt_pct"] = self._senior_debt / total if total else 0
        stack["seller_equity_pct"] = self._seller_equity / total if total else 0
        stack["seller_note_pct"] = self._seller_note / total if total else 0
        stack["product_b_pct"] = self._product_b / total if total else 0
        stack["product_a_pct"] = self._product_a / total if total else 0
        stack["equity_value"] = self.equity_value()
        return stack

    def equity_value(self) -> float:
        """Purchase price minus senior debt (total equity layer)."""
        return self._purchase_price - self._senior_debt

    def product_b_as_pct_equity(self) -> float:
        """Product B as a percentage of total equity value."""
        ev = self.equity_value()
        return self._product_b / ev if ev > 0 else 0.0

    def _monthly_payment(self, principal: float, annual_rate: float, amort_years: int) -> float:
        """Compute fixed monthly payment using PMT formula."""
        r = annual_rate / 12
        n = amort_years * 12
        if r == 0:
            return principal / n
        return principal * r / (1 - (1 + r) ** (-n))

    def _senior_debt_balance(self, month: int) -> float:
        """Remaining senior debt balance after `month` payments."""
        r = self.inputs.senior_debt_rate / 12
        n = self.inputs.senior_debt_amort * 12
        pv = self._senior_debt
        if r == 0:
            pmt = pv / n
            return max(0.0, pv - pmt * month)
        pmt = self._monthly_payment(pv, self.inputs.senior_debt_rate, self.inputs.senior_debt_amort)
        if month >= n:
            return 0.0
        return pv * (1 + r) ** month - pmt * ((1 + r) ** month - 1) / r

    def _seller_note_balance(self, month: int) -> float:
        """Remaining seller note balance after `month` payments."""
        if self._seller_note == 0:
            return 0.0
        r = self.inputs.seller_note_rate / 12
        n = self.inputs.seller_note_term * 12
        pv = self._seller_note
        if r == 0:
            pmt = pv / n
            return max(0.0, pv - pmt * month)
        pmt = self._monthly_payment(pv, self.inputs.seller_note_rate, self.inputs.seller_note_term)
        if month >= n:
            return 0.0
        return pv * (1 + r) ** month - pmt * ((1 + r) ** month - 1) / r

    def compute_annual_debt_service(self) -> float:
        """Total annual debt service (senior + seller note)."""
        senior_pmt = self._monthly_payment(
            self._senior_debt, self.inputs.senior_debt_rate, self.inputs.senior_debt_amort
        )
        seller_pmt = self._monthly_payment(
            self._seller_note, self.inputs.seller_note_rate, self.inputs.seller_note_term
        ) if self._seller_note > 0 else 0.0
        return (senior_pmt + seller_pmt) * 12

    def compute_dscr(self) -> float:
        """Annual DSCR = EBITDA / total annual debt service."""
        annual_ds = self.compute_annual_debt_service()
        if annual_ds == 0:
            return float("inf")
        return self.inputs.ebitda / annual_ds

    def compute_annual_fcf(self, growth_rate: float = None) -> float:
        """Annual free cash flow after debt service, capex, taxes, and MSA fee."""
        if growth_rate is None:
            growth_rate = self.inputs.base_growth
        ebitda = self.inputs.ebitda
        annual_ds = self.compute_annual_debt_service()
        capex = ebitda * self.inputs.maintenance_capex_pct
        pre_tax = ebitda - annual_ds - capex - self.inputs.msa_fee
        taxes = max(0.0, pre_tax * self.inputs.tax_rate)
        net_fcf = pre_tax - taxes
        return net_fcf * self.inputs.owner_split

    def compute_monthly_fcf(self, months: int = 36, growth_rate: float = None) -> pd.DataFrame:
        """
        Return a DataFrame of monthly FCF waterfall for `months` periods.
        Columns: month, ebitda_monthly, senior_debt_service, seller_note_service,
                 maintenance_capex, msa_fee, pre_tax_income, taxes, net_fcf, lsg_fcf,
                 cumulative_lsg_fcf, senior_debt_balance, seller_note_balance
        """
        if growth_rate is None:
            growth_rate = self.inputs.base_growth

        rows = []
        cumulative_fcf = 0.0

        senior_monthly_pmt = self._monthly_payment(
            self._senior_debt, self.inputs.senior_debt_rate, self.inputs.senior_debt_amort
        )
        seller_monthly_pmt = self._monthly_payment(
            self._seller_note, self.inputs.seller_note_rate, self.inputs.seller_note_term
        ) if self._seller_note > 0 else 0.0

        for m in range(1, months + 1):
            ebitda_m = self.inputs.ebitda * (1 + growth_rate) ** (m / 12) / 12
            capex_m = ebitda_m * self.inputs.maintenance_capex_pct
            msa_m = self.inputs.msa_fee / 12

            # Senior debt service
            senior_int_m = self._senior_debt_balance(m - 1) * (self.inputs.senior_debt_rate / 12)
            senior_princ_m = senior_monthly_pmt - senior_int_m
            senior_service_m = senior_monthly_pmt

            # Seller note service
            seller_service_m = seller_monthly_pmt

            pre_tax = ebitda_m - senior_service_m - seller_service_m - capex_m - msa_m
            taxes = max(0.0, pre_tax * self.inputs.tax_rate)
            net_fcf = pre_tax - taxes
            lsg_fcf = net_fcf * self.inputs.owner_split
            cumulative_fcf += lsg_fcf

            rows.append({
                "month": m,
                "ebitda_monthly": ebitda_m,
                "senior_debt_service": senior_service_m,
                "seller_note_service": seller_service_m,
                "maintenance_capex": capex_m,
                "msa_fee": msa_m,
                "pre_tax_income": pre_tax,
                "taxes": taxes,
                "net_fcf": net_fcf,
                "lsg_fcf": lsg_fcf,
                "cumulative_lsg_fcf": cumulative_fcf,
                "senior_debt_balance": self._senior_debt_balance(m),
                "seller_note_balance": self._seller_note_balance(m),
            })

        return pd.DataFrame(rows)

    def get_lsg_share(self, fcf: float) -> float:
        return fcf * self.inputs.owner_split

    @property
    def purchase_price(self) -> float:
        return self._purchase_price

    @property
    def senior_debt(self) -> float:
        return self._senior_debt

    @property
    def product_b(self) -> float:
        return self._product_b

    @property
    def product_a(self) -> float:
        return self._product_a

    @property
    def seller_equity(self) -> float:
        return self._seller_equity

    @property
    def seller_note(self) -> float:
        return self._seller_note
