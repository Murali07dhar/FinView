"""Stores calculated outputs whenever inputs change, with an explanation of what moved."""
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from finlens_engine import ENGINE_VERSION
from finlens_engine.fields import BASES, DECLARATIONS, FIELD_MAP
from finlens_engine.history import analyse
from finlens_engine.formulas import REGISTRY
from finlens_engine.scores import SCORES
from finlens_engine.units import multiplier

from ..integrity import snapshot_hash
from ..models import AnalysisSnapshot, Company, DatasetVersion, MarketEntry
from .datasets import load_dataset
from .market import latest_market, to_engine


def compute_outputs(db: Session, company: Company, basis: str):
    ds, _ = load_dataset(db, company, basis)
    entry = latest_market(db, company.id)
    result = analyse(ds, market=to_engine(entry))
    outputs = {}

    def put(key, r):
        outputs[key] = {"formula_id": r["formula_id"], "fiscal_year": r["fiscal_year"], "status": r["status"],
                        "value": r["value"], "display": r["display"], "version": r["formula_version"],
                        "reason": r["reason"]}

    for m in result["metrics"]:
        for year, r in m["results"].items():
            put(f"{m['id']}|{year}", r)
    for r in result["growth"]:
        put(f"{r['formula_id']}|range", {**r})
    for r in result["valuation"]:
        put(f"{r['formula_id']}|valuation", r)
    for sc in result["scores"]:
        for year, r in sc["results"].items():
            put(f"{sc['id']}|{year}", r)
    versions = {str(y): p.source["version_id"] for y, p in ds.periods.items()}
    if entry:
        versions["market"] = entry.id
    return outputs, versions


def _input_changes(db: Session, before: dict, after: dict) -> list[dict]:
    changes = []
    for year in sorted(set(before) | set(after)):
        old_id, new_id = before.get(year), after.get(year)
        if old_id == new_id:
            continue
        if year == "market":
            old, new = (db.get(MarketEntry, i) if i else None for i in (old_id, new_id))
            def describe(e):
                if e is None:
                    return "none"
                figures = [f"share price {e.share_price}" if e.share_price else "",
                           f"market cap {e.market_cap} {e.market_cap_unit}" if e.market_cap else "",
                           f"expected EPS {e.expected_eps}" if e.expected_eps else ""]
                return f"dated {e.as_of}, {e.currency} ({e.source}): " + ", ".join(x for x in figures if x) + (
                    " [since deleted]" if e.deleted_at else "")
            changes.append({"fiscal_year": None, "item": "Market data", "before": describe(old), "after": describe(new)})
            continue
        old = db.get(DatasetVersion, old_id) if old_id else None
        new = db.get(DatasetVersion, new_id) if new_id else None
        if new is None:
            changes.append({"fiscal_year": int(year), "item": "Financial year removed", "before": "present", "after": "removed"})
            continue
        ref = {"fiscal_year": int(year), "from_version": old.version_no if old else None, "to_version": new.version_no,
               "source_ref": new.source_ref, "filing_date": str(new.filing_date or ""), "data_nature": new.data_nature,
               "change_note": new.change_note}
        if old is None:
            changes.append({**ref, "item": "Financial year added", "before": "none", "after": f"version {new.version_no}"})
            continue

        def show(v: DatasetVersion):
            out = {}
            for x in v.values:
                f = FIELD_MAP.get(x.field_key)
                if x.amount is None:
                    out[x.field_key] = (None, x.status)
                else:
                    scale = (multiplier(v.unit) if f.kind == "money" else
                             multiplier(v.share_unit) if f.kind == "shares" else Decimal(1))
                    out[x.field_key] = (Decimal(x.amount) * scale, x.status)
            return out

        a, b = show(old), show(new)
        text = lambda t: t[1] if t[0] is None else f"{t[0].normalize():f}" + (" (estimated)" if t[1] == "estimated" else "")
        for key in sorted(set(a) | set(b)):
            x, y = a.get(key, (None, "missing")), b.get(key, (None, "missing"))
            if x != y:
                changes.append({**ref, "item": FIELD_MAP[key].label, "before": text(x), "after": text(y)})
        for key in ("currency", "unit", "share_unit"):
            if getattr(old, key) != getattr(new, key):
                changes.append({**ref, "item": key, "before": getattr(old, key), "after": getattr(new, key)})
        for key, (_, default, label) in DECLARATIONS.items():
            x, y = old.declarations.get(key, default), new.declarations.get(key, default)
            if x != y:
                changes.append({**ref, "item": label, "before": x, "after": y})
    return changes


def latest_snapshot(db: Session, company_id: int, basis: str) -> AnalysisSnapshot | None:
    return db.scalar(select(AnalysisSnapshot).where(
        AnalysisSnapshot.company_id == company_id, AnalysisSnapshot.basis == basis)
        .order_by(AnalysisSnapshot.id.desc()).limit(1))


def take_snapshot(db: Session, company: Company, user_email: str, trigger: str, bases=BASES):
    """Record a snapshot for each basis whose inputs or outputs changed. Caller commits."""
    db.flush()
    db.expire_all()
    for basis in bases:
        previous = latest_snapshot(db, company.id, basis)
        outputs, versions = compute_outputs(db, company, basis)
        if previous is None and not any(k != "market" for k in versions):
            continue
        if previous and previous.outputs == outputs and previous.input_versions == versions:
            continue
        changed = []
        if previous:
            for key in sorted(set(previous.outputs) | set(outputs)):
                a, b = previous.outputs.get(key), outputs.get(key)
                same = a and b and (a["status"], a["value"], a["version"]) == (b["status"], b["value"], b["version"])
                if same or (a is None and b is None):
                    continue
                if a is None:        # newly available output, not a change to an earlier result
                    continue
                fid = key.split("|")[0]
                changed.append({"key": key, "formula_id": fid,
                                "name": REGISTRY[fid].name if fid in REGISTRY else SCORES[fid].name if fid in SCORES else fid,
                                "fiscal_year": (b or a)["fiscal_year"], "before": a["display"],
                                "after": b["display"] if b else "removed",
                                "formula_version_before": a["version"],
                                "formula_version_after": b["version"] if b else None})
        snap = AnalysisSnapshot(
            company_id=company.id, basis=basis, created_by=user_email, trigger=trigger[:300],
            engine_version=ENGINE_VERSION, input_versions=versions, outputs=outputs, output_changes=changed,
            input_changes=_input_changes(db, previous.input_versions, versions) if previous else [])
        snap.content_hash = snapshot_hash(snap)
        db.add(snap)


def ensure_formula_versions(db: Session, company: Company, basis: str, user_email: str) -> bool:
    previous = latest_snapshot(db, company.id, basis)
    current = {**{k: f.version for k, f in REGISTRY.items()}, **{k: d.version for k, d in SCORES.items()}}
    if previous and any(o["formula_id"] in current and current[o["formula_id"]] != o["version"]
                        for o in previous.outputs.values()):
        take_snapshot(db, company, user_email, "Formula definitions changed", bases=(basis,))
        return True
    return False
