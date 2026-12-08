"""Validation and parsing rules shared by manual entry and spreadsheet import."""
import re
from datetime import date
from decimal import Decimal

from .crosschecks import DEFAULT, Tolerances, ebit_check, eps_check, identity_allowance, identity_note
from .fields import BASES, DATA_NATURES, DECLARATIONS, FIELD_MAP, VALUE_STATUSES
from .units import UNIT_MULTIPLIERS, multiplier

MAX_ABS = Decimal("1e18")
_NUMBER = re.compile(
    r"^-?("
    r"\d+"                                  # 1234567
    r"|\d{1,3}(,\d{3})+"                    # 1,234,567
    r"|\d{1,2}(,\d{2})*,\d{3}"              # 12,34,567 (Indian grouping)
    r")(\.\d{1,6})?$", re.ASCII)
_STATUS_WORDS = {
    "": "missing", "missing": "missing",
    "na": "not_applicable", "n/a": "not_applicable", "not applicable": "not_applicable",
    "nm": "not_meaningful", "n/m": "not_meaningful", "not meaningful": "not_meaningful",
}


def parse_amount(text: str) -> Decimal:
    t = text.strip().replace("−", "-")
    if t.startswith("(") and t.endswith(")"):
        t = "-" + t[1:-1].strip()
    if not _NUMBER.match(t):
        raise ValueError(f"'{text}' is not a valid number")
    d = Decimal(t.replace(",", ""))
    if abs(d) >= MAX_ABS:
        raise ValueError("Number is out of range")
    return d


def parse_cell(text: str) -> dict:
    """Spreadsheet cell syntax: blank = missing, NA, NM, 123, or 'E:123' for an estimate."""
    t = (text or "").strip()
    if t.lower() in _STATUS_WORDS:
        return {"status": _STATUS_WORDS[t.lower()], "amount": None}
    if t.lower().startswith("e:"):
        return {"status": "estimated", "amount": str(parse_amount(t[2:]))}
    return {"status": "value", "amount": str(parse_amount(t))}


def _issue(field, message):
    return {"field": field, "message": message}


def _parse_date(raw, field, errors) -> date | None:
    if raw in (None, ""):
        return None
    try:
        if not re.match(r"^\d{4}-\d{2}-\d{2}$", str(raw).strip(), re.ASCII):
            raise ValueError
        return date.fromisoformat(str(raw).strip())
    except ValueError:
        errors.append(_issue(field, "Use the date format YYYY-MM-DD"))
        return None


