"""Formula registry: every metric with its definition, inputs, policy and function.

Changing the behaviour of a formula REQUIRES bumping its `version`; stored
analysis snapshots record the versions that produced them.
"""
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP, localcontext
from typing import Callable

from .context import Context, Unavailable
from .numfmt import fixed
from .units import multiplier

HUNDRED = Decimal(100)
DAYS = Decimal(365)


@dataclass(frozen=True)
class Formula:
    id: str
    name: str
    category: str
    unit: str                 # percent | multiple | days | currency
    expression: str
    inputs: tuple[str, ...]
    edge_cases: str
    fn: Callable[[Context], Decimal]
    scope: str = "annual"     # annual | cagr | valuation
    version: str = "1.0"
    assumptions: tuple[str, ...] = ()

    def meta(self) -> dict:
        return {"id": self.id, "name": self.name, "category": self.category, "unit": self.unit,
                "expression": self.expression, "inputs": list(self.inputs), "edge_cases": self.edge_cases,
                "scope": self.scope, "version": self.version, "assumptions": list(self.assumptions)}


REGISTRY: dict[str, Formula] = {}


def formula(id, name, category, unit, expression, inputs, edge_cases, **kw):
    def register(fn):
        if id in REGISTRY:
            raise ValueError(f"Duplicate formula id {id}")
        REGISTRY[id] = Formula(id, name, category, unit, expression, tuple(inputs), edge_cases, fn, **kw)
        return fn
    return register


# ============================ statement figures ==============================
def _reported(id, name, key, label):
    def fn(c: Context):
        v = c.value(key)
        c.require()
        return v
    formula(id, name, "statement", "currency", f"{label} (as entered)", [label],
            "Missing: N/A. Normalised to absolute currency units.")(fn)


_reported("D01", "Revenue", "revenue", "Revenue")


@formula("D02", "Gross Profit", "statement", "currency", "Revenue - COGS", ["Revenue", "COGS"],
         "Derived. A separately reported gross profit is compared and any difference flagged.")
def gross_profit(c: Context):
    rev, cogs = c.value("revenue"), c.value("cogs")
    c.require()
    result = rev - cogs
    c.assume("Gross Profit is derived, not reported")
    p = c.dataset.periods[c.fy]
    reported = p.get("gross_profit_reported")
    if reported.amount is not None:
        r = c.value("gross_profit_reported")
        if abs(r - result) > multiplier(p.unit):
            c.warn("Reported gross profit differs from Revenue - COGS by more than one reporting unit")
    return result


@formula("D03", "EBIT", "statement", "currency",
         "Entered EBIT, or (if selected) PBT + Interest Expense [- Other Income]",
         ["EBIT", "or PBT, Interest Expense, Other Income"],
         "Derivation only when explicitly selected for the dataset. May be negative.")
def ebit_metric(c: Context):
    v = c.ebit()
    c.require()
    return v


@formula("D04", "EBITDA", "statement", "currency", "EBIT + Depreciation and Amortization",
         ["EBIT", "D&A (P&L, else cash flow add-back)"], "Missing D&A in both statements: N/A. May be negative.")
def ebitda_metric(c: Context):
    v = c.ebitda()
    c.require()
    return v


_reported("D05", "Net Income", "net_income", "Net Income / Profit After Tax (total)")
_reported("D06", "Total Assets", "total_assets", "Total Assets")


@formula("D07", "Total Debt", "statement", "currency",
         "Short-Term Borrowings + Long-Term Borrowings + Current Portion of Long-Term Debt",
         ["Short-Term Borrowings", "Long-Term Borrowings", "Current Portion of Long-Term Debt"],
         "Missing component: N/A. Not Applicable component counts as nil. Embedded current portion is not added twice.")
def total_debt_metric(c: Context):
    v = c.total_debt()
    c.require()
    return v


_reported("D08", "Shareholders' Equity", "parent_equity", "Shareholders' Equity (attributable to parent)")
_reported("D09", "Operating Cash Flow", "ocf", "Cash Flow from Operating Activities")
_reported("D10", "Capital Expenditure", "capex", "Capital Expenditure")


@formula("FCF", "Free Cash Flow", "cashflow", "currency", "Operating Cash Flow - Capital Expenditure",
         ["Operating Cash Flow", "Capital Expenditure"], "Negative values are valid.")
def fcf_metric(c: Context):
    v = c.fcf()
    c.require()
    if v < 0:
        c.warn("Free cash flow is negative")
    return v


# ================================ liquidity ==================================
@formula("F3", "Current Ratio", "liquidity", "multiple", "Current Assets / Current Liabilities",
         ["Current Assets", "Current Liabilities"], "Zero current liabilities: N/A.")
def f3(c):
    ca, cl = c.value("current_assets"), c.value("current_liabilities")
    c.require()
    return c.divide(ca, cl, "Current Liabilities")


@formula("F4", "Quick Ratio", "liquidity", "multiple", "(Current Assets - Inventory) / Current Liabilities",
         ["Current Assets", "Inventory", "Current Liabilities"],
         "Zero current liabilities: N/A. Inventory Not Applicable counts as nil.",
         assumptions=("Subtraction variant of the quick ratio",))
def f4(c):
    ca = c.value("current_assets")
    inv = c.value("inventory", nil_if_na=True)
    cl = c.value("current_liabilities")
    c.require()
    return c.divide(ca - inv, cl, "Current Liabilities")


@formula("F5", "Cash Ratio", "liquidity", "multiple", "Cash and Cash Equivalents / Current Liabilities",
         ["Cash and Cash Equivalents", "Current Liabilities"], "Zero current liabilities: N/A.",
         assumptions=("Marketable securities are not added to the numerator",))
