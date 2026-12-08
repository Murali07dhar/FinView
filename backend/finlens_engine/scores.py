"""V2.0 scores and decompositions: Altman Z'' / Z, Piotroski F-Score, Beneish M-Score, DuPont (3 and 5 factor).

Rules that apply to everything here (Build Plan, ground rules):
  * No composite or blended score, no verdict colours, no buy/sell language. A score panel shows the number, the
    component inputs behind it and a plain-language account of what moved.
  * Missing is never zero. A component or signal that cannot be evaluated is reported as such; the score is N/A
    (Altman, Beneish, DuPont) or "x of 9 evaluable" (Piotroski). Nothing is imputed.
  * Zone names exist only for Altman, and only from his published boundaries. Piotroski is the raw 0 to 9 count
    (decision D5, pending: the three-band labels are not used). Beneish shows the raw score only until the owner
    sets a cutoff (decision D4).
  * Banks, NBFCs and insurers: withheld, as the ratios are.
  * Variant gating uses the manufacturer flag and listing status from the company profile (requirement 1.1.6).
    Neither is ever inferred; if one is not set the Altman result says so.

Every result carries the same fields as a formula result (formula_id, version, inputs, steps, assumptions,
warnings, status, reason) so it opens in the same trace drawer.
"""
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP, localcontext
from fractions import Fraction
from typing import Callable

from .context import Context, Unavailable
from .formulas import INDUSTRY_BLOCKED
from .numfmt import fixed

HUNDRED = Decimal(100)
TEN_PLACES = Decimal("1e-10")
SCORE_VERSION = "1.0"


@dataclass(frozen=True)
class ScoreDef:
    id: str
    name: str
    kind: str                 # score | decomposition
    variant: str
    unit: str                 # score | percent
    expression: str
    inputs: tuple[str, ...]
    edge_cases: str
    citation: str
    fn: Callable
    uses_market: bool = False
    version: str = SCORE_VERSION
    assumptions: tuple[str, ...] = ()

    def meta(self) -> dict:
        return {"id": self.id, "name": self.name, "kind": self.kind, "variant": self.variant, "unit": self.unit,
                "expression": self.expression, "inputs": list(self.inputs), "edge_cases": self.edge_cases,
                "citation": self.citation, "version": self.version, "uses_market": self.uses_market,
                "assumptions": list(self.assumptions), "category": self.kind}


SCORES: dict[str, ScoreDef] = {}


def score(id, name, kind, variant, unit, expression, inputs, edge_cases, citation, **kw):
    def register(fn):
        if id in SCORES:
            raise ValueError(f"Duplicate score id {id}")
        SCORES[id] = ScoreDef(id, name, kind, variant, unit, expression, tuple(inputs), edge_cases, citation, fn, **kw)
        return fn
    return register


# ------------------------------------------------------------------ helpers
def q10(x: Decimal) -> Decimal:
    with localcontext() as dc:
        dc.prec = 80
        return x.quantize(TEN_PLACES, rounding=ROUND_HALF_UP)


def frac_to_decimal(f: Fraction, places_prec: int = 60) -> Decimal:
    with localcontext() as dc:
        dc.prec = places_prec
        return Decimal(f.numerator) / Decimal(f.denominator)


def _try(dataset, year, fn):
    """Run fn(context for `year`) on a fresh context. Returns (value, context, Unavailable | None)."""
    c = Context(dataset, year)
    try:
        return fn(c), c, None
    except Unavailable as e:
        return None, c, e


@dataclass
class StoredAverage:
    key: str
    fiscal_year: int
    opening: Decimal | None
    closing: Decimal | None
    average: Decimal | None
    trace: Context


def stored_average(dataset, key: str, fiscal_year: int) -> StoredAverage:
    """The ONE average of a balance (opening and closing) per company-year.

    DuPont three-factor and five-factor both read this stored value, so the chain reconciles exactly:
    the same Decimal objects are used for the asset turnover, the equity multiplier and the ROE they multiply to.
    """
    cache = dataset.__dict__.setdefault("_stored_averages", {})
    k = (key, fiscal_year)
    if k not in cache:
        t = Context(dataset, fiscal_year)
        closing, opening = t.balance(key, "closing"), t.balance(key, "opening")
        avg = None
        with localcontext() as dc:
            dc.prec = 34
            avg = t.average({"total_assets": "Total Assets", "parent_equity": "Shareholders' Equity"}.get(key, key),
                            opening, closing)
        cache[k] = StoredAverage(key, fiscal_year, opening, closing, avg, t)
    return cache[k]


def _component(cid, label, formula, value, unit="multiple", weight=None, status="ok", reason=None):
    return {"id": cid, "label": label, "formula": formula, "unit": unit, "status": status, "reason": reason,
            "value": None if value is None else str(q10(value)), "weight": None if weight is None else str(weight),
            "contribution": None if (value is None or weight is None) else str(q10(value * weight))}


def _zone(value: Decimal, lower: str, upper: str, source: str) -> dict:
    lo, hi = Decimal(lower), Decimal(upper)
    # Altman's published inequalities are strict at both ends, so a value exactly on a boundary is in the grey zone.
    name = "Safe zone" if value > hi else "Distress zone" if value < lo else "Grey zone"
    return {"name": name, "lower": lower, "upper": upper, "source": source}