def validate_dataset(meta: dict, values: dict, today: date | None = None, tolerances: Tolerances | None = None):
    """Return (clean_meta, clean_values, errors, warnings).

    `values` maps field key -> {"status": ..., "amount": str|None, "note": str}.
    Omitted fields are Missing. Nothing is ever defaulted to zero.
    """
    today = today or date.today()
    errors: list[dict] = []
    warnings: list[dict] = []
    m: dict = {}

    def integer(key, required):
        raw = meta.get(key)
        if raw in (None, ""):
            if required:
                errors.append(_issue(key, "Required"))
            return None
        try:
            text = str(raw).strip()
            if not text.isascii():
                raise ValueError(text)            # Arabic-Indic, full-width and other non-ASCII digits are not accepted
            n = int(text)
        except ValueError:
            errors.append(_issue(key, "Must be a whole year, e.g. 2025"))
            return None
        if not 1900 <= n <= 2100:
            errors.append(_issue(key, "Year must be between 1900 and 2100"))
            return None
        return n

    m["fiscal_year"] = integer("fiscal_year", True)
    m["filing_vintage"] = integer("filing_vintage", False)
    for key, allowed in (("basis", BASES), ("unit", tuple(UNIT_MULTIPLIERS)),
                         ("share_unit", tuple(UNIT_MULTIPLIERS)), ("data_nature", DATA_NATURES)):
        raw = str(meta.get(key) or "").strip().lower()
        if raw not in allowed:
            errors.append(_issue(key, f"Required. One of: {', '.join(allowed)}"))
        m[key] = raw
    cur = str(meta.get("currency") or "").strip().upper()
    if not re.match(r"^[A-Z]{3}$", cur):
        errors.append(_issue("currency", "Required 3-letter currency code, e.g. INR"))
    m["currency"] = cur
    for key, limit in (("source_ref", 500), ("change_note", 1000)):
        m[key] = str(meta.get(key) or "").strip()
        if len(m[key]) > limit:
            errors.append(_issue(key, f"Maximum {limit} characters"))
    if not m["source_ref"]:
        errors.append(_issue("source_ref", "Source document or filing reference is required"))
    m["filing_date"] = _parse_date(meta.get("filing_date"), "filing_date", errors)
    m["period_end"] = _parse_date(meta.get("period_end"), "period_end", errors)
    if m["period_end"] and m["fiscal_year"] and m["period_end"].year != m["fiscal_year"]:
        errors.append(_issue("period_end", "The financial year is the calendar year in which the period ends"))
    if m["filing_date"] and m["filing_date"] > today:
        warnings.append(_issue("filing_date", "Filing date is in the future"))
    declarations = {}
    for key, (allowed, default, label) in DECLARATIONS.items():
        raw = str(meta.get(key) or "").strip().lower() or default
        if raw not in allowed:
            errors.append(_issue(key, f"{label}: one of {', '.join(allowed)}"))
        declarations[key] = raw
    m["declarations"] = declarations

    clean: dict[str, dict] = {}
    for key, entry in values.items():
        field = FIELD_MAP.get(key)
        if field is None:
            errors.append(_issue(key, "Unknown financial field"))
            continue
        status = entry.get("status") or "value"
        raw = entry.get("amount")
        raw = None if raw is None or str(raw).strip() == "" else str(raw)
        note = str(entry.get("note") or "")[:500]
        if status not in VALUE_STATUSES:
            errors.append(_issue(key, f"{field.label}: unknown status '{status}'"))
            continue
        if status in ("value", "estimated"):
            if raw is None:
                if status == "estimated":
                    errors.append(_issue(key, f"{field.label}: an estimate needs a number"))
                continue                      # blank value == missing
            try:
                amount = parse_amount(raw)
            except ValueError as e:
                errors.append(_issue(key, f"{field.label}: {e}"))
                continue
            if field.non_negative and amount < 0:
                errors.append(_issue(key, f"{field.label}: enter as a positive magnitude (cannot be negative)"))
                continue
            clean[key] = {"status": status, "amount": amount, "note": note}
        else:
            if raw is not None:
                errors.append(_issue(key, f"{field.label}: remove the number or change the status"))
                continue
            if status != "missing" or note:
                clean[key] = {"status": status, "amount": None, "note": note}

    if not any(v["amount"] is not None for v in clean.values()) and not errors:
        errors.append(_issue("values", "Enter at least one financial figure"))

    _cross_checks(m, clean, errors, warnings, tolerances or DEFAULT)
    return m, clean, errors, warnings