def f5(c):
    cash, cl = c.value("cash"), c.value("current_liabilities")
    c.require()
    return c.divide(cash, cl, "Current Liabilities")


# ============================== profitability ================================
def _margin(c, numerator, label="Revenue"):
    rev = c.value("revenue")
    c.require()
    return c.divide(numerator, rev, label) * HUNDRED


@formula("F11", "Gross Profit Margin", "profitability", "percent", "(Revenue - COGS) / Revenue x 100",
         ["Revenue", "COGS"], "Zero revenue: N/A.")
def f11(c):
    rev, cogs = c.value("revenue"), c.value("cogs")
    c.require()
    return c.divide(rev - cogs, rev, "Revenue") * HUNDRED


@formula("F12", "Operating Profit Margin", "profitability", "percent", "EBIT / Revenue x 100",
         ["EBIT", "Revenue"], "Zero revenue: N/A. Negative EBIT gives a negative margin.")
def f12(c):
    ebit = c.ebit()
    c.value("revenue")
    c.require()
    return _margin(c, ebit)


@formula("F13", "EBITDA Margin", "profitability", "percent", "(EBIT + D&A) / Revenue x 100",
         ["EBIT", "D&A", "Revenue"], "Zero revenue: N/A. Missing D&A in both statements: N/A.")
def f13(c):
    ebitda = c.ebitda()
    c.value("revenue")
    c.require()
    return _margin(c, ebitda)


@formula("F14", "Net Profit Margin", "profitability", "percent", "Net Income / Revenue x 100",
         ["Net Income", "Revenue"], "Zero revenue: N/A.",
         assumptions=("Total net income (including non-controlling interest on a consolidated basis)",))
def f14(c):
    ni = c.value("net_income")
    c.value("revenue")
    c.require()
    return _margin(c, ni)


@formula("F15", "Return on Assets", "profitability", "percent", "Net Income / Average Total Assets x 100",
         ["Net Income", "Opening and closing Total Assets"], "Missing opening balance: N/A. Zero average: N/A.",
         assumptions=("Total net income, consistent with total assets",))
def f15(c):
    ni = c.value("net_income")
    avg = c.average_of("total_assets")
    c.require()
    return c.divide(ni, avg, "Average Total Assets") * HUNDRED


@formula("F16", "Return on Equity", "profitability", "percent",
         "Net Income / Average Shareholders' Equity x 100",
         ["Net Income (parent-attributable)", "Opening and closing parent equity"],
         "Opening, closing or average equity <= 0: N/M. Missing opening balance: N/A.")
def f16(c):
    ni = c.net_income_parent()
    closing = c.balance("parent_equity", "closing")
    opening = c.balance("parent_equity", "opening")
    avg = c.average("Shareholders' Equity", opening, closing)
    pref_div = c.dataset.periods[c.fy].get("preferred_dividends").amount if c.fy in c.dataset.periods else None
    pref_cap = c.dataset.periods[c.fy].get("preference_capital").amount if c.fy in c.dataset.periods else None
    if (pref_div or 0) > 0 or (pref_cap or 0) > 0:
        c.warn("Preference shares exist: this basic ROE does not adjust for preference dividends or capital")
    c.require()
    if opening <= 0 or closing <= 0:
        c.fail("nm", "NON_POSITIVE_EQUITY",
               "Opening or closing shareholders' equity is zero or negative; a conventional ROE is not meaningful")
    return c.divide(ni, avg, "Average Shareholders' Equity") * HUNDRED


def _average_capital(c, label, closing, opening):
    avg = c.average(label, opening, closing)
    c.require()
    if avg == 0:
        c.fail("na", "ZERO_DENOMINATOR", f"Denominator is zero: Average {label}")
    if avg < 0:
        c.fail("nm", "NEGATIVE_CAPITAL", f"Average {label} is negative; the return ratio is not meaningful")
    if opening < 0 or closing < 0:
        c.warn(f"{label} is negative at one end of the period")
    return avg


@formula("F17", "Return on Capital Employed", "profitability", "percent",
         "EBIT / Average Capital Employed x 100; Capital Employed = Total Assets - Current Liabilities",
         ["EBIT", "Opening and closing Total Assets and Current Liabilities"],
         "Negative average capital employed: N/M. Zero: N/A. Missing opening balance: N/A.")
def f17(c):
    ebit = c.ebit()
    closing, opening = c.capital_employed("closing"), c.capital_employed("opening")
    avg = _average_capital(c, "Capital Employed", closing, opening)
    return ebit / avg * HUNDRED


def _nopat(c, ebit, tax, pbt, year=None):
    """NOPAT = EBIT x (1 - effective tax rate). Shared by F18 and F19.

    Pre-tax income <= 0 (decision D8, pending): by default the result is N/A and no statutory rate is
    substituted. With the company setting `roic_loss_treatment` = no_tax, NOPAT is EBIT with NO tax
    applied; that is a stated assumption of this setting, not a tax estimate.
    """
    tag = "" if year is None else f" (FY{year})"
    if pbt <= 0:
        if c.dataset.settings.roic_loss_treatment == "no_tax":
            c.step(f"NOPAT{tag}", f"{ebit} (no tax applied: pre-tax income {pbt} is zero or negative)", ebit)
            c.assume("Pre-tax income is zero or negative in at least one year: NOPAT equals EBIT with no tax applied "
                     "(company setting 'ROIC when pre-tax income is zero or negative'; decision D8 pending)")
            c.warn(f"FY{year if year is not None else c.fy}: pre-tax income is zero or negative; NOPAT is EBIT with no tax applied")
            return ebit
        c.fail("na", "NON_POSITIVE_PBT",
               f"Pre-Tax Income{tag} is zero or negative, so an effective tax rate would be economically misleading; "
               "no statutory rate is substituted")
    etr = tax / pbt
    c.step(f"Effective Tax Rate (%){tag}", f"{tax} / {pbt}", etr * HUNDRED, "percent")
    if etr < 0 or etr > 1:
        c.warn("Effective tax rate is outside 0%-100%; review the tax figures")
    nopat = ebit * (1 - etr)
    c.step(f"NOPAT{tag}", f"{ebit} x (1 - {etr})", nopat)
    if ebit < 0:
        c.warn("EBIT is negative: NOPAT applies the effective tax rate to an operating loss")
    return nopat