# ---------------------------------------------------------------- gating
def gate(score_id: str, dataset) -> tuple[str, str, bool] | None:
    """(reason code, reason, withheld) when a score does not apply to this company, else None."""
    s = dataset.settings
    if s.industry_class in INDUSTRY_BLOCKED:
        return ("UNSUPPORTED_INDUSTRY",
                "Scores are designed for non-financial operating companies and are withheld for banks, NBFCs and insurers", True)
    if score_id not in ("ALTMAN_Z2", "ALTMAN_Z"):
        return None
    flag, listing = s.manufacturer_flag, s.listing_status
    if not flag:
        return ("NOT_CLASSIFIED", "The manufacturer flag is not set on the company profile. The Altman variant is chosen "
                "from it and is never inferred", False)
    if score_id == "ALTMAN_Z2":
        if flag == "non_manufacturer":
            return None
        if not listing:
            return ("NOT_CLASSIFIED", "The listing status is not set on the company profile, so it cannot be decided "
                    "whether the original Altman Z or another variant applies to this manufacturer", False)
        if listing == "listed":
            return ("VARIANT_NOT_APPLICABLE", "Altman Z'' is for non-manufacturers and non-public firms. This company is a "
                    "listed manufacturer: the original Altman Z applies instead", False)
        return ("VARIANT_OUT_OF_SCOPE", "This is a private manufacturer. Altman Z' (the variant for private manufacturers) "
                "is not in scope (decision D6, pending), and Z'' is not applied to it", False)
    # ALTMAN_Z
    if flag == "non_manufacturer":
        return ("VARIANT_NOT_APPLICABLE", "The original Altman Z is for public manufacturers only. This company is a "
                "non-manufacturer: Altman Z'' applies instead", False)
    if not listing:
        return ("NOT_CLASSIFIED", "The listing status is not set on the company profile; the original Altman Z needs a "
                "listed manufacturer", False)
    if listing != "listed":
        return ("VARIANT_OUT_OF_SCOPE", "The original Altman Z is for public manufacturers only. This manufacturer is not "
                "listed, and Altman Z' for private manufacturers is not in scope (decision D6, pending)", False)
    return None


# ============================ Altman ==========================================
@score("ALTMAN_Z2", "Altman Z''-Score", "score", "Non-manufacturers and non-public firms (Altman Z'')", "score",
       "Z'' = 6.56 X1 + 3.26 X2 + 6.72 X3 + 1.05 X4; X1 = (Current Assets - Current Liabilities) / Total Assets; "
       "X2 = Retained Earnings / Total Assets; X3 = EBIT / Total Assets; X4 = Shareholders' Equity / Total Liabilities",
       ["Current Assets", "Current Liabilities", "Total Assets", "Retained Earnings", "EBIT", "Total Liabilities",
        "Shareholders' Equity (parent)"],
       "Any input missing or a zero denominator: N/A. Zones: above 2.60 safe, 1.10 to 2.60 grey, below 1.10 distress "
       "(a value exactly on a boundary is grey). Withheld for banks, NBFCs and insurers.",
       "Altman's published Z''-score; coefficients and zone boundaries as published. Confirm against the source before relying on them.",
       assumptions=("Year-end balances are used, as in the published model",
                    "Book equity is shareholders' equity attributable to the parent (app decision #28); minority interest is not added",
                    "Altman's own zone names are used; no other label is applied"))
def altman_z2(c, out):
    ca, cl, ta = c.value("current_assets"), c.value("current_liabilities"), c.value("total_assets")
    re_, ebit = c.value("retained_earnings"), c.ebit()
    tl, eq = c.value("total_liabilities"), c.value("parent_equity")
    c.require()
    wc = ca - cl
    c.step("Working capital", f"{ca} - {cl}", wc)
    x = [c.divide(wc, ta, "Total Assets"), c.divide(re_, ta, "Total Assets"), c.divide(ebit, ta, "Total Assets"),
         c.divide(eq, tl, "Total Liabilities")]
    w = [Decimal("6.56"), Decimal("3.26"), Decimal("6.72"), Decimal("1.05")]
    labels = [("X1", "Working capital / total assets", "(CA - CL) / TA"), ("X2", "Retained earnings / total assets", "RE / TA"),
              ("X3", "EBIT / total assets", "EBIT / TA"), ("X4", "Shareholders' equity / total liabilities", "Equity / TL")]
    out["components"] = [_component(i, lab, f, v, weight=wt) for (i, lab, f), v, wt in zip(labels, x, w)]
    total = sum((v * wt for v, wt in zip(x, w)), Decimal(0))
    out["zone"] = _zone(total, "1.10", "2.60", "Altman's published Z'' boundaries")
    if tl < 0 or ta < 0:
        c.warn("Total liabilities or total assets is negative; review the inputs")
    return total


