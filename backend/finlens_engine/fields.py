"""Catalogue of financial input fields: the single source of truth for forms,
CSV templates, validation and the calculation engine."""
from dataclasses import dataclass, asdict

# kind: money (scaled by reporting unit) | shares (scaled by share unit) | per_share (never scaled)


@dataclass(frozen=True)
class Field:
    key: str
    label: str
    statement: str          # balance_sheet | profit_loss | cash_flow | opening
    section: str
    kind: str = "money"
    non_negative: bool = True
    nil_if_not_applicable: bool = False
    help: str = ""
    disclosure: bool = False    # optional disclosure line: never enters a ratio; absence is not listed as missing data

    def to_dict(self):
        return asdict(self)


def _f(key, label, statement, section, **kw):
    return Field(key, label, statement, section, **kw)


BS, PL, CF, OP = "balance_sheet", "profit_loss", "cash_flow", "opening"

FIELDS: list[Field] = [
    _f("current_assets", "Current Assets", BS, "Assets"),
    _f("total_assets", "Total Assets", BS, "Assets"),
    _f("cash", "Cash and Cash Equivalents", BS, "Assets", help="Excludes marketable securities and other bank balances unless the filing classifies them as cash equivalents."),
    _f("inventory", "Inventory", BS, "Assets", nil_if_not_applicable=True),
    _f("trade_receivables", "Trade Receivables", BS, "Assets"),
    _f("net_ppe", "Net Fixed Assets / Net PP&E", BS, "Assets"),
    _f("cwip", "Capital Work in Progress", BS, "Assets"),
    _f("intangibles", "Intangible Assets", BS, "Assets"),
    _f("non_operating_investments", "Non-operating Investments", BS, "Assets"),
    _f("current_liabilities", "Current Liabilities", BS, "Liabilities"),
    _f("total_liabilities", "Total Liabilities", BS, "Liabilities", help="All liabilities, excluding equity."),
    _f("st_borrowings", "Short-Term Borrowings", BS, "Liabilities", nil_if_not_applicable=True, help="If the filing includes current maturities here, set Debt presentation accordingly."),
    _f("lt_borrowings", "Long-Term Borrowings", BS, "Liabilities", nil_if_not_applicable=True, help="Non-current portion, unless Debt presentation says otherwise."),
    _f("current_lt_debt", "Current Portion of Long-Term Debt", BS, "Liabilities", nil_if_not_applicable=True),
    _f("trade_payables", "Trade Payables", BS, "Liabilities"),
    _f("current_lease_liabilities", "Current Lease Liabilities", BS, "Liabilities", help="Stored separately. Excluded from Total Debt in V1."),
    _f("noncurrent_lease_liabilities", "Non-Current Lease Liabilities", BS, "Liabilities", help="Stored separately. Excluded from Total Debt in V1."),
    _f("parent_equity", "Shareholders' Equity (attributable to parent)", BS, "Equity", non_negative=False, help="Includes any preference capital that the filing classifies within equity. Excludes minority interest."),
    _f("minority_interest", "Minority / Non-Controlling Interest", BS, "Equity", non_negative=False, nil_if_not_applicable=True),
    _f("total_equity", "Total Equity (if reported)", BS, "Equity", non_negative=False, help="Optional. If blank, parent equity + minority interest is used."),
    _f("retained_earnings", "Retained Earnings", BS, "Equity", non_negative=False),
    _f("preference_capital", "Preference Share Capital", BS, "Equity", nil_if_not_applicable=True, help="Added in Enterprise Value. Do not enter preference shares already counted in borrowings."),
    # ---- V1.1: debt-like and customer-funded items. Disclosure lines only: none of them is part of Total Debt.
    _f("customer_advances", "Customer Advances", BS, "Debt-like and customer-funded items", disclosure=True,
       help="Advances received from customers (current). Disclosed separately; not part of Total Debt (decision D2)."),
    _f("deposit_schemes_current", "Customer Deposit Schemes: Current", BS, "Debt-like and customer-funded items",
       disclosure=True, help="For example jewellery advance-purchase or deposit schemes, current portion. Not part of Total Debt."),
    _f("deposit_schemes_noncurrent", "Customer Deposit Schemes: Non-Current", BS, "Debt-like and customer-funded items",
       disclosure=True, help="Non-current portion of customer deposit schemes. Not part of Total Debt."),
    _f("gold_on_lease", "Gold on Lease (outside borrowings)", BS, "Debt-like and customer-funded items", disclosure=True,
       help="Enter only if the filing presents it outside borrowings. If it is inside borrowings, leave it here Missing."),
    _f("other_financial_liabilities_current", "Other Financial Liabilities: Current", BS,
       "Debt-like and customer-funded items", disclosure=True,
       help="Other current financial liabilities not already counted in borrowings, leases or payables."),
    _f("other_financial_liabilities_noncurrent", "Other Financial Liabilities: Non-Current", BS,
       "Debt-like and customer-funded items", disclosure=True),
    _f("current_provisions", "Current Provisions", BS, "Current liabilities breakdown", disclosure=True,
       help="Used only to reconcile Current Liabilities to its component lines."),
    _f("other_current_liabilities_other", "Other Current Liabilities (not captured above)", BS,
       "Current liabilities breakdown", disclosure=True,
       help="Current liabilities you can identify that have no line above. Leave Missing to see the unclassified remainder."),
    _f("shares_outstanding", "Total Shares Outstanding", BS, "Share data", kind="shares"),
    _f("promoter_shares", "Promoter Shares", BS, "Share data", kind="shares"),

    _f("revenue", "Revenue", PL, "Income"),
    _f("cogs", "Cost of Goods Sold", PL, "Expenses"),
    _f("gross_profit_reported", "Gross Profit (if separately disclosed)", PL, "Income", non_negative=False),
    _f("sga", "SG&A", PL, "Expenses"),
    _f("other_income", "Other Income", PL, "Income", non_negative=False),
    _f("ebit", "EBIT (as entered)", PL, "Operating result", non_negative=False, help="Used when EBIT method is 'entered'. Declare whether it includes Other Income."),
    _f("interest_expense", "Interest Expense / Finance Costs (gross)", PL, "Expenses", help="Gross, before netting interest income."),
    _f("interest_income", "Interest Income", PL, "Income"),
    _f("pbt", "Pre-Tax Income (PBT)", PL, "Profit", non_negative=False),
    _f("tax_expense", "Tax Expense", PL, "Expenses", non_negative=False, help="Positive for a charge; negative only for a net tax credit."),
    _f("net_income", "Net Income / Profit After Tax (total)", PL, "Profit", non_negative=False),
    _f("net_income_parent", "Net Income attributable to parent", PL, "Profit", non_negative=False, help="Consolidated statements only."),
    _f("da", "Depreciation and Amortization (P&L)", PL, "Expenses"),
    _f("preferred_dividends", "Preferred Dividends", PL, "Per share and dividends"),
    _f("wavg_basic_shares", "Weighted Avg. Basic Shares", PL, "Per share and dividends", kind="shares"),
    _f("wavg_diluted_shares", "Weighted Avg. Diluted Shares", PL, "Per share and dividends", kind="shares"),
    _f("eps_basic", "EPS (basic)", PL, "Per share and dividends", kind="per_share", non_negative=False),
    _f("eps_diluted", "EPS (diluted)", PL, "Per share and dividends", kind="per_share", non_negative=False),
    _f("dividends_paid", "Dividends Paid", PL, "Per share and dividends"),
    _f("purchases_stock_in_trade", "Purchases of Stock-in-Trade", PL, "Expenses"),

    _f("ocf", "Cash Flow from Operating Activities", CF, "Cash flow", non_negative=False),
    _f("capex", "Capital Expenditure (positive outflow)", CF, "Cash flow"),
    _f("da_cashflow", "D&A add-back (cash flow statement)", CF, "Cash flow"),
]

