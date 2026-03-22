"""ProductBNote: issuance, accrual, and repayment lifecycle."""

from dataclasses import dataclass
from typing import Optional


@dataclass
class RepaymentEvent:
    month: int
    amount_paid: float
    balance_before: float
    balance_after: float
    fully_repaid: bool
    surplus: float  # amount paid beyond balance (returned to LSG)


class ProductBNote:
    """
    Product B note that accrues monthly at compound interest.
    Balance at month n = principal * (1 + rate/12)^n
    """

    def __init__(self, principal: float, rate: float, term_months: int, issue_month: int):
        self.principal = principal
        self.rate = rate
        self.term_months = term_months
        self.issue_month = issue_month
        self._repaid = False
        self._repay_month: Optional[int] = None
        self._repay_amount: Optional[float] = None

    def _months_accrued(self, current_month: int) -> int:
        """Months elapsed since issuance (relative to current_month)."""
        return max(0, current_month - self.issue_month)

    def balance_at_month(self, month: int) -> float:
        """Accrued balance at a given absolute month. Returns 0 if already repaid."""
        if self._repaid and self._repay_month is not None and month >= self._repay_month:
            return 0.0
        n = self._months_accrued(month)
        return self.principal * (1 + self.rate / 12) ** n

    def monthly_interest(self, month: int) -> float:
        """Interest accrued in a specific month."""
        if self._repaid and self._repay_month is not None and month >= self._repay_month:
            return 0.0
        n = self._months_accrued(month)
        if n <= 0:
            return 0.0
        prev_balance = self.principal * (1 + self.rate / 12) ** (n - 1)
        return prev_balance * (self.rate / 12)

    def is_past_maturity(self, current_month: int) -> bool:
        """True if the note has passed its maturity date."""
        return self._months_accrued(current_month) >= self.term_months

    def maturity_balance(self) -> float:
        """Balance at maturity (issue_month + term_months)."""
        return self.principal * (1 + self.rate / 12) ** self.term_months

    def repay(self, month: int, amount: float) -> RepaymentEvent:
        """Record a repayment event. Returns details of the repayment."""
        balance = self.balance_at_month(month)
        fully_repaid = amount >= balance
        surplus = max(0.0, amount - balance)
        balance_after = 0.0 if fully_repaid else balance - amount

        if fully_repaid:
            self._repaid = True
            self._repay_month = month
            self._repay_amount = amount

        return RepaymentEvent(
            month=month,
            amount_paid=amount,
            balance_before=balance,
            balance_after=balance_after,
            fully_repaid=fully_repaid,
            surplus=surplus,
        )

    @property
    def is_repaid(self) -> bool:
        return self._repaid

    def summary(self, at_month: int) -> dict:
        return {
            "principal": self.principal,
            "rate": self.rate,
            "term_months": self.term_months,
            "issue_month": self.issue_month,
            "current_balance": self.balance_at_month(at_month),
            "is_repaid": self._repaid,
            "is_past_maturity": self.is_past_maturity(at_month),
            "maturity_balance": self.maturity_balance(),
        }