@score("ALTMAN_Z", "Altman Z-Score", "score", "Public manufacturers (original Altman Z)", "score",
       "Z = 1.2 X1 + 1.4 X2 + 3.3 X3 + 0.6 X4 + 1.0 X5; X1..X3 as Z''; X4 = Market Capitalization / Total Liabilities; "
       "X5 = Revenue / Total Assets",
       ["Current Assets", "Current Liabilities", "Total Assets", "Retained Earnings", "EBIT", "Total Liabilities", "Revenue",
        "Market Capitalization"],
       "Needs market capitalisation (entered, never derived); applies to the valuation year only. Any input missing or a zero "
       "denominator: N/A. Zones: above 2.99 safe, 1.81 to 2.99 grey, below 1.81 distress (a value exactly on a boundary is grey).",
       "Altman's original published Z-score (1968); coefficients and zone boundaries as published. Confirm against the source before relying on them.",
       uses_market=True,
       assumptions=("Year-end balances are used, as in the published model",
                    "Market capitalisation is the single dated figure entered by the user, combined with annual figures",
                    "Altman's own zone names are used; no other label is applied"))
def altman_z(c, out):
    c.period(c.fy)
    c.check_market_vs_financials()
    ca, cl, ta = c.value("current_assets"), c.value("current_liabilities"), c.value("total_assets")
    re_, ebit = c.value("retained_earnings"), c.ebit()
    tl, rev = c.value("total_liabilities"), c.value("revenue")
    mc = c.market_value("market_cap", "Market Capitalization")
    c.require()
    wc = ca - cl
    c.step("Working capital", f"{ca} - {cl}", wc)
    x = [c.divide(wc, ta, "Total Assets"), c.divide(re_, ta, "Total Assets"), c.divide(ebit, ta, "Total Assets"),
         c.divide(mc, tl, "Total Liabilities"), c.divide(rev, ta, "Total Assets")]
    w = [Decimal("1.2"), Decimal("1.4"), Decimal("3.3"), Decimal("0.6"), Decimal("1.0")]
    labels = [("X1", "Working capital / total assets", "(CA - CL) / TA"), ("X2", "Retained earnings / total assets", "RE / TA"),
              ("X3", "EBIT / total assets", "EBIT / TA"), ("X4", "Market capitalisation / total liabilities", "MC / TL"),
              ("X5", "Revenue / total assets", "Revenue / TA")]
    out["components"] = [_component(i, lab, f, v, weight=wt) for (i, lab, f), v, wt in zip(labels, x, w)]
    total = sum((v * wt for v, wt in zip(x, w)), Decimal(0))
    out["zone"] = _zone(total, "1.81", "2.99", "Altman's published Z boundaries")
    return total


# ============================ Piotroski =======================================
PIOTROSKI_SIGNALS = (
    ("P1", "Net income positive", "ROA > 0 (sign of net income)"),
    ("P2", "Operating cash flow positive", "CFO > 0"),
    ("P3", "ROA higher than last year", "ROA[t] > ROA[t-1], ROA = Net Income / opening Total Assets"),
    ("P4", "Operating cash flow above net income", "CFO > Net Income (same scaling as ROA)"),
    ("P5", "Lower long-term leverage", "Long-Term Borrowings / average Total Assets lower than last year"),
    ("P6", "Higher current ratio", "Current Ratio[t] > Current Ratio[t-1]"),
    ("P7", "No increase in shares outstanding", "Shares Outstanding[t] <= Shares Outstanding[t-1]"),
    ("P8", "Higher gross margin", "Gross Margin[t] > Gross Margin[t-1]"),
    ("P9", "Higher asset turnover", "Revenue / opening Total Assets higher than last year"),
)


def _val(label, value, unit="currency"):
    return {"label": label, "value": None if value is None else str(value), "unit": unit}


def _p1(c):
    ni = c.value("net_income")
    c.require()
    return ni > 0, "Net income is positive" if ni > 0 else "Net income is not positive", [_val("Net income", ni)]


def _p2(c):
    ocf = c.value("ocf")
    c.require()
    return ocf > 0, "Operating cash flow is positive" if ocf > 0 else "Operating cash flow is not positive", [_val("Operating cash flow", ocf)]


def _roa_pair(c):
    """ROA (net income / opening total assets) for this year and last."""
    prev = Context(c.dataset, c.fy - 1)
    legs = []
    for ctx in (c, prev):
        legs.append((ctx.value("net_income"), ctx.balance("total_assets", "opening")))
    c.absorb(prev)
    c.require()
    return [c.divide(ni, ta0, "opening Total Assets") for ni, ta0 in legs], legs


def _p3(c):
    (now_, before), legs = _roa_pair(c)
    c.assume("ROA uses opening total assets (the published Piotroski definition), so this signal needs an opening balance "
             "for this year and for last year")
    return now_ > before, f"ROA {fixed(now_ * HUNDRED, 2)}% vs {fixed(before * HUNDRED, 2)}% last year", [
        _val(f"ROA FY{c.fy}", q10(now_ * HUNDRED), "percent"), _val(f"ROA FY{c.fy - 1}", q10(before * HUNDRED), "percent")]


def _p4(c):
    ocf, ni = c.value("ocf"), c.value("net_income")
    c.require()
    return ocf > ni, ("Operating cash flow is above net income" if ocf > ni else "Operating cash flow is not above net income"), [
        _val("Operating cash flow", ocf), _val("Net income", ni)]


