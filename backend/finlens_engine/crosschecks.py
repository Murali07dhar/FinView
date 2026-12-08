"""Data-quality cross-checks. They only ever produce warnings: nothing here changes, rejects or
overwrites a figure the user entered.

Every tolerance is an explicit, configurable setting (see Tolerances). The defaults are working
choices for catching entry mistakes, NOT accounting standards, and are listed for approval in
docs/DECISIONS.md.
"""
import math
from dataclasses import dataclass
from decimal import Decimal

from .units import multiplier

# Powers of ten that correspond to the units the application offers.
_UNIT_NAMES = {3: "thousands", 5: "lakhs", 6: "millions", 7: "crores", 9: "billions"}


@dataclass(frozen=True)
class Tolerances:
    # Accounting identities (balance sheet, gross profit, PBT - tax = net income): a difference is
    # flagged when it exceeds the SMALLER of these two, so rounding of whole-number figures is
    # tolerated on large balance sheets while a gap that is large relative to a small company's
    # figures, or to a large reporting unit (billions), is not hidden.
    abs_units: Decimal = Decimal(1)               # reporting units
    identity_rel: Decimal = Decimal("0.005")      # share of the reference figure (0.5%)
    # EBIT may legitimately differ from PBT + finance costs (- other income) because of exceptional
    # items, associates and presentation, so only material differences are flagged.
    ebit_rel: Decimal = Decimal("0.02")
    # Share counts change between a balance sheet date and a market date (splits, bonus issues,
    # buybacks), so the market-capitalisation identity is deliberately loose: it is meant to catch
    # unit mistakes, which are off by factors of 10 or more.
    market_cap_rel: Decimal = Decimal("0.10")
    # EPS x weighted shares versus net income, on top of the rounding implied by how the entered
    # figures were written (EPS to 2 decimals, whole-number net income, ...).
    eps_rel: Decimal = Decimal("0.05")


DEFAULT = Tolerances()


def _fmt(d: Decimal) -> str:
    return f"{d.quantize(Decimal('0.01')):,}" if abs(d) < 1000 else f"{d.quantize(Decimal(1)):,}"


def identity_allowance(reference: Decimal, tol: Tolerances) -> Decimal:
    """Largest difference (in reporting units) that is not flagged."""
    return min(tol.abs_units, tol.identity_rel * abs(reference))


def identity_note(allowed: Decimal, reference_label: str, tol: Tolerances) -> str:
    pct = (tol.identity_rel * 100).normalize()
    return f"allowed difference {_fmt(allowed)}: the smaller of {tol.abs_units} reporting unit(s) and {pct:f}% of {reference_label}"


def factor_hint(ratio: Decimal) -> str:
    """If two figures that should agree differ by (almost) a power of ten, say so: that is the
    signature of a unit mistake."""
    if ratio <= 0:
        return ""
    k = math.log10(float(ratio))
    n = round(k)
    if n == 0 or abs(k - n) > 0.05:
        return ""
    name = _UNIT_NAMES.get(abs(n))
    return (f" The two figures differ by almost exactly a factor of {10 ** abs(n):,}"
            + (f" (the size of one {name[:-1] if name.endswith('s') else name} step)" if name else "")
            + ", which usually means a unit was declared wrongly (for example an amount entered in one unit but "
              "declared in another). Check the reporting unit, the share-count unit and the market-cap unit.")


def _places(d: Decimal) -> int:
    return max(0, -d.as_tuple().exponent) if isinstance(d.as_tuple().exponent, int) else 0


def entered_rounding(d: Decimal, unit_size: Decimal = Decimal(1)) -> Decimal:
    """Half a unit in the last digit the user typed, in absolute terms."""
    return Decimal("0.5") * Decimal(10) ** -_places(d) * unit_size