@formula("F18", "Return on Invested Capital", "profitability", "percent",
         "NOPAT / Average Invested Capital x 100; NOPAT = EBIT x (1 - Tax Expense / Pre-Tax Income); "
         "Invested Capital = Total Debt + Total Equity - Cash",
         ["EBIT", "Tax Expense", "Pre-Tax Income", "Opening and closing debt, total equity and cash"],
         "Pre-tax income <= 0: N/A by default (no substitute tax rate); optional company setting applies no tax. "
         "Negative average invested capital: N/M.",
         assumptions=("Financing approach to invested capital",))
def f18(c):
    ebit = c.ebit()
    tax, pbt = c.value("tax_expense"), c.value("pbt")
    closing, opening = c.invested_capital("closing"), c.invested_capital("opening")
    c.require()
    nopat = _nopat(c, ebit, tax, pbt)
    avg = _average_capital(c, "Invested Capital", closing, opening)
    return nopat / avg * HUNDRED


@formula("F19", "Incremental ROIC", "profitability", "percent",
         "(NOPAT[t] - NOPAT[t-n]) / (Invested Capital[t] - Invested Capital[t-n]) x 100, "
         "n = window set per company (decision D7, pending; default 3 years)",
         ["EBIT, Tax Expense, Pre-Tax Income, debt, total equity and cash in years t and t-n"],
         "Year t-n missing: N/A. Change in invested capital zero: N/A. Change in invested capital negative or "
         "below the optional company threshold: calculated and flagged low confidence. Pre-tax income <= 0 in "
         "either year follows the F18 setting.",
         version="1.0",
         assumptions=("Invested capital is the closing balance of each year (financing approach, as F18)",
                      "NOPAT is built as in F18, using each year's own effective tax rate"))
def f19(c):
    n = c.dataset.settings.incremental_roic_years
    end, begin = c.fy, c.fy - n
    c.assume(f"Window n = {n} year(s) (company setting; decision D7 pending), comparing FY{begin} with FY{end}")
    legs = {}
    for y in (end, begin):
        sub = Context(c.dataset, y)
        ebit, tax, pbt = sub.ebit(), sub.value("tax_expense"), sub.value("pbt")
        ic = sub.invested_capital("closing")
        c.absorb(sub)
        legs[y] = (ebit, tax, pbt, ic)
    c.require()
    a, b = c.dataset.periods[end], c.dataset.periods[begin]
    if a.currency != b.currency:
        c.fail("na", "CURRENCY_MISMATCH", f"FY{begin} is in {b.currency} but FY{end} is in {a.currency}")
    gaps = [y for y in range(begin + 1, end) if y not in c.dataset.periods]
    if gaps:
        c.warn("No data for intermediate year(s): " + ", ".join(f"FY{y}" for y in gaps))
    nopat = {y: _nopat(c, *legs[y][:3], year=y) for y in (end, begin)}
    d_nopat = nopat[end] - nopat[begin]
    d_ic = legs[end][3] - legs[begin][3]
    c.step("Change in NOPAT", f"{nopat[end]} - {nopat[begin]}", d_nopat)
    c.step("Change in Invested Capital", f"{legs[end][3]} - {legs[begin][3]}", d_ic)
    if d_ic == 0:
        c.fail("na", "ZERO_DENOMINATOR", "Denominator is zero: change in Invested Capital over the window")
    if d_ic < 0:
        c.low_confidence.append("Invested capital fell over the window: the ratio relates a change in profit to a "
                                "reduction in capital and is not comparable with a conventional ROIC")
    floor = c.dataset.settings.incremental_roic_min_base_pct
    base = abs(legs[begin][3])
    if floor is not None and base > 0 and abs(d_ic) < base * floor / HUNDRED:
        c.low_confidence.append(f"The change in invested capital is below {floor}% of the starting invested capital "
                                "(a threshold set by the user for this company); small denominators make the ratio unstable")
    for reason in c.low_confidence:
        c.warn("Low confidence: " + reason)
    return d_nopat / d_ic * HUNDRED


# ============================ earnings quality (V2) ==========================
@formula("F8", "Sloan Accruals Ratio", "earnings_quality", "percent",
         "(Net Income - Operating Cash Flow) / Average Total Assets x 100",
         ["Net Income", "Operating Cash Flow", "Opening and closing Total Assets"],
         "Missing opening balance: N/A. Zero average total assets: N/A. Positive means earnings exceed operating cash flow.",
         assumptions=("Cash flow approach to accruals (net income less operating cash flow); the balance-sheet approach is not used",
                      "Total net income, consistent with total assets and total operating cash flow"))