def _p5(c):
    prev = Context(c.dataset, c.fy - 1)
    legs = []
    for ctx in (c, prev):
        legs.append((ctx.value("lt_borrowings", nil_if_na=True), ctx.average_of("total_assets")))
    c.absorb(prev)
    c.require()
    now_, before = [c.divide(d, a, "average Total Assets") for d, a in legs]
    c.assume("Long-term debt is the Long-Term Borrowings line (current portion excluded unless the dataset declares it inside it)")
    return now_ < before, f"Long-term debt / average assets {fixed(now_, 4)} vs {fixed(before, 4)} last year", [
        _val(f"Leverage FY{c.fy}", q10(now_), "ratio"), _val(f"Leverage FY{c.fy - 1}", q10(before), "ratio")]


def _p6(c):
    prev = Context(c.dataset, c.fy - 1)
    legs = [(ctx.value("current_assets"), ctx.value("current_liabilities")) for ctx in (c, prev)]
    c.absorb(prev)
    c.require()
    now_, before = [c.divide(a, l, "Current Liabilities") for a, l in legs]
    return now_ > before, f"Current ratio {fixed(now_, 3)} vs {fixed(before, 3)} last year", [
        _val(f"Current ratio FY{c.fy}", q10(now_), "ratio"), _val(f"Current ratio FY{c.fy - 1}", q10(before), "ratio")]


def _p7(c):
    now_ = c.value("shares_outstanding")
    before = c.value("shares_outstanding", c.fy - 1, role="opening")
    c.require()
    c.warn("Share splits and bonus issues raise the share count without new capital and are not adjusted")
    return now_ <= before, ("Shares outstanding did not increase" if now_ <= before else "Shares outstanding increased"), [
        _val(f"Shares FY{c.fy}", now_, "shares"), _val(f"Shares FY{c.fy - 1}", before, "shares")]


def _p8(c):
    prev = Context(c.dataset, c.fy - 1)
    legs = [(ctx.value("revenue"), ctx.value("cogs")) for ctx in (c, prev)]
    c.absorb(prev)
    c.require()
    now_, before = [c.divide(r - k, r, "Revenue") * HUNDRED for r, k in legs]
    return now_ > before, f"Gross margin {fixed(now_, 2)}% vs {fixed(before, 2)}% last year", [
        _val(f"Gross margin FY{c.fy}", q10(now_), "percent"), _val(f"Gross margin FY{c.fy - 1}", q10(before), "percent")]


def _p9(c):
    prev = Context(c.dataset, c.fy - 1)
    legs = [(ctx.value("revenue"), ctx.balance("total_assets", "opening")) for ctx in (c, prev)]
    c.absorb(prev)
    c.require()
    now_, before = [c.divide(r, a, "opening Total Assets") for r, a in legs]
    return now_ > before, f"Revenue / opening assets {fixed(now_, 3)} vs {fixed(before, 3)} last year", [
        _val(f"Turnover FY{c.fy}", q10(now_), "ratio"), _val(f"Turnover FY{c.fy - 1}", q10(before), "ratio")]


_PIOTROSKI_FNS = {"P1": _p1, "P2": _p2, "P3": _p3, "P4": _p4, "P5": _p5, "P6": _p6, "P7": _p7, "P8": _p8, "P9": _p9}


@score("PIOTROSKI_F", "Piotroski F-Score", "score", "Nine signals, raw count 0 to 9", "score",
       "Number of the nine published signals that pass: " + "; ".join(f"{i} {rule}" for i, _, rule in PIOTROSKI_SIGNALS),
       ["Net Income", "Operating Cash Flow", "Total Assets (opening and closing, this year and last)", "Long-Term Borrowings",
        "Current Assets and Liabilities (two years)", "Total Shares Outstanding (two years)", "Revenue and COGS (two years)"],
       "Each signal is pass, fail or not evaluable. A signal that cannot be evaluated is never scored as a fail: the result "
       "then reads 'x of 9 evaluable'. All nine not evaluable: N/A. Two financial years are needed; signals P3, P5 and P9 "
       "also need an opening balance for last year.",
       "Piotroski (2000), Journal of Accounting Research. Raw 0 to 9 only; the popular three-band labels are not used "
       "(decision D5, pending).",
       assumptions=("No band labels are applied: the count is shown with the inputs behind each signal",))