def _cross_checks(meta, values, errors, warnings, tol: Tolerances = DEFAULT):
    def amt(k):
        v = values.get(k)
        return v["amount"] if v else None

    def label(k):
        return FIELD_MAP[k].label

    for part, whole in (("current_assets", "total_assets"), ("current_liabilities", "total_liabilities"),
                        ("promoter_shares", "shares_outstanding")):
        if amt(part) is not None and amt(whole) is not None and amt(part) > amt(whole):
            errors.append(_issue(part, f"{label(part)} cannot exceed {label(whole)}"))
    for part in ("cash", "inventory", "trade_receivables"):
        if amt(part) is not None and amt("current_assets") is not None and amt(part) > amt("current_assets"):
            warnings.append(_issue(part, f"{label(part)} exceeds Current Assets"))

    equity = amt("total_equity")
    parts = None
    if amt("parent_equity") is not None:
        nci = amt("minority_interest")
        nci_nil = meta["basis"] == "standalone" or values.get("minority_interest", {}).get("status") == "not_applicable"
        if nci is not None or nci_nil:
            parts = amt("parent_equity") + (nci or 0)
    if equity is not None and parts is not None:
        allowed = identity_allowance(max(abs(equity), abs(parts)), tol)
        if abs(equity - parts) > allowed:
            warnings.append(_issue("total_equity", f"Total Equity differs from parent equity + minority interest by {equity - parts} "
                                   f"({identity_note(allowed, 'the larger figure', tol)})"))
    equity = equity if equity is not None else parts
    if None not in (amt("total_assets"), amt("total_liabilities"), equity):
        diff = amt("total_assets") - amt("total_liabilities") - equity
        allowed = identity_allowance(amt("total_assets"), tol)
        if abs(diff) > allowed:
            warnings.append(_issue("total_assets", f"Balance sheet does not balance: Assets - Liabilities - Equity = {diff} "
                                   f"({identity_note(allowed, 'Total Assets', tol)})"))
    if meta["basis"] == "standalone":
        if amt("minority_interest"):
            errors.append(_issue("minority_interest", "Standalone statements cannot contain a minority interest"))
        if amt("net_income_parent") is not None and amt("net_income_parent") != amt("net_income"):
            warnings.append(_issue("net_income_parent", "Parent-attributable income is ignored on a standalone basis"))
    if None not in (amt("revenue"), amt("cogs"), amt("gross_profit_reported")):
        diff = amt("revenue") - amt("cogs") - amt("gross_profit_reported")
        allowed = identity_allowance(amt("revenue"), tol)
        if abs(diff) > allowed:
            warnings.append(_issue("gross_profit_reported", f"Reported gross profit differs from Revenue - COGS by {-diff} "
                                   f"({identity_note(allowed, 'Revenue', tol)})"))
    if None not in (amt("pbt"), amt("tax_expense"), amt("net_income")):
        diff = amt("pbt") - amt("tax_expense") - amt("net_income")
        allowed = identity_allowance(max(abs(amt("pbt")), abs(amt("net_income"))), tol)
        if abs(diff) > allowed:
            warnings.append(_issue("net_income", f"Net Income differs from PBT - Tax Expense by {-diff} (check associates, discontinued "
                                   f"operations; {identity_note(allowed, 'the larger of PBT and Net Income', tol)})"))
    if meta["declarations"].get("ebit_method") == "entered":
        for message in ebit_check(amt("ebit"), amt("pbt"), amt("interest_expense"), amt("other_income"),
                                  meta["declarations"].get("ebit_other_income", "not_stated"), tol):
            warnings.append(_issue("ebit", message))
    _eps_checks(meta, values, warnings, tol)
    if meta["declarations"].get("ebit_method") != "entered" and amt("ebit") is not None:
        warnings.append(_issue("ebit", "The entered EBIT is ignored because a derived EBIT method is selected"))
    if meta["declarations"].get("debt_presentation") != "separate" and amt("current_lt_debt") is not None:
        warnings.append(_issue("current_lt_debt", "Declared as already included in borrowings; it will not be added to Total Debt again"))
    if meta.get("unit") in UNIT_MULTIPLIERS:
        for k, v in values.items():
            if v["amount"] is not None and FIELD_MAP[k].kind == "money" and abs(v["amount"] * multiplier(meta["unit"])) >= MAX_ABS:
                errors.append(_issue(k, f"{label(k)}: too large for the selected reporting unit"))


def _eps_checks(meta, values, warnings, tol):
    """EPS x weighted average shares should reproduce the earnings it was computed from."""
    def amt(k):
        v = values.get(k)
        return v["amount"] if v else None

    if meta.get("unit") not in UNIT_MULTIPLIERS or meta.get("share_unit") not in UNIT_MULTIPLIERS:
        return
    if meta["basis"] == "standalone":
        income, income_label = amt("net_income"), "Net Income"
    else:
        income, income_label = amt("net_income_parent"), "Net Income attributable to parent"
        nci = values.get("minority_interest")
        if income is None and nci is not None and (nci["status"] == "not_applicable" or nci["amount"] == 0):
            income, income_label = amt("net_income"), "Net Income"      # no minority interest: total = parent's share
    if income is None:
        return
    preferred = amt("preferred_dividends")
    if preferred:
        income, income_label = income - preferred, income_label + " less preferred dividends"
    for name, eps_key, shares_key in (("basic", "eps_basic", "wavg_basic_shares"), ("diluted", "eps_diluted", "wavg_diluted_shares")):
        if amt(eps_key) is not None and amt(shares_key) is not None:
            for message in eps_check(f"EPS ({name})", amt(eps_key), amt(shares_key), income, income_label,
                                     meta["unit"], meta["share_unit"], tol):
                warnings.append(_issue(eps_key, message))