def f8(c):
    ni, ocf = c.value("net_income"), c.value("ocf")
    avg = c.average_of("total_assets")
    c.require()
    accruals = ni - ocf
    c.step("Accruals", f"{ni} - {ocf}", accruals)
    return c.divide(accruals, avg, "Average Total Assets") * HUNDRED


# F10 is an alias of F8, not a second metric: evaluate("F10") returns the F8 result.
ALIASES = {"F10": "F8"}


@formula("F9", "Operating Cash Flow to Net Income", "earnings_quality", "multiple", "Operating Cash Flow / Net Income",
         ["Operating Cash Flow", "Net Income"], "Zero net income: N/A. Negative components flagged.",
         assumptions=("Total net income, consistent with total operating cash flow",))
def f9(c):
    ocf, ni = c.value("ocf"), c.value("net_income")
    c.require()
    result = c.divide(ocf, ni, "Net Income")
    if ni < 0 and ocf < 0:
        c.warn("Both Operating Cash Flow and Net Income are negative; the positive ratio is misleading")
    elif ni < 0:
        c.warn("Net Income is negative; the ratio is difficult to interpret")
    elif ocf < 0:
        c.warn("Operating cash flow is negative")
    return result


# ================================= leverage ==================================
@formula("F22", "Debt-to-Equity", "leverage", "multiple", "Total Debt / Shareholders' Equity",
         ["Total Debt", "Shareholders' Equity (parent)"], "Zero equity: N/A. Negative equity: N/M.")
def f22(c):
    debt = c.total_debt()
    eq = c.value("parent_equity")
    c.require()
    if eq < 0:
        c.fail("nm", "NEGATIVE_EQUITY", "Shareholders' equity is negative; debt-to-equity is not meaningful")
    return c.divide(debt, eq, "Shareholders' Equity")


@formula("F23", "Debt-to-Assets", "leverage", "multiple", "Total Debt / Total Assets",
         ["Total Debt", "Total Assets"], "Zero total assets: N/A.")
def f23(c):
    debt = c.total_debt()
    ta = c.value("total_assets")
    c.require()
    return c.divide(debt, ta, "Total Assets")


@formula("F25", "Interest Coverage", "leverage", "multiple", "EBIT / Gross Interest Expense",
         ["EBIT", "Interest Expense (gross)"], "Zero interest expense: N/A. Negative EBIT shown with warning.")
def f25(c):
    ebit = c.ebit()
    interest = c.value("interest_expense")
    c.require()
    result = c.divide(ebit, interest, "Interest Expense")
    if ebit < 0:
        c.warn("EBIT is negative: operating results do not cover interest")
    return result


@formula("F27", "Equity Ratio", "leverage", "multiple", "Shareholders' Equity / Total Assets",
         ["Shareholders' Equity (parent)", "Total Assets"], "Zero total assets: N/A. Negative equity shown with warning.",
         assumptions=("Equity Ratio and Debt-to-Assets need not sum to 100%: debt is not total liabilities",))
def f27(c):
    eq, ta = c.value("parent_equity"), c.value("total_assets")
    c.require()
    result = c.divide(eq, ta, "Total Assets")
    if eq < 0:
        c.warn("Shareholders' equity is negative")
    return result


@formula("F29", "Cash Flow to Total Debt", "leverage", "multiple", "Operating Cash Flow / Total Debt",
         ["Operating Cash Flow", "Total Debt"], "Zero debt: N/A. Negative OCF shown with warning.")
def f29(c):
    ocf = c.value("ocf")
    debt = c.total_debt()
    c.require()
    result = c.divide(ocf, debt, "Total Debt")
    if ocf < 0:
        c.warn("Operating cash flow is negative; the ratio does not indicate repayment capacity")
    return result


# ================================ efficiency =================================
@formula("F30", "Total Asset Turnover", "efficiency", "multiple", "Revenue / Average Total Assets",
         ["Revenue", "Opening and closing Total Assets"], "Missing opening balance: N/A. Zero average: N/A.")
def f30(c):
    rev = c.value("revenue")
    avg = c.average_of("total_assets")
    c.require()
    return c.divide(rev, avg, "Average Total Assets")


@formula("F31", "Inventory Turnover", "efficiency", "multiple", "COGS / Average Inventory",
         ["COGS", "Opening and closing Inventory"], "Zero average inventory or Not Applicable inventory: N/A.")
def f31(c):
    cogs = c.value("cogs")
    avg = c.average_of("inventory")
    c.require()
    return c.divide(cogs, avg, "Average Inventory")


RECEIVABLES_NOTE = ("Revenue is used as a proxy for Credit Sales; turnover may be overstated "
                    "when cash sales are material")


@formula("F32", "Receivables Turnover", "efficiency", "multiple", "Revenue (proxy for Credit Sales) / Average Trade Receivables",
         ["Revenue", "Opening and closing Trade Receivables"], "Zero average receivables: N/A.",
         assumptions=(RECEIVABLES_NOTE,))
def f32(c):
    rev = c.value("revenue")
    avg = c.average_of("trade_receivables")
    c.require()
    return c.divide(rev, avg, "Average Trade Receivables")


def _purchases_checked(c, purchases):
    if purchases < 0 or (purchases == 0 and c.method != "Purchases of Stock-in-Trade (reported)"):
        c.fail("na", "NON_POSITIVE_PURCHASES", "Credit purchases are zero or negative; the measure cannot be calculated")


@formula("F33", "Payables Turnover", "efficiency", "multiple", "Credit Purchases / Average Trade Payables",
         ["Purchases of Stock-in-Trade, or COGS and inventory", "Opening and closing Trade Payables"],
         "Method hierarchy: reported purchases (if suitable), estimate, COGS proxy. Zero average payables: N/A.")