def piotroski(c, out):
    signals = []
    for sid, name, rule in PIOTROSKI_SIGNALS:
        value, sub, err = _try(c.dataset, c.fy, _PIOTROSKI_FNS[sid])
        c.absorb(sub, problems=False)
        if err is not None:
            signals.append({"id": sid, "name": name, "rule": rule, "status": "not_evaluable", "detail": None,
                            "reason": err.reason, "values": []})
        else:
            passed, detail, values = value
            signals.append({"id": sid, "name": name, "rule": rule, "status": "pass" if passed else "fail",
                            "detail": detail, "reason": None, "values": values})
    out["signals"] = signals
    evaluable = [s for s in signals if s["status"] != "not_evaluable"]
    passed = sum(1 for s in evaluable if s["status"] == "pass")
    out.update(evaluable=len(evaluable), passed=passed)
    if not evaluable:
        c.fail("na", "NO_SIGNAL_EVALUABLE", "None of the nine signals can be evaluated: " + "; ".join(
            sorted({s["reason"] for s in signals})))
    if len(evaluable) == 9:
        out["display"] = f"{passed} of 9"
        out["extreme_note"] = ("All nine signals pass." if passed == 9 else "No signal passes." if passed == 0 else None)
    else:
        out["display"] = f"{passed} pass · {len(evaluable)} of 9 evaluable"
        c.warn(f"Only {len(evaluable)} of 9 signals could be evaluated; the count is not comparable with a full nine-signal score "
               "and missing signals are not scored as fails")
        out["extreme_note"] = (f"Every evaluable signal passes ({len(evaluable)} of 9 evaluable)." if passed == len(evaluable)
                               else "No evaluable signal passes." if passed == 0 else None)
    c.step("Signals passed", f"{passed} of {len(evaluable)} evaluable", Decimal(passed), "number")
    return Decimal(passed)


# ============================ Beneish =========================================
def _pair(c):
    prev = Context(c.dataset, c.fy - 1)
    return prev


def _ratio_pair(c, getter):
    """(this-year ratio, last-year ratio) where getter(ctx) returns a Decimal or None, then divides."""
    prev = _pair(c)
    legs = [getter(c), getter(prev)]
    c.absorb(prev)
    c.require()
    return legs


def _bi_dsri(c):
    a, b = _ratio_pair(c, lambda x: (x.value("trade_receivables"), x.value("revenue")))
    return c.divide(c.divide(*a, "Revenue"), c.divide(*b, "Revenue (prior year)"), "prior-year receivables / revenue")


def _bi_gmi(c):
    a, b = _ratio_pair(c, lambda x: (x.value("revenue"), x.value("cogs")))
    gm = lambda r, k: c.divide(r - k, r, "Revenue")
    return c.divide(gm(*b), gm(*a), "current-year gross margin")


def _bi_aqi(c):
    a, b = _ratio_pair(c, lambda x: (x.value("current_assets"), x.value("net_ppe"), x.value("total_assets")))
    aq = lambda ca, ppe, ta: 1 - c.divide(ca + ppe, ta, "Total Assets")
    return c.divide(aq(*a), aq(*b), "prior-year asset quality (1 - (current assets + net PP&E) / total assets)")


def _bi_sgi(c):
    a, b = _ratio_pair(c, lambda x: x.value("revenue"))
    return c.divide(a, b, "prior-year Revenue")


def _bi_depi(c):
    a, b = _ratio_pair(c, lambda x: (x.da(x.fy), x.value("net_ppe")))
    rate = lambda d, ppe: c.divide(d, d + ppe, "depreciation + net PP&E")
    return c.divide(rate(*b), rate(*a), "current-year depreciation rate")


def _bi_sgai(c):
    a, b = _ratio_pair(c, lambda x: (x.value("sga"), x.value("revenue")))
    return c.divide(c.divide(*a, "Revenue"), c.divide(*b, "Revenue (prior year)"), "prior-year SG&A / revenue")


def _bi_lvgi(c):
    a, b = _ratio_pair(c, lambda x: (x.value("current_liabilities"), x.value("lt_borrowings", nil_if_na=True), x.value("total_assets")))
    lev = lambda cl, ltd, ta: c.divide(cl + ltd, ta, "Total Assets")
    return c.divide(lev(*a), lev(*b), "prior-year leverage")


def _bi_tata(c):
    ni, ocf, ta = c.value("net_income"), c.value("ocf"), c.value("total_assets")
    c.require()
    return c.divide(ni - ocf, ta, "Total Assets")


BENEISH_INDICES = (
    ("DSRI", "Days sales in receivables index", "(Receivables/Revenue)[t] / (Receivables/Revenue)[t-1]", Decimal("0.920"), _bi_dsri),
    ("GMI", "Gross margin index", "Gross Margin[t-1] / Gross Margin[t]", Decimal("0.528"), _bi_gmi),
    ("AQI", "Asset quality index", "[1 - (CA + net PP&E)/TA][t] / [1 - (CA + net PP&E)/TA][t-1]", Decimal("0.404"), _bi_aqi),
    ("SGI", "Sales growth index", "Revenue[t] / Revenue[t-1]", Decimal("0.892"), _bi_sgi),
    ("DEPI", "Depreciation index", "[D/(D + net PP&E)][t-1] / [D/(D + net PP&E)][t]", Decimal("0.115"), _bi_depi),
    ("SGAI", "SG&A index", "(SG&A/Revenue)[t] / (SG&A/Revenue)[t-1]", Decimal("-0.172"), _bi_sgai),
    ("LVGI", "Leverage index", "[(CL + LT debt)/TA][t] / [(CL + LT debt)/TA][t-1]", Decimal("-0.327"), _bi_lvgi),
    ("TATA", "Total accruals to total assets", "(Net Income - Operating Cash Flow) / Total Assets[t]", Decimal("4.679"), _bi_tata),
)
BENEISH_INTERCEPT = Decimal("-4.84")


