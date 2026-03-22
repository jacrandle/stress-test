"""Default assumptions and safeguard thresholds for LSG Capital Stack Stress Testing Engine."""

# ─── Senior Debt Defaults ────────────────────────────────────────────────────
DEFAULT_SENIOR_DEBT_RATE = 0.08          # 8% annual
DEFAULT_SENIOR_DEBT_AMORT_YEARS = 10     # 10-year amortization
DEFAULT_LEVERAGE_MULTIPLE = 3.0          # 3x EBITDA
DEFAULT_PURCHASE_MULTIPLE = 4.0          # 4x EBITDA

# ─── Product B Defaults ──────────────────────────────────────────────────────
DEFAULT_PRODUCT_B_RATE = 0.13            # 13% annual (accruing)
DEFAULT_PRODUCT_B_TERM_MONTHS = 24       # 24-month balloon
DEFAULT_PRODUCT_B_MAX_AMOUNT = 2_000_000 # Hard cap unless overridden

# ─── Seller Note Defaults ────────────────────────────────────────────────────
DEFAULT_SELLER_NOTE_RATE = 0.06          # 6% annual
DEFAULT_SELLER_NOTE_TERM_YEARS = 7

# ─── Operating Defaults ──────────────────────────────────────────────────────
DEFAULT_MAINTENANCE_CAPEX_PCT = 0.10     # 10% of EBITDA
DEFAULT_TAX_RATE = 0.25                  # 25% effective tax rate
DEFAULT_MSA_FEE = 100_000               # $100K/year management fee
DEFAULT_OWNER_SPLIT = 1.0               # LSG retains 100% of FCF

# ─── Growth Scenarios ────────────────────────────────────────────────────────
GROWTH_BASE = 0.08           # Base case: 8% annual growth
GROWTH_CONSERVATIVE = 0.05   # Conservative: 5%
GROWTH_BEAR = 0.0            # Bear: flat
GROWTH_STRESS = -0.10        # Stress: -10%
GROWTH_SEVERE = -0.20        # Severe stress: -20%

# ─── Refi Defaults ───────────────────────────────────────────────────────────
DEFAULT_REFI_MONTH = 20          # Month 20 refinance
DEFAULT_REFI_MAX_LEVERAGE = 3.5  # Max refi leverage
DEFAULT_REFI_RATE = 0.075        # 7.5% refi rate

# ─── Pass/Fail Thresholds ────────────────────────────────────────────────────
DSCR_HARD_FAIL = 1.25       # DSCR below this = HARD_FAIL
DSCR_CONDITIONAL = 1.50     # DSCR below this = CONDITIONAL
PRODUCT_B_PCT_EQUITY_CAP = 0.30         # 30% cap on Product B as % of equity
PRODUCT_B_PCT_EQUITY_CONDITIONAL = 0.25 # 25% triggers conditional flag

# ─── Sensitivity Grid ────────────────────────────────────────────────────────
SENSITIVITY_GROWTH_RATES = [-0.20, -0.10, 0.0, 0.05, 0.08, 0.10, 0.15]
SENSITIVITY_REFI_LEVERAGES = [2.5, 3.0, 3.5]
SENSITIVITY_REFI_TIMINGS = [12, 18, 24, 30]

# ─── Portfolio Capital Config ────────────────────────────────────────────────
PORTFOLIO_CAPITAL_CONFIG = {
    "product_a_total": 5_000_000,       # Total Product A capital available
    "product_b_total": 3_000_000,       # Total Product B capital available
    "product_b_concentration_cap": 0.30, # Max Product B as % of portfolio equity
    "max_deals_simultaneous": 8,
}

# ─── Verdict Labels ──────────────────────────────────────────────────────────
VERDICT_HARD_PASS = "HARD_PASS"
VERDICT_CONDITIONAL = "CONDITIONAL"
VERDICT_HARD_FAIL = "HARD_FAIL"