def f33(c):
    purchases = c.credit_purchases()
    avg = c.average_of("trade_payables")
    c.require()
    _purchases_checked(c, purchases)
    return c.divide(purchases, avg, "Average Trade Payables")


def _dio(c, inv_avg, cogs):
    return c.divide(inv_avg, cogs, "COGS") * DAYS


def _dso(c, ar_avg, rev):
    return c.divide(ar_avg, rev, "Revenue") * DAYS


def _dpo(c, ap_avg, purchases):
    _purchases_checked(c, purchases)
    return c.divide(ap_avg, purchases, "Credit Purchases") * DAYS


@formula("F35", "Days Inventory Outstanding", "efficiency", "days", "(Average Inventory / COGS) x 365",
         ["Opening and closing Inventory", "COGS"], "Zero COGS: N/A.")
def f35(c):
    avg, cogs = c.average_of("inventory"), c.value("cogs")
    c.require()
    return _dio(c, avg, cogs)


@formula("F36", "Days Sales Outstanding", "efficiency", "days", "(Average Trade Receivables / Revenue) x 365",
         ["Opening and closing Trade Receivables", "Revenue"], "Zero revenue: N/A.",
         assumptions=(RECEIVABLES_NOTE,))
def f36(c):
    avg, rev = c.average_of("trade_receivables"), c.value("revenue")
    c.require()
    return _dso(c, avg, rev)


@formula("F37", "Days Payables Outstanding", "efficiency", "days", "(Average Trade Payables / Credit Purchases) x 365",
         ["Opening and closing Trade Payables", "Credit purchases (same method as F33)"], "Zero or negative purchases: N/A.")
def f37(c):
    avg = c.average_of("trade_payables")
    purchases = c.credit_purchases()
    c.require()
    return _dpo(c, avg, purchases)


@formula("F34", "Cash Conversion Cycle", "efficiency", "days", "DIO + DSO - DPO",
         ["Inputs of F35, F36 and F37"], "Any component unavailable: N/A.",
         assumptions=(RECEIVABLES_NOTE, "A lower or negative cycle is not automatically better or worse"))
def f34(c):
    inv, cogs = c.average_of("inventory"), c.value("cogs")
    ar, rev = c.average_of("trade_receivables"), c.value("revenue")
    ap = c.average_of("trade_payables")
    purchases = c.credit_purchases()
    c.require()
    dio, dso, dpo = _dio(c, inv, cogs), _dso(c, ar, rev), _dpo(c, ap, purchases)
    c.step("DIO (F35)", f"{inv} / {cogs} x 365", dio, "days")
    c.step("DSO (F36)", f"{ar} / {rev} x 365", dso, "days")
    c.step("DPO (F37)", f"{ap} / {purchases} x 365", dpo, "days")
    return dio + dso - dpo


# ================================= cash flow =================================
def _ocf_over(c, key, label, pct=False):
    ocf, den = c.value("ocf"), c.value(key)
    c.require()
    result = c.divide(ocf, den, label)
    if ocf < 0:
        c.warn("Operating cash flow is negative")
    return result * HUNDRED if pct else result


@formula("F63", "Operating Cash Flow Margin", "cashflow", "percent", "Operating Cash Flow / Revenue x 100",
         ["Operating Cash Flow", "Revenue"], "Zero revenue: N/A. Negative OCF preserved.")
def f63(c):
    return _ocf_over(c, "revenue", "Revenue", True)


@formula("F64", "Free Cash Flow Margin", "cashflow", "percent", "(OCF - CapEx) / Revenue x 100",
         ["Operating Cash Flow", "CapEx", "Revenue"], "Zero revenue: N/A. Negative FCF preserved.")
def f64(c):
    fcf, rev = c.fcf(), c.value("revenue")
    c.require()
    result = c.divide(fcf, rev, "Revenue") * HUNDRED
    if fcf < 0:
        c.warn("Free cash flow is negative")
    return result


@formula("F65", "Free Cash Flow Conversion", "cashflow", "multiple", "Free Cash Flow / Net Income",
         ["Operating Cash Flow", "CapEx", "Net Income"], "Zero net income: N/A. Negative components flagged.",
         assumptions=("Total net income, consistent with total operating cash flow",))
def f65(c):
    fcf, ni = c.fcf(), c.value("net_income")
    c.require()
    result = c.divide(fcf, ni, "Net Income")
    if fcf < 0 and ni < 0:
        c.warn("Both Free Cash Flow and Net Income are negative; the positive ratio is misleading")
    elif ni < 0:
        c.warn("Net Income is negative; the ratio is difficult to interpret")
    elif fcf < 0:
        c.warn("Free cash flow is negative")
    return result


@formula("F66", "CapEx to Operating Cash Flow", "cashflow", "percent", "Capital Expenditure / Operating Cash Flow x 100",
         ["CapEx", "Operating Cash Flow"], "Zero OCF: N/A. Negative OCF shown with warning.")
def f66(c):
    capex, ocf = c.value("capex"), c.value("ocf")
    c.require()
    result = c.divide(capex, ocf, "Operating Cash Flow") * HUNDRED
    if ocf < 0:
        c.warn("Operating cash flow is negative; the percentage does not show the share of cash flow reinvested")
    return result