@score("BENEISH_M", "Beneish M-Score", "score", "Eight-variable model", "score",
       "M = -4.84 + 0.920 DSRI + 0.528 GMI + 0.404 AQI + 0.892 SGI + 0.115 DEPI - 0.172 SGAI + 4.679 TATA - 0.327 LVGI",
       ["Trade Receivables, Revenue, COGS, Current Assets, Net PP&E, Total Assets, D&A, SG&A, Current Liabilities, "
        "Long-Term Borrowings (this year and last)", "Net Income and Operating Cash Flow (this year)"],
       "Any of the eight indices unavailable (missing input, zero denominator, no prior year): N/A, with each reason. "
       "The raw score is shown without a verdict until the owner sets a cutoff (decision D4).",
       "Beneish (1999), Financial Analysts Journal. Coefficients as published; not re-estimated for this market or sector.",
       assumptions=("TATA uses total net income as a documented proxy for income from continuing operations: the application has "
                    "no continuing-operations field, so one-off and discontinued items are not removed",
                    "DEPI uses depreciation and amortisation (P&L, else the cash flow add-back) where the model uses depreciation",
                    "AQI treats current assets and net PP&E as the 'hard' assets; other long-term investments are not separated"))
def beneish(c, out):
    comps, unavailable, values = [], [], {}
    for code, label, formula, weight, fn in BENEISH_INDICES:
        value, sub, err = _try(c.dataset, c.fy, fn)
        c.absorb(sub, problems=False)
        if err is not None:
            comps.append(_component(code, label, formula, None, weight=weight, status="na", reason=err.reason))
            unavailable.append(f"{code}: {err.reason}")
        else:
            comps.append(_component(code, label, formula, value, weight=weight))
            values[code] = value
    out["components"] = comps
    if unavailable:
        c.fail("na", "INDEX_UNAVAILABLE", "; ".join(unavailable))
    total = BENEISH_INTERCEPT + sum((values[code] * weight for code, _, _, weight, _ in BENEISH_INDICES), Decimal(0))
    c.step("Intercept", str(BENEISH_INTERCEPT), BENEISH_INTERCEPT, "number")
    cutoff = c.dataset.settings.beneish_cutoff
    if cutoff is not None:
        out["cutoff"] = {"value": str(cutoff), "relation": "above" if total > cutoff else "not above",
                         "note": "A cutoff set by the owner for this installation (decision D4). It is shown as the owner's "
                                 "setting, not as a statistical finding about this company."}
    c.warn("TATA uses total net income as a proxy for income from continuing operations")
    return total


# ============================ DuPont ==========================================
def _dupont_base(c):
    ni = c.net_income_parent()
    rev = c.value("revenue")
    ta, eq = stored_average(c.dataset, "total_assets", c.fy), stored_average(c.dataset, "parent_equity", c.fy)
    c.absorb(ta.trace)
    c.absorb(eq.trace)
    return ni, rev, ta, eq


def _dupont_checks(c, ni, rev, ta, eq):
    c.require()
    if eq.opening <= 0 or eq.closing <= 0:
        c.fail("nm", "NON_POSITIVE_EQUITY",
               "Opening or closing shareholders' equity is zero or negative; a conventional ROE decomposition is not meaningful")
    if ta.average <= 0:
        c.fail("na", "NON_POSITIVE_DENOMINATOR", "Average total assets is zero or negative")
    if rev == 0:
        c.fail("na", "ZERO_DENOMINATOR", "Denominator is zero: Revenue")


def _dupont_finish(c, out, factors, ni, eq):
    """factors: list of (id, label, formula, Fraction, unit). Reconciles the product exactly to NI / average equity."""
    product = Fraction(1)
    for f in factors:
        product *= f[3]
    exact = Fraction(ni) / Fraction(eq.average)
    if product != exact:      # algebraically impossible; a guard against a future edit breaking the chain
        raise AssertionError("DuPont factors do not multiply to net income / average equity")
    comps = []
    for cid, label, formula, fr, unit in factors:
        v = frac_to_decimal(fr) * (HUNDRED if unit == "percent" else 1)
        comps.append(_component(cid, label, formula, v, unit=unit))
    roe = frac_to_decimal(exact) * HUNDRED
    out["components"] = comps
    out["reconciliation"] = {
        "statement": "Product of the factors = Net income (parent) / Average shareholders' equity",
        "exact": True, "net_income": str(ni), "average_equity": str(eq.average),
        "average_total_assets": None, "roe_percent": str(q10(roe)), "residual": "0"}
    c.step("Average total assets (stored once for this year)", f"{stored_average(c.dataset, 'total_assets', c.fy).opening} and "
           f"{stored_average(c.dataset, 'total_assets', c.fy).closing}", stored_average(c.dataset, "total_assets", c.fy).average)
    c.step("Average shareholders' equity (stored once for this year)", f"{eq.opening} and {eq.closing}", eq.average)
    out["reconciliation"]["average_total_assets"] = str(stored_average(c.dataset, "total_assets", c.fy).average)
    return roe


