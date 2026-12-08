"""Assembles the data behind the dashboard, the on-screen report and the PDF."""
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy.orm import Session

from finlens_engine import ENGINE_VERSION
from finlens_engine.fields import FIELDS
from finlens_engine.history import analyse
from finlens_engine.units import multiplier

from ..models import Company, MarketEntry
from .datasets import VIEWS, load_dataset
from .market import latest_market, to_engine

LIMITATIONS = [
    "Analytical decision support only. It makes no investment recommendation and computes no composite or blended score.",
    "Designed for non-financial operating companies; ratios are withheld for banks, NBFCs and insurers.",
    "Figures are as entered or imported. The application does not verify them against filings.",
    "Total Debt covers borrowings only. Lease liabilities and debt-like items (customer advances, deposit schemes, gold on lease, other financial liabilities) are stored and shown separately but excluded.",
    "Ratios use annual figures, not trailing twelve months. No adjustment is made for one-off items.",
    "Credit sales are proxied by revenue; credit purchases may be estimated (the method is shown per result).",
    "EPS is not adjusted by the application for share splits or bonus issues.",
    "No inflation, currency translation, peer or industry benchmarking is performed.",
    "Risk indicators are descriptive rules without approved thresholds; they are not findings of distress or fraud.",
    "Altman, Piotroski and Beneish scores are published models shown with the inputs behind them. They were fitted elsewhere, are not re-estimated for this company, sector or market, and are not findings of distress or fraud. Beneish is shown raw until the owner sets a cutoff; Piotroski is shown as a raw count of signals.",
    "DuPont factors multiply exactly to return on equity on parent-attributable earnings and average equity; they describe what moved, not why.",
]


def build_analysis(db: Session, company: Company, basis: str | None = None, view: str = "latest",
                   start: int | None = None, end: int | None = None, valuation_year: int | None = None,
                   market_id: int | None = None) -> dict:
    basis = basis or company.reporting_basis
    if basis not in ("consolidated", "standalone"):
        raise HTTPException(422, "Basis must be consolidated or standalone")
    if view not in VIEWS:
        raise HTTPException(422, "View must be latest or original")
    if start and end and start > end:
        raise HTTPException(422, "The start year is after the end year")
    dataset, notices = load_dataset(db, company, basis, view)
    if market_id:
        entry = db.get(MarketEntry, market_id)
        if not entry or entry.company_id != company.id or entry.deleted_at:
            raise HTTPException(404, "Market data not found")
    else:
        entry = latest_market(db, company.id)
    result = analyse(dataset, start, end, to_engine(entry), valuation_year)

    years = result["years"]
    statements = []
    for f in FIELDS:
        row = {}
        for y in years:
            p = dataset.periods[y]
            v = p.get(f.key)
            amount = None
            if v.amount is not None:
                scale = (multiplier(p.unit) if f.kind == "money" else
                         multiplier(p.share_unit) if f.kind == "shares" else Decimal(1))
                amount = str(v.amount * scale)
            row[str(y)] = {"status": v.status, "value": amount}
        if any(c["status"] != "missing" for c in row.values()):
            statements.append({"key": f.key, "label": f.label, "statement": f.statement, "section": f.section,
                               "kind": f.kind, "values": row})

    every = ([r for m in result["metrics"] for r in m["results"].values()] + result["growth"] + result["valuation"]
             + [r for sc in result["scores"] for r in sc["results"].values()])
    assumptions = sorted({(r["formula_id"], a) for r in every for a in r["assumptions"]
                          if not a.startswith(("Opening ", "FY", "Market data dated", "Total Debt"))
                          and " compared between " not in a})
    grouped: dict[str, list[str]] = {}
    for fid, a in assumptions:
        grouped.setdefault(a, []).append(fid)
    # Year-specific assumptions are worth listing once each.
    for r in every:
        for a in r["assumptions"]:
            if a.startswith("FY") and r["formula_id"] not in grouped.setdefault(a, []):
                grouped[a].append(r["formula_id"])

    latest_period = dataset.periods[years[-1]] if years else None
    unit = latest_period.unit if latest_period else "absolute"
    return {
        **result,
        "view": view, "notices": notices, "engine_version": ENGINE_VERSION, "statements": statements,
        "periods": [{**dataset.periods[y].source, "period_end": dataset.periods[y].period_end.isoformat(),
                     "currency": dataset.periods[y].currency, "unit": dataset.periods[y].unit,
                     "declarations": dataset.periods[y].declarations} for y in years],
        "display_unit": unit, "display_unit_multiplier": str(multiplier(unit)),
        # distinct currencies ordered by most recent use, so the last one is the latest year's
        "currencies": list(dict.fromkeys(dataset.periods[y].currency for y in reversed(years)))[::-1],
        "market": None if entry is None else {
            "id": entry.id, "as_of": entry.as_of.isoformat(), "source": entry.source, "currency": entry.currency,
            "share_price": entry.share_price, "market_cap": entry.market_cap,
            "market_cap_unit": entry.market_cap_unit, "expected_eps": entry.expected_eps,
            "expected_eps_label": entry.expected_eps_label},
        "assumptions": [{"text": a, "formulas": f} for a, f in grouped.items() if f],
        "methodology_limitations": LIMITATIONS,
    }