def _ocf_over_average(c, key, label):
    """OCF over the AVERAGE of opening and closing balances (decision D1, option a).

    Consistent with F15-F18. With no opening balance (no prior year and no explicit opening balance)
    the result is N/A: the closing balance is never substituted.
    """
    ocf = c.value("ocf")
    avg = c.average_of(key)
    c.require()
    result = c.divide(ocf, avg, f"Average {label}")
    if ocf < 0:
        c.warn("Operating cash flow is negative")
    return result


@formula("F67", "OCF to Current Liabilities", "cashflow", "multiple",
         "Operating Cash Flow / Average Current Liabilities",
         ["Operating Cash Flow", "Opening and closing Current Liabilities"],
         "Missing opening balance: N/A. Zero average: N/A.", version="1.1",
         assumptions=("Average of opening and closing Current Liabilities (basis changed from closing in V1.1; decision D1)",))
def f67(c):
    return _ocf_over_average(c, "current_liabilities", "Current Liabilities")


@formula("F68", "OCF to Total Assets", "cashflow", "multiple", "Operating Cash Flow / Average Total Assets",
         ["Operating Cash Flow", "Opening and closing Total Assets"],
         "Missing opening balance: N/A. Zero average: N/A.", version="1.1",
         assumptions=("Average of opening and closing Total Assets (basis changed from closing in V1.1; decision D1)",))
def f68(c):
    return _ocf_over_average(c, "total_assets", "Total Assets")


@formula("F69", "OCF to Capital Expenditure", "cashflow", "multiple", "Operating Cash Flow / Capital Expenditure",
         ["Operating Cash Flow", "CapEx"], "Zero CapEx: N/A. Negative OCF preserved.")
def f69(c):
    return _ocf_over(c, "capex", "Capital Expenditure")


# ================================== growth ===================================
def cagr(begin: Decimal | None, end: Decimal | None, years: int) -> Decimal:
    """Generic CAGR as a fraction. Raises Unavailable per the V1 policy."""
    if begin is None or end is None:
        raise Unavailable("na", "MISSING_INPUT", "Missing beginning or ending value")
    if years < 2:
        raise Unavailable("na", "INSUFFICIENT_SPAN", "CAGR requires a span of at least 2 years")
    if begin <= 0:
        raise Unavailable("nm", "NON_POSITIVE_BEGIN", "Beginning value is zero or negative")
    if end <= 0:
        raise Unavailable("nm", "NON_POSITIVE_END", "Ending value is zero or negative")
    with localcontext() as ctx:
        ctx.prec = 34
        ratio = end / begin
        if ratio == 1:
            return Decimal(0)
        return (ratio.ln() / Decimal(years)).exp() - 1


def _cagr_formula(c: Context, label: str, getter):
    start, end = c.start_year, c.fy
    if start is None or end is None or end - start < 2:
        c.fail("na", "INSUFFICIENT_SPAN", "CAGR requires a span of at least 2 years")
    first, last = getter(start), getter(end)
    c.require()
    a, b = c.dataset.periods[start], c.dataset.periods[end]
    if a.currency != b.currency:
        c.fail("na", "CURRENCY_MISMATCH", f"FY{start} is in {a.currency} but FY{end} is in {b.currency}")
    gaps = [y for y in range(start + 1, end) if y not in c.dataset.periods]
    if gaps:
        c.warn("No data for intermediate year(s): " + ", ".join(f"FY{y}" for y in gaps))
    if a.period_end and b.period_end and a.period_end.month != b.period_end.month:
        c.warn("Financial year-end month changed between the endpoints")
    if label == "EBITDA" and any(a.declaration(k) != b.declaration(k) for k in ("ebit_method", "ebit_other_income")):
        c.warn("EBIT definition differs between the beginning and ending years")
    c.step("Number of years (n)", f"{end} - {start}", Decimal(end - start), "number")
    c.assume(f"{label} compared between FY{start} and FY{end}")
    return cagr(first, last, end - start) * HUNDRED


CAGR_EDGE = "Span under 2 years or missing value: N/A. Beginning or ending value <= 0: N/M."


@formula("F40", "Revenue CAGR", "growth", "percent", "(Ending Revenue / Beginning Revenue)^(1/n) - 1",
         ["Revenue at both endpoints"], CAGR_EDGE, scope="cagr")
def f40(c):
    return _cagr_formula(c, "Revenue", lambda y: c.value("revenue", y))


@formula("F41", "Net Income CAGR", "growth", "percent", "(Ending Net Income / Beginning Net Income)^(1/n) - 1",
         ["Net Income at both endpoints"], CAGR_EDGE, scope="cagr", assumptions=("Total net income",))
def f41(c):
    return _cagr_formula(c, "Net Income", lambda y: c.value("net_income", y))


@formula("F42", "EPS CAGR", "growth", "percent", "(Ending EPS / Beginning EPS)^(1/n) - 1",
         ["EPS at both endpoints (company setting: diluted or basic)"], CAGR_EDGE, scope="cagr",
         assumptions=("EPS is not adjusted for splits or bonus issues; enter restated EPS where applicable",))
def f42(c):
    basis = c.dataset.settings.eps_basis
    c.assume(f"{basis.title()} EPS is used (company setting)")
    return _cagr_formula(c, f"{basis.title()} EPS", lambda y: c.value(f"eps_{basis}", y))


@formula("F43", "EBITDA CAGR", "growth", "percent", "(Ending EBITDA / Beginning EBITDA)^(1/n) - 1",
         ["EBIT and D&A at both endpoints"], CAGR_EDGE, scope="cagr")
def f43(c):
    return _cagr_formula(c, "EBITDA", c.ebitda)


# ================================= valuation =================================
def _need_period(c):
    c.period(c.fy)
    c.check_market_vs_financials()