# ------------------------------------------------------------------ EBIT
def ebit_check(ebit, pbt, interest, other_income, treatment: str, tol: Tolerances) -> list[str]:
    """Compare ENTERED EBIT with what the statement components imply. `treatment` is the user's
    declaration of whether the entered EBIT includes Other Income. Amounts are in one reporting unit."""
    if None in (ebit, pbt, interest):
        return []
    including = pbt + interest
    excluding = None if other_income is None else pbt + interest - other_income
    candidates = {"included": [("PBT + finance costs", including)],
                  "excluded": [("PBT + finance costs - Other Income", excluding)],
                  "not_stated": [("PBT + finance costs - Other Income", excluding), ("PBT + finance costs", including)]}
    options = [(label, v) for label, v in candidates.get(treatment, candidates["not_stated"]) if v is not None]
    if not options:
        return []
    ok = []
    for label, implied in options:
        allowed = max(tol.abs_units, tol.ebit_rel * max(abs(ebit), abs(implied)))
        if abs(ebit - implied) <= allowed:
            ok.append(label)
    if ok:
        return []
    label, implied = min(options, key=lambda o: abs(ebit - o[1]))
    diff = ebit - implied
    ref = max(abs(ebit), abs(implied))
    share = "" if ref == 0 else f" ({abs(diff) / ref * 100:.1f}% of the larger figure)"
    return [f"Entered EBIT {_fmt(ebit)} differs from {label} = {_fmt(implied)} by {_fmt(diff)}{share}; only differences "
            f"above {tol.ebit_rel * 100:.0f}% are flagged. This can be legitimate (exceptional items, share of associates, "
            "interest income netted in finance costs, a different presentation). The entered EBIT is used as entered; "
            "check the declaration of whether it includes Other Income."]


# ------------------------------------------------------------------ EPS x shares versus net income
def eps_check(label: str, eps: Decimal, shares: Decimal, net_income: Decimal, income_label: str,
              unit: str, share_unit: str, tol: Tolerances) -> list[str]:
    """EPS x weighted-average shares should reproduce the net income it was computed from.
    eps is per share; shares are in `share_unit`; net_income is in `unit`."""
    shares_abs = shares * multiplier(share_unit)
    if shares_abs == 0:
        return []
    income_abs = net_income * multiplier(unit)
    implied = eps * shares_abs
    allowed = (tol.eps_rel * max(abs(income_abs), abs(implied))
               + entered_rounding(eps) * shares_abs + entered_rounding(net_income, multiplier(unit)))
    if abs(income_abs - implied) <= allowed:
        return []
    ratio = abs(income_abs / implied) if implied != 0 else Decimal(0)
    return [f"{label} x weighted average shares = {_fmt(implied)} (absolute), but {income_label} is {_fmt(income_abs)} "
            f"(absolute): a difference of {_fmt(income_abs - implied)}, more than the allowed {_fmt(allowed)} "
            f"({tol.eps_rel * 100:.0f}% plus the rounding of the figures as typed)." + factor_hint(ratio)]


# ------------------------------------------------------------------ market capitalisation
def market_checks(market, period, tol: Tolerances) -> list[dict]:
    """Checks that market data and one annual period are mutually consistent. Returns
    [{"code", "level": "warning" | "info", "message"}]. Missing inputs give an info note, never an error."""
    out: list[dict] = []
    if market is None or period is None:
        return out

    def add(code, level, message):
        out.append({"code": code, "level": level, "message": message})

    if market.currency != period.currency:
        add("MARKET_CURRENCY", "info", f"Market data is in {market.currency} and FY{period.fiscal_year} statements are in "
            f"{period.currency}; the market capitalisation check was not performed.")
        return out
    shares = period.get("shares_outstanding").amount
    if market.market_cap is None or market.share_price is None:
        add("MARKET_CAP_NOT_CHECKED", "info", "Market capitalisation was not cross-checked because the market data lacks "
            + ("a share price." if market.share_price is None else "a market capitalisation."))
    elif shares is None or shares <= 0:
        add("MARKET_CAP_NOT_CHECKED", "info", f"Market capitalisation was not cross-checked because Total Shares Outstanding "
            f"is not recorded for FY{period.fiscal_year}.")
    else:
        declared = market.market_cap * multiplier(market.market_cap_unit)
        implied = market.share_price * shares * multiplier(period.share_unit)
        if implied > 0:
            allowed = tol.market_cap_rel * max(declared, implied)
            if abs(declared - implied) > allowed:
                ratio = declared / implied if declared > 0 else Decimal(0)
                add("MARKET_CAP_MISMATCH", "warning",
                    f"Market capitalisation {_fmt(market.market_cap)} {market.market_cap_unit} = {_fmt(declared)} (absolute), but "
                    f"share price {_fmt(market.share_price)} x {_fmt(shares)} {period.share_unit} shares (FY{period.fiscal_year} "
                    f"period end) = {_fmt(implied)} (absolute). They differ by {_fmt(declared - implied)}, more than the "
                    f"allowed {tol.market_cap_rel * 100:.0f}% of the larger figure. Share counts do change between a balance "
                    f"sheet date and a market date (splits, bonus issues, buybacks)." + factor_hint(ratio)
                    + " The figures were not changed.")
    return out
