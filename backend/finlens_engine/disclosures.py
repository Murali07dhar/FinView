"""Disclosures that are shown beside the ratios but never enter them (V1.1, requirement 1.1.5).

1. Debt-like and customer-funded items, as separate lines. No total is produced: whether these items
   are "debt" is owner decision D2, and a sum would imply an answer. They are excluded from Total Debt.
2. A reconciliation of Current Liabilities to the lines captured for it, with an explicit
   "unclassified remainder" when the captured lines do not explain the reported total.

Nothing here is a formula result: there is no formula ID, and nothing is added to or removed from a
ratio. Missing is never zero: a line that was not recorded is listed as not recorded and is not
counted; only a line explicitly marked Not applicable is counted as nil, and it is shown that way.
"""
from decimal import Decimal

from .crosschecks import DEFAULT, Tolerances, identity_allowance
from .fields import FIELD_MAP
from .model import Dataset
from .units import multiplier

DEBT_LIKE_KEYS = (
    "customer_advances", "deposit_schemes_current", "deposit_schemes_noncurrent", "gold_on_lease",
    "other_financial_liabilities_current", "other_financial_liabilities_noncurrent",
)

# Lines that make up Current Liabilities, in presentation order.
CURRENT_LINE_KEYS = (
    "trade_payables", "st_borrowings", "current_lt_debt", "current_lease_liabilities", "customer_advances",
    "deposit_schemes_current", "gold_on_lease", "other_financial_liabilities_current", "current_provisions",
    "other_current_liabilities_other",
)

STATE_LABELS = {
    "reconciled": "Reconciled",
    "unclassified_remainder": "Unclassified remainder",
    "lines_exceed_total": "Captured lines exceed Current Liabilities",
    "not_assessable": "Cannot be assessed",
}


def _absolute(period, key):
    """(status, absolute Decimal or None) of one field of a period."""
    v = period.get(key)
    if v.amount is None:
        return v.status, None
    field = FIELD_MAP[key]
    scale = multiplier(period.unit) if field.kind == "money" else Decimal(1)
    return v.status, v.amount * scale


def debt_like_lines(dataset: Dataset, years: list[int]) -> list[dict]:
    rows = []
    for key in DEBT_LIKE_KEYS:
        values = {}
        for y in years:
            status, amount = _absolute(dataset.periods[y], key)
            values[str(y)] = {"status": status, "value": None if amount is None else str(amount)}
        rows.append({"key": key, "label": FIELD_MAP[key].label, "values": values})
    return rows


def reconcile_current_liabilities(period, tol: Tolerances = DEFAULT) -> dict:
    status, total = _absolute(period, "current_liabilities")
    out = {"fiscal_year": period.fiscal_year, "currency": period.currency,
           "current_liabilities": None if total is None else str(total), "lines": [], "captured": None,
           "remainder": None, "state": "not_assessable", "not_recorded": [], "notes": [], "estimated": False}
    presentation = period.declaration("debt_presentation")
    captured = Decimal(0)
    for key in CURRENT_LINE_KEYS:
        label = FIELD_MAP[key].label
        line = {"key": key, "label": label, "status": "missing", "value": None, "counted": False, "note": ""}
        if key == "current_lt_debt" and presentation != "separate":
            where = "short-term" if presentation == "current_in_short_term" else "long-term"
            line.update(status="included_elsewhere", note=f"Declared as already included in {where} borrowings")
            if presentation == "current_in_long_term":
                out["notes"].append(
                    "The current portion of long-term debt is declared as included in Long-Term Borrowings, so part of "
                    "Current Liabilities sits in a line that is not a current line. It cannot be separated here and "
                    "will appear in the remainder.")
            out["lines"].append(line)
            continue
        st, amount = _absolute(period, key)
        line["status"] = st
        if amount is not None:
            line.update(value=str(amount), counted=True)
            captured += amount
            if st == "estimated":
                out["estimated"] = True
        elif st == "not_applicable":
            line.update(counted=True, value="0", note="Marked not applicable: counted as nil")
        elif st == "not_meaningful":
            line["note"] = "Marked not meaningful: not counted"
            out["not_recorded"].append(label)
        else:
            out["not_recorded"].append(label)
        out["lines"].append(line)
    if total is None:
        out["notes"].append("Current Liabilities is not recorded for this year, so there is nothing to reconcile against.")
        return out
    remainder = total - captured
    out["captured"], out["remainder"] = str(captured), str(remainder)
    allowance = identity_allowance(total / multiplier(period.unit), tol) * multiplier(period.unit)
    if abs(remainder) <= allowance:
        out["state"] = "reconciled"
    elif remainder > 0:
        out["state"] = "unclassified_remainder"
        if out["not_recorded"]:
            out["notes"].append("Lines not recorded for this year may explain part of the remainder: "
                                + ", ".join(out["not_recorded"]) + ".")
    else:
        out["state"] = "lines_exceed_total"
        out["notes"].append("The captured lines add up to more than Current Liabilities. A line may overlap with another "
                            "(for example a deposit scheme already inside other financial liabilities).")
    return out


def disclosures(dataset: Dataset, years: list[int]) -> dict:
    tol = dataset.settings.tolerances
    return {
        "debt_like": debt_like_lines(dataset, years),
        "current_liabilities": [reconcile_current_liabilities(dataset.periods[y], tol) for y in years],
        "debt_scope_note": ("Customer advances, deposit schemes, gold on lease presented outside borrowings and other "
                            "financial liabilities are shown as separate lines. They are not part of Total Debt, and no "
                            "total of them is calculated."),
    }