@formula("F47", "Price-to-Earnings", "valuation", "multiple", "Market Capitalization / Net Income",
         ["Market Capitalization", "Net Income (parent-attributable)"], "Net income <= 0: N/A.", scope="valuation")
def f47(c):
    _need_period(c)
    mc = c.market_value("market_cap", "Market Capitalization")
    ni = c.net_income_parent()
    c.require()
    if ni <= 0:
        c.fail("na", "NON_POSITIVE_EARNINGS", "Net Income is zero or negative; P/E is not shown")
    pref = c.dataset.periods[c.fy].get("preferred_dividends").amount
    if pref and pref > 0:
        c.warn("Preference dividends are not deducted from Net Income")
    return mc / ni


@formula("F48", "Forward P/E", "valuation", "multiple", "Current Share Price / Expected EPS",
         ["Share Price", "Expected EPS (estimate)"], "Expected EPS <= 0: N/A.", scope="valuation",
         assumptions=("Expected EPS is an external estimate or user projection, NOT reported historical data",))
def f48(c):
    price = c.market_value("share_price", "Share Price")
    eps = c.market_value("expected_eps", "Expected EPS")
    c.require()
    c.estimated = True
    if eps <= 0:
        c.fail("na", "NON_POSITIVE_EARNINGS", "Expected EPS is zero or negative; Forward P/E is not shown")
    return price / eps


@formula("F49", "Price-to-Book", "valuation", "multiple", "Market Capitalization / Shareholders' Equity",
         ["Market Capitalization", "Shareholders' Equity (parent)"], "Equity <= 0: N/A.", scope="valuation")
def f49(c):
    _need_period(c)
    mc = c.market_value("market_cap", "Market Capitalization")
    eq = c.value("parent_equity")
    c.require()
    if eq <= 0:
        c.fail("na", "NON_POSITIVE_EQUITY", "Shareholders' equity is zero or negative; P/B is not meaningful")
    pref = c.dataset.periods[c.fy].get("preference_capital").amount
    if pref and pref > 0:
        c.warn("Shareholders' equity is not adjusted for preference capital")
    return mc / eq


def _enterprise_value(c):
    mc = c.market_value("market_cap", "Market Capitalization")
    debt = c.total_debt()
    pref = c.value("preference_capital", nil_if_na=True)
    nci = c.value("minority_interest", nil_if_na=True)
    cash = c.value("cash")
    if any(x is None for x in (mc, debt, pref, nci, cash)):
        return None
    ev = mc + debt + pref + nci - cash
    c.step("Enterprise Value", f"{mc} + {debt} + {pref} + {nci} - {cash}", ev)
    return ev


@formula("F50", "Enterprise Value", "valuation", "currency",
         "Market Cap + Total Debt + Preferred Equity + Minority Interest - Cash and Cash Equivalents",
         ["Market Capitalization", "Total Debt", "Preference capital", "Minority interest", "Cash"],
         "Missing component: N/A. Negative EV shown with warning.", scope="valuation")
def f50(c):
    _need_period(c)
    ev = _enterprise_value(c)
    c.require()
    if ev < 0:
        c.warn("Enterprise Value is negative")
    return ev


@formula("F51", "EV/EBITDA", "valuation", "multiple", "Enterprise Value / EBITDA",
         ["Enterprise Value components", "EBITDA"], "EBITDA <= 0: N/A.", scope="valuation")
def f51(c):
    _need_period(c)
    ev = _enterprise_value(c)
    ebitda = c.ebitda()
    c.require()
    if ebitda <= 0:
        c.fail("na", "NON_POSITIVE_EBITDA", "EBITDA is zero or negative; EV/EBITDA is not shown")
    if ev < 0:
        c.warn("Enterprise Value is negative")
    return ev / ebitda


@formula("F55", "Earnings Yield", "valuation", "percent", "Net Income / Market Capitalization x 100",
         ["Net Income (parent-attributable)", "Market Capitalization"],
         "Zero market cap: N/A. Negative earnings give a negative yield with a warning.", scope="valuation")
def f55(c):
    _need_period(c)
    mc = c.market_value("market_cap", "Market Capitalization")
    ni = c.net_income_parent()
    c.require()
    result = c.divide(ni, mc, "Market Capitalization") * HUNDRED
    if ni < 0:
        c.warn("Net Income is negative: the negative yield reflects a loss and is not a valuation multiple")
    return result


# ============================ shares and payout (V2) =========================
# IDs F76 to F79 were assigned by the builder to the four measures the Build Plan describes (share count,
# payout, retention, Higgins sustainable growth). The methodology document was not available to confirm them.
@formula("F76", "Change in Shares Outstanding", "shareholder", "percent",
         "(Shares Outstanding[t] - Shares Outstanding[t-1]) / Shares Outstanding[t-1] x 100",
         ["Total Shares Outstanding, closing, this year and the prior year"],
         "Prior year missing or zero: N/A. Not adjusted for splits or bonus issues.",
         assumptions=("Splits and bonus issues change the share count without raising capital and are not adjusted",))
def f76(c):
    now_ = c.value("shares_outstanding")
    before = c.value("shares_outstanding", c.fy - 1, role="opening")
    c.assume(f"Opening share count is the closing Total Shares Outstanding of FY{c.fy - 1}")
    c.require()
    change = c.divide(now_ - before, before, "Shares Outstanding (prior year)") * HUNDRED
    c.step("Change in shares", f"{now_} - {before}", now_ - before, "shares")
    return change


