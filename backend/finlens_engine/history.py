"""Historical analysis: assembles formula results across years."""
from decimal import Decimal, localcontext

from .crosschecks import market_checks
from .disclosures import disclosures
from .fields import FIELDS
from .numfmt import rounded
from .formulas import INDUSTRY_BLOCKED, REGISTRY, evaluate
from .model import Dataset, MarketData
from .risk import evaluate_risks
from .scores import evaluate_scores

HISTORY_METRICS = ("D01", "D02", "D03", "D04", "D05", "D06", "D07", "D08", "D09", "D10", "FCF")

# Direction conventions implied by the V1 risk specification. Every other metric is context-dependent.
HIGHER_IS_CONVENTIONALLY_BETTER = ("F3", "F11", "F12", "F13", "F14", "F15", "F16", "F17", "F18", "F25")   # F19 and the V2 ratios are context-dependent
LOWER_IS_CONVENTIONALLY_BETTER = ("F22",)

INDUSTRY_WARNING = ("This company is classified as a bank, NBFC or insurer. V1 targets non-financial operating "
                    "companies: ratios and most risk rules are withheld. Reported figures are shown for reference.")


def ids(scope: str) -> list[str]:
    return [f.id for f in REGISTRY.values() if f.scope == scope]


def compare(dataset: Dataset, year_a: int, year_b: int) -> list[dict]:
    """Change from year_a to year_b for every annual metric."""
    rows = []
    for fid in ids("annual"):
        a, b = evaluate(fid, dataset, year_a), evaluate(fid, dataset, year_b)
        f = REGISTRY[fid]
        row = {"formula_id": fid, "name": f.name, "category": f.category, "unit": f.unit,
               "a": a, "b": b, "change": None, "percent_change": None, "percent_change_status": None,
               "direction": None, "reading": None, "notes": []}
        pa, pb = dataset.periods.get(year_a), dataset.periods.get(year_b)
        if a["status"] == "ok" and b["status"] == "ok":
            if f.unit == "currency" and pa.currency != pb.currency:
                row["notes"].append("Currencies differ; change not calculated")
            else:
                va, vb = Decimal(a["value"]), Decimal(b["value"])
                diff = vb - va
                row["change"] = str(diff)
                row["direction"] = "increased" if diff > 0 else "decreased" if diff < 0 else "unchanged"
                if f.unit == "currency":
                    if va > 0:
                        with localcontext() as dc:
                            dc.prec = 80
                            row["percent_change"] = str(rounded(diff / va * 100, 4))
                        row["percent_change_status"] = "ok"
                    else:
                        row["percent_change_status"] = "nm"
                        row["notes"].append("Percentage change is N/M because the starting value is zero or negative")
                if diff == 0:
                    row["reading"] = "unchanged"
                elif fid in HIGHER_IS_CONVENTIONALLY_BETTER:
                    row["reading"] = "improving" if diff > 0 else "deteriorating"
                elif fid in LOWER_IS_CONVENTIONALLY_BETTER:
                    row["reading"] = "improving" if diff < 0 else "deteriorating"
                else:
                    row["reading"] = "context-dependent"
                if a["method"] != b["method"]:
                    row["notes"].append("Calculation method differs between the two years")
        rows.append(row)
    return rows


def missing_data(dataset: Dataset, years: list[int]) -> list[dict]:
    out = []
    for y in years:
        p = dataset.periods[y]
        missing = []
        for f in FIELDS:
            if f.statement == "opening" or f.key == "total_equity" or f.disclosure:
                continue          # optional disclosure lines are shown in their own section, not listed as missing
            if dataset.basis == "standalone" and f.key in ("minority_interest", "net_income_parent"):
                continue
            if f.key == "ebit" and p.declaration("ebit_method") != "entered":
                continue
            if p.get(f.key).status == "missing":
                missing.append({"key": f.key, "label": f.label, "statement": f.statement})
        out.append({"fiscal_year": y, "fields": missing})
    return out


def analyse(dataset: Dataset, start: int | None = None, end: int | None = None,
            market: MarketData | None = None, valuation_year: int | None = None) -> dict:
    all_years = dataset.years
    if not all_years:
        return {"basis": dataset.basis, "available_years": [], "years": [], "metrics": [], "growth": [],
                "valuation": [], "scores": [], "market_checks": [], "risks": [], "risks_not_evaluated": [], "missing_data": [],
                "industry_warning": None, "gaps": [], "valuation_year": None,
                "disclosures": {"debt_like": [], "current_liabilities": [], "debt_scope_note": ""}}
    end = end if end is not None else all_years[-1]
    start = start if start is not None else all_years[0]
    years = [y for y in all_years if start <= y <= end]
    metrics = []
    for fid in ids("annual"):
        f = REGISTRY[fid]
        metrics.append({**f.meta(), "results": {str(y): evaluate(fid, dataset, y) for y in years}})
    growth = []
    if years:
        growth = [evaluate(fid, dataset, years[-1], start_year=years[0]) for fid in ids("cagr")]
    valuation_year = valuation_year if valuation_year in dataset.periods else None
    if valuation_year is None and years:
        # Latest selected year that had ended by the market data date; otherwise the latest selected year.
        ended = [y for y in years
                 if market and dataset.periods[y].period_end and dataset.periods[y].period_end <= market.as_of]
        valuation_year = ended[-1] if ended else years[-1]
    valuation = [evaluate(fid, dataset, valuation_year, market=market) for fid in ids("valuation")] if years else []
    scores = evaluate_scores(dataset, years, market, valuation_year) if years else []
    risks, skipped = evaluate_risks(dataset, years)
    checks = market_checks(market, dataset.periods.get(valuation_year), dataset.settings.tolerances) if years else []
    return {
        "basis": dataset.basis, "available_years": all_years, "years": years, "metrics": metrics,
        "growth": growth, "valuation": valuation, "scores": scores, "valuation_year": valuation_year, "market_checks": checks,
        "risks": risks, "risks_not_evaluated": skipped, "missing_data": missing_data(dataset, years),
        "industry_warning": INDUSTRY_WARNING if dataset.settings.industry_class in INDUSTRY_BLOCKED else None,
        "gaps": [y for y in range(years[0], years[-1] + 1) if y not in dataset.periods] if years else [],
        "disclosures": disclosures(dataset, years) if years else
        {"debt_like": [], "current_liabilities": [], "debt_scope_note": ""},
    }