@score("DUPONT_3", "DuPont analysis, three-factor", "decomposition", "Net margin x asset turnover x equity multiplier", "percent",
       "ROE = (Net Income / Revenue) x (Revenue / Average Total Assets) x (Average Total Assets / Average Shareholders' Equity); "
       "Net Income and equity are parent-attributable, as in F16",
       ["Net Income (parent-attributable)", "Revenue", "Opening and closing Total Assets", "Opening and closing parent equity"],
       "Missing input or opening balance: N/A. Zero revenue or non-positive average assets: N/A. Opening or closing equity "
       "<= 0: N/M (as F16). The factors multiply exactly to Net Income / Average Equity (the residual is shown as zero).",
       "DuPont identity. Reconciles to F16 by construction; asset turnover equals F30.",
       assumptions=("Net margin here is parent-attributable net income over revenue; on a consolidated basis with minority "
                    "interest it differs from F14, which uses total net income",
                    "The averages of total assets and equity are computed once per company-year and shared by every factor"))
def dupont3(c, out):
    ni, rev, ta, eq = _dupont_base(c)
    _dupont_checks(c, ni, rev, ta, eq)
    F = Fraction
    factors = [("NPM", "Net profit margin (parent)", "Net income / Revenue", F(ni) / F(rev), "percent"),
               ("AT", "Asset turnover", "Revenue / Average total assets", F(rev) / F(ta.average), "multiple"),
               ("EM", "Equity multiplier", "Average total assets / Average equity", F(ta.average) / F(eq.average), "multiple")]
    return _dupont_finish(c, out, factors, ni, eq)


@score("DUPONT_5", "DuPont analysis, five-factor", "decomposition",
       "Tax burden x interest burden x EBIT margin x asset turnover x equity multiplier", "percent",
       "ROE = (Net Income / PBT) x (PBT / EBIT) x (EBIT / Revenue) x (Revenue / Average Total Assets) x "
       "(Average Total Assets / Average Shareholders' Equity)",
       ["Net Income (parent-attributable)", "Pre-Tax Income", "EBIT", "Revenue", "Opening and closing Total Assets",
        "Opening and closing parent equity"],
       "Missing input or opening balance: N/A. Zero pre-tax income, EBIT, revenue or non-positive average assets: N/A. "
       "Opening or closing equity <= 0: N/M. The five factors multiply exactly to Net Income / Average Equity.",
       "DuPont identity (five-factor extension). The factors multiply to the same ROE as the three-factor form and F16.",
       assumptions=("On a consolidated basis the tax burden is parent-attributable net income over total pre-tax income, so it "
                    "also absorbs minority interest",
                    "EBIT follows the dataset's declared EBIT method (see D03)",
                    "The averages of total assets and equity are computed once per company-year and shared by every factor"))
def dupont5(c, out):
    ni, rev, ta, eq = _dupont_base(c)
    pbt, ebit = c.value("pbt"), c.ebit()
    _dupont_checks(c, ni, rev, ta, eq)
    if pbt == 0:
        c.fail("na", "ZERO_DENOMINATOR", "Denominator is zero: Pre-Tax Income")
    if ebit == 0:
        c.fail("na", "ZERO_DENOMINATOR", "Denominator is zero: EBIT")
    if pbt < 0:
        c.warn("Pre-tax income is negative: the tax burden (net income / pre-tax income) divides a loss by a loss and is "
               "not comparable with a profitable year")
    F = Fraction
    factors = [("TB", "Tax burden", "Net income / Pre-tax income", F(ni) / F(pbt), "multiple"),
               ("IB", "Interest burden", "Pre-tax income / EBIT", F(pbt) / F(ebit), "multiple"),
               ("OM", "EBIT margin", "EBIT / Revenue", F(ebit) / F(rev), "percent"),
               ("AT", "Asset turnover", "Revenue / Average total assets", F(rev) / F(ta.average), "multiple"),
               ("EM", "Equity multiplier", "Average total assets / Average equity", F(ta.average) / F(eq.average), "multiple")]
    return _dupont_finish(c, out, factors, ni, eq)


# ============================ evaluation ======================================
def _display(d: ScoreDef, value: Decimal) -> str:
    return f"{fixed(value, 2)}%" if d.unit == "percent" else fixed(value, 2)


def _signed(x: Decimal, places=2) -> str:
    return ("+" if x > 0 else "") + fixed(x, places)