def _payout_inputs(c):
    ni = c.net_income_parent()
    div = c.value("dividends_paid")
    c.require()
    if ni <= 0:
        c.fail("na", "NON_POSITIVE_EARNINGS", "Net Income is zero or negative; payout and retention are not shown")
    pref = c.dataset.periods[c.fy].get("preferred_dividends").amount
    if pref and pref > 0:
        c.warn("Dividends Paid may include preferred dividends; they are not separated")
    c.assume("Dividends Paid is the amount in the period's own statements and may relate partly to the prior year's profit")
    return ni, div


@formula("F77", "Dividend Payout Ratio", "shareholder", "percent", "Dividends Paid / Net Income (parent) x 100",
         ["Dividends Paid", "Net Income (parent-attributable)"], "Net income <= 0: N/A.")
def f77(c):
    ni, div = _payout_inputs(c)
    result = div / ni * HUNDRED
    if div > ni:
        c.warn("Dividends paid exceed net income")
    return result


@formula("F78", "Retention Ratio", "shareholder", "percent", "(Net Income - Dividends Paid) / Net Income x 100",
         ["Dividends Paid", "Net Income (parent-attributable)"],
         "Net income <= 0: N/A. Negative when dividends exceed net income (warned).")
def f78(c):
    ni, div = _payout_inputs(c)
    retained = ni - div
    c.step("Retained earnings for the year", f"{ni} - {div}", retained)
    if retained < 0:
        c.warn("Dividends paid exceed net income: retention is negative")
    return retained / ni * HUNDRED


@formula("F79", "Sustainable Growth Rate (Higgins)", "shareholder", "percent",
         "b x ROE / (1 - b x ROE); b = retention ratio; ROE = Net Income (parent) / CLOSING Shareholders' Equity",
         ["Net Income (parent-attributable)", "Dividends Paid", "Closing parent equity"],
         "Net income <= 0: N/A. Closing equity <= 0 or 1 - b x ROE <= 0: N/M.",
         assumptions=("Higgins form: ROE is measured on closing equity, so b x ROE / (1 - b x ROE) equals retained earnings divided by "
                      "OPENING equity when retained earnings are the only change in equity",
                      "This ROE uses closing equity and therefore differs from F16, which uses average equity",
                      "Growth is the rate at which equity grows from retention alone; it is not a forecast"))
def f79(c):
    ni, div = _payout_inputs(c)
    equity = c.value("parent_equity")
    c.require()
    if equity <= 0:
        c.fail("nm", "NON_POSITIVE_EQUITY", "Closing shareholders' equity is zero or negative; the Higgins form is not meaningful")
    b = (ni - div) / ni
    roe = ni / equity
    c.step("Retention ratio b", f"({ni} - {div}) / {ni}", b, "multiple")
    c.step("ROE on closing equity", f"{ni} / {equity}", roe, "multiple")
    denominator = 1 - b * roe
    if denominator <= 0:
        c.fail("nm", "NON_POSITIVE_DENOMINATOR", "1 - b x ROE is zero or negative; the Higgins form is not meaningful")
    if b < 0:
        c.warn("Dividends paid exceed net income: retention is negative and equity shrinks")
    return b * roe / denominator * HUNDRED


# ================================ evaluation =================================
def format_value(value: Decimal, unit: str, currency: str = "") -> str:
    if unit == "percent":
        return f"{fixed(value, 2)}%"
    if unit == "multiple":
        return f"{fixed(value, 2)}x"
    if unit == "days":
        return f"{fixed(value, 1)} days"
    return f"{currency} {fixed(value, 0)}".strip()


INDUSTRY_BLOCKED = ("bank", "nbfc", "insurance")


def evaluate(formula_id: str, dataset, fiscal_year: int | None, *, start_year: int | None = None,
             market=None) -> dict:
    """Run one formula and return its fully traceable result."""
    formula_id = ALIASES.get(formula_id, formula_id)
    f = REGISTRY[formula_id]
    c = Context(dataset, fiscal_year, start_year, market)
    for a in f.assumptions:
        c.assume(a)
    status, value, reason, code = "ok", None, None, None
    with localcontext() as dc:
        dc.prec = 34
        try:
            if dataset.settings.industry_class in INDUSTRY_BLOCKED and f.category != "statement" and f.id != "FCF":
                c.fail("na", "UNSUPPORTED_INDUSTRY",
                       "V1 ratios are designed for non-financial operating companies and are not applied to "
                       "banks, NBFCs or insurers")
            value = f.fn(c)
        except Unavailable as e:
            status, reason, code, value = e.status, e.reason, e.code, None
    p = dataset.periods.get(fiscal_year)
    if p is not None:
        currency = p.currency
    else:
        currency = market.currency if market else ""
    if value is not None:
        with localcontext() as dc:
            dc.prec = 80
            value = value.quantize(Decimal("1e-10"), rounding=ROUND_HALF_UP)
    return {
        "formula_id": f.id, "name": f.name, "category": f.category, "expression": f.expression,
        "formula_version": f.version, "unit": f.unit, "currency": currency,
        "fiscal_year": fiscal_year, "start_year": start_year if f.scope == "cagr" else None,
        "basis": dataset.basis, "status": status,
        "value": None if value is None else str(value),
        "display": format_value(value, f.unit, currency) if value is not None else {"na": "N/A", "nm": "N/M"}[status],
        "reason": reason, "reason_code": code, "estimated": c.estimated, "method": c.method,
        "low_confidence": bool(c.low_confidence), "low_confidence_reasons": list(c.low_confidence),
        "inputs": c.inputs, "steps": c.steps, "assumptions": c.assumptions, "warnings": c.warnings,
    }