OPENING_BASE_KEYS = [
    "total_assets", "current_liabilities", "parent_equity", "minority_interest", "total_equity",
    "cash", "inventory", "trade_receivables", "trade_payables",
    "st_borrowings", "lt_borrowings", "current_lt_debt",
]
_by_key = {f.key: f for f in FIELDS}
FIELDS += [
    Field(f"opening_{k}", f"Opening {_by_key[k].label}", OP, "Opening balances", _by_key[k].kind,
          _by_key[k].non_negative, _by_key[k].nil_if_not_applicable,
          "Optional. Overrides the prior year's closing balance for average-balance formulas.")
    for k in OPENING_BASE_KEYS
]

FIELD_MAP: dict[str, Field] = {f.key: f for f in FIELDS}

VALUE_STATUSES = ("value", "estimated", "missing", "not_applicable", "not_meaningful")
BASES = ("consolidated", "standalone")
DATA_NATURES = ("reported", "restated", "estimated", "manual")

# Per-dataset declarations that affect calculations: key -> (allowed, default, label)
DECLARATIONS = {
    "ebit_method": (("entered", "pbt_plus_interest", "pbt_plus_interest_less_other_income"), "entered", "EBIT method"),
    "ebit_other_income": (("excluded", "included", "not_stated"), "not_stated", "Other Income in entered EBIT"),
    "debt_presentation": (("separate", "current_in_short_term", "current_in_long_term"), "separate", "Debt presentation"),
    "purchases_suitable": (("yes", "no"), "no", "Purchases of Stock-in-Trade suitable as credit purchases"),
}