def _driver(d: ScoreDef, cur: dict, prev: dict | None, fy: int) -> str | None:
    """Plain-language account of what moved since last year. Descriptive only: no good or bad."""
    if cur["status"] != "ok":
        return None
    if prev is None:
        return f"No FY{fy - 1} data to compare with, so no movement is described."
    if prev["status"] != "ok":
        return f"FY{fy - 1} could not be calculated ({prev['reason']}), so no movement is described."
    if d.id == "PIOTROSKI_F":
        before = {s["id"]: s["status"] for s in prev["signals"]}
        changes = [f"{s['name']}: {before[s['id']].replace('_', ' ')} to {s['status'].replace('_', ' ')}"
                   for s in cur["signals"] if before.get(s["id"]) != s["status"]]
        head = f"Count {prev['display']} in FY{fy - 1}, {cur['display']} in FY{fy}."
        return head + (" Signals that changed: " + "; ".join(changes) + "." if changes else " No signal changed.")
    a, b = Decimal(prev["value"]), Decimal(cur["value"])
    move = "rose" if b > a else "fell" if b < a else "did not change"
    unit = "%" if d.unit == "percent" else ""
    head = f"{d.name} {move} from {fixed(a, 2)}{unit} in FY{fy - 1} to {fixed(b, 2)}{unit} in FY{fy}"
    head += f" ({_signed(b - a)}{' pp' if d.unit == 'percent' else ''})." if b != a else "."
    pc = {x["id"]: x for x in prev["components"]}
    parts = []
    if d.kind == "decomposition":
        for x in cur["components"]:
            o = pc.get(x["id"])
            if o and o["value"] is not None and x["value"] is not None:
                oa, nb = Decimal(o["value"]), Decimal(x["value"])
                u, places = ("%", 2) if x["unit"] == "percent" else ("x", 3)
                verb = "rose" if nb > oa else "fell" if nb < oa else "was unchanged"
                parts.append(f"{x['label']} {verb} ({fixed(oa, places)}{u} to {fixed(nb, places)}{u})")
        return head + " Factor by factor: " + "; ".join(parts) + "."
    moves = []
    for x in cur["components"]:
        o = pc.get(x["id"])
        if o and o["contribution"] is not None and x["contribution"] is not None:
            moves.append((abs(Decimal(x["contribution"]) - Decimal(o["contribution"])), x, o))
    moves.sort(key=lambda m: m[0], reverse=True)
    for delta, x, o in moves[:2]:
        if delta == 0:
            continue
        oa, nb = Decimal(o["contribution"]), Decimal(x["contribution"])
        parts.append(f"{x['id']} ({x['label']}) contributed {fixed(nb, 2)} versus {fixed(oa, 2)} "
                     f"({_signed(nb - oa)})")
    return head + (" Largest movements in weighted contribution: " + "; ".join(parts) + "." if parts else "")


def evaluate_score(score_id: str, dataset, fiscal_year: int, market=None, valuation_year: int | None = None,
                   _with_driver: bool = True) -> dict:
    d = SCORES[score_id]
    c = Context(dataset, fiscal_year, market=market)
    for a in d.assumptions:
        c.assume(a)
    out: dict = {}
    status, value, reason, code, withheld, gated = "ok", None, None, None, False, False
    with localcontext() as dc:
        dc.prec = 34
        try:
            g = gate(score_id, dataset)
            if g is not None:
                gated, withheld = True, g[2]
                c.fail("na", g[0], g[1])
            if d.uses_market:
                if market is None:
                    c.fail("na", "NO_MARKET_DATA", "Missing market data: Market Capitalization")
                if fiscal_year != valuation_year:
                    c.fail("na", "MARKET_YEAR", "Market capitalisation is one dated figure and is applied to the valuation year "
                           f"only (FY{valuation_year}); other years are N/A")
            value = d.fn(c, out)
        except Unavailable as e:
            status, reason, code, value = e.status, e.reason, e.code, None
    p = dataset.periods.get(fiscal_year)
    currency = p.currency if p else (market.currency if market else "")
    if value is not None:
        value = q10(value)
    result = {
        "formula_id": d.id, "name": d.name, "category": d.kind, "kind": d.kind, "variant": d.variant,
        "expression": d.expression, "formula_version": d.version, "unit": d.unit, "currency": currency,
        "fiscal_year": fiscal_year, "start_year": None, "basis": dataset.basis, "status": status,
        "value": None if value is None else str(value),
        "display": (out.get("display") or _display(d, value)) if value is not None else {"na": "N/A", "nm": "N/M"}[status],
        "reason": reason, "reason_code": code, "estimated": c.estimated, "method": None,
        "low_confidence": False, "low_confidence_reasons": [],
        "gated": gated, "withheld": withheld, "citation": d.citation,
        "inputs": c.inputs, "steps": c.steps, "assumptions": c.assumptions, "warnings": c.warnings,
        "components": out.get("components", []), "signals": out.get("signals", []),
        "zone": out.get("zone") if status == "ok" else None,
        "reconciliation": out.get("reconciliation") if status == "ok" else None,
        "cutoff": out.get("cutoff") if status == "ok" else None,
        "extreme_note": out.get("extreme_note") if status == "ok" else None,
        "evaluable": out.get("evaluable"), "passed": out.get("passed"), "driver": None,
    }
    if _with_driver and status == "ok":
        prev = None
        if (fiscal_year - 1) in dataset.periods:
            prev = evaluate_score(score_id, dataset, fiscal_year - 1, market, valuation_year, _with_driver=False)
        result["driver"] = _driver(d, result, prev, fiscal_year)
    return result


def evaluate_scores(dataset, years: list[int], market=None, valuation_year: int | None = None) -> list[dict]:
    return [{**d.meta(), "results": {str(y): evaluate_score(sid, dataset, y, market, valuation_year) for y in years}}
            for sid, d in SCORES.items()]
