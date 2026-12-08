from decimal import Decimal

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import PlainTextResponse
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from finlens_engine.fields import BASES, DATA_NATURES, DECLARATIONS, FIELDS
from finlens_engine.formulas import REGISTRY
from finlens_engine.units import UNIT_MULTIPLIERS

from .. import security as sec
from ..config import settings
from ..db import get_db
from finlens_engine.crosschecks import market_checks
from ..config import settings
from ..models import FieldConfirmation, FinancialPeriod, ImportBatch, MarketEntry, User, now
from ..schemas import ConfirmNoPreference, DatasetIn, DeletePeriod, MappingIn, MarketIn
from ..services import importer
from ..services.datasets import check_dataset, confirmations_of, load_dataset, periods_of, source_of, write_version
from ..services.market import to_engine
from ..services.integrity_check import version_changes
from ..services.snapshots import take_snapshot
from .companies import get_company, iso

router = APIRouter(prefix="/api")


@router.get("/meta")
def meta(_: User = Depends(sec.current_user)):
    return {
        "fields": [f.to_dict() for f in FIELDS],
        "units": {k: str(v) for k, v in UNIT_MULTIPLIERS.items()},
        "bases": BASES, "data_natures": DATA_NATURES,
        "declarations": {k: {"options": o, "default": d, "label": label} for k, (o, d, label) in DECLARATIONS.items()},
        "formulas": [f.meta() for f in REGISTRY.values()],
    }


def version_out(period, v):
    return {**source_of(period, v), "id": v.id, "currency": v.currency, "unit": v.unit, "share_unit": v.share_unit,
            "period_end": v.period_end.isoformat(), "change_note": v.change_note, "declarations": v.declarations,
            "values": {x.field_key: {"status": x.status, "amount": x.amount, "note": x.note} for x in v.values},
            "confirmations": confirmations_of(v)}


@router.get("/companies/{company_id}/periods")
def list_periods(company_id: int, include_archived: bool = False, user: User = Depends(sec.current_user),
                 db: Session = Depends(get_db)):
    if include_archived and user.role != "admin":
        raise HTTPException(403, "Only an administrator can view archived financial years")
    get_company(db, company_id, user)
    return [{"id": p.id, "fiscal_year": p.fiscal_year, "basis": p.basis, "archived_at": iso(p.archived_at),
             "archived_by": p.archived_by, "versions": [version_out(p, v) for v in p.versions]}
            for p in periods_of(db, company_id, include_archived=include_archived)]


@router.post("/companies/{company_id}/datasets/validate")
def validate(company_id: int, body: DatasetIn, _: User = Depends(sec.analyst), db: Session = Depends(get_db)):
    checked = check_dataset(db, get_company(db, company_id), body.meta, body.values)
    return {k: checked[k] for k in ("errors", "warnings", "lost_fields", "existing_version_id", "next_version_no")}


@router.post("/companies/{company_id}/datasets", status_code=201)
def save_dataset(company_id: int, body: DatasetIn, user: User = Depends(sec.analyst), db: Session = Depends(get_db)):
    company = get_company(db, company_id)
    checked = check_dataset(db, company, body.meta, body.values)
    if checked["archived"]:
        raise HTTPException(422, {"message": "Validation failed", "errors": checked["errors"],
                                  "warnings": checked["warnings"]})
    if checked["existing_version_id"] != body.base_version_id:
        raise HTTPException(409, "This financial year already has data that you have not loaded, or it changed "
                                 "since you opened it. Open the existing year and edit that version.")
    try:
        v = write_version(db, company, checked, user.email, "manual")
        label = f"FY{v.period.fiscal_year} {v.period.basis} v{v.version_no} ({v.data_nature})"
        sec.audit(db, user, "statements_saved", company, label, version_changes([v]))
        take_snapshot(db, company, user.email, f"Saved {label}")
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "The record changed while saving. Reload and try again.") from None
    return {"version_id": v.id, "version_no": checked["next_version_no"], "warnings": checked["warnings"]}


@router.post("/periods/{period_id}/confirm-no-preference-capital")
def confirm_no_preference_capital(period_id: int, body: ConfirmNoPreference, user: User = Depends(sec.analyst),
                                  db: Session = Depends(get_db)):
    """'None issued, confirmed by user'. Stores a reported zero for Preference Share Capital together with
    who confirmed it and when. It is a person's statement, never an inference from other data: a blank,
    Not Applicable or Not Meaningful entry stays exactly that until someone makes this explicit confirmation."""
    p = db.get(FinancialPeriod, period_id)
    if not p or p.archived_at or p.company.archived_at or not p.versions:
        raise HTTPException(404, "Financial year not found")
    if not body.confirmed:
        raise HTTPException(422, "Tick the confirmation: nothing is recorded unless you state that none was issued")
    company, current = p.company, p.versions[-1]
    existing = next((x for x in current.values if x.field_key == "preference_capital"), None)
    has_zero = existing is not None and existing.status in ("value", "estimated") and existing.amount is not None \
        and Decimal(existing.amount) == 0
    if existing is not None and existing.status in ("value", "estimated") and existing.amount is not None and not has_zero:
        raise HTTPException(409, f"Preference share capital of {existing.amount} is already recorded for this year, so "
                                 "it cannot be confirmed as none. Correct the figure first if that entry is wrong.")
    if any(x.field_key == "preference_capital" for x in current.confirmations):
        raise HTTPException(409, "Preference share capital is already confirmed as none issued for this year")
    label = f"FY{p.fiscal_year} {p.basis}"
    note = f"None issued, confirmed by {user.email}" + (f": {body.note.strip()}" if body.note.strip() else "")
    if has_zero and existing.status == "value":
        version, written = current, False         # the reported zero already exists: attach the confirmation to it
    else:
        values = {x.field_key: {"status": x.status, "amount": x.amount, "note": x.note}
                  for x in current.values if x.status != "missing" or x.note}
        values["preference_capital"] = {"status": "value", "amount": "0", "note": note[:500]}
        meta = {"fiscal_year": p.fiscal_year, "basis": p.basis, "currency": current.currency, "unit": current.unit,
                "share_unit": current.share_unit, "data_nature": current.data_nature,
                "source_ref": current.source_ref, "period_end": current.period_end.isoformat(),
                "filing_date": current.filing_date.isoformat() if current.filing_date else "",
                "filing_vintage": current.filing_vintage or "", **current.declarations,
                "change_note": "Preference share capital confirmed as none issued by " + user.email}
        checked = check_dataset(db, company, meta, values)
        if checked["errors"]:
            raise HTTPException(422, {"message": "The current version has problems that must be fixed first",
                                      "errors": checked["errors"], "warnings": checked["warnings"]})
        try:
            version, written = write_version(db, company, checked, user.email, "manual"), True
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, "The record changed while saving. Reload and try again.") from None
    db.add(FieldConfirmation(version_id=version.id, field_key="preference_capital", kind="none_issued",
                             confirmed_by=user.email, confirmed_at=now()))
    before = "missing" if existing is None else (existing.status if existing.amount is None else existing.amount)
    sec.audit(db, user, "preference_capital_confirmed", company,
              f"{label} v{version.version_no}: none issued, confirmed by user",
              [{"field": "preference_capital", "old": str(before), "new": "0 (none issued, confirmed by user)"}])
    take_snapshot(db, company, user.email, f"Preference share capital confirmed as none: {label}")
    db.commit()
    return {"version_id": version.id, "version_no": version.version_no, "new_version": written,
            "confirmed_by": user.email}


@router.delete("/periods/{period_id}")
def archive_period(period_id: int, body: DeletePeriod, user: User = Depends(sec.admin), db: Session = Depends(get_db)):
    """Archive, never delete: every version of the year stays stored and verifiable."""
    p = db.get(FinancialPeriod, period_id)
    if not p or p.archived_at or p.company.archived_at:
        raise HTTPException(404, "Financial year not found")
    if body.confirm != f"FY{p.fiscal_year}":
        raise HTTPException(400, f"Type FY{p.fiscal_year} to confirm archiving")
    company = p.company
    label = f"FY{p.fiscal_year} {p.basis} ({len(p.versions)} version(s) retained)"
    p.archived_at, p.archived_by = now(), user.email
    sec.audit(db, user, "statements_archived", company, label, [{"field": "archived", "old": "no", "new": "yes"}])
    company.statements_updated_at = now()
    take_snapshot(db, company, user.email, f"Archived {label}")
    db.commit()
    return {"ok": True, "archived": True}


@router.post("/periods/{period_id}/restore")
def restore_period(period_id: int, user: User = Depends(sec.admin), db: Session = Depends(get_db)):
    p = db.get(FinancialPeriod, period_id)
    if not p or not p.archived_at or p.company.archived_at:
        raise HTTPException(404, "Archived financial year not found")
    company, label = p.company, f"FY{p.fiscal_year} {p.basis}"
    p.archived_at = p.archived_by = None
    sec.audit(db, user, "statements_restored", company, label, [{"field": "archived", "old": "yes", "new": "no"}])
    company.statements_updated_at = now()
    take_snapshot(db, company, user.email, f"Restored {label}")
    db.commit()
    return {"ok": True}


# ------------------------------------------------------------------ market data
def market_out(e: MarketEntry):
    keys = ("id", "currency", "share_price", "market_cap", "market_cap_unit", "expected_eps", "expected_eps_label",
            "source", "entered_by")
    return {**{k: getattr(e, k) for k in keys}, "as_of": e.as_of.isoformat(), "created_at": iso(e.created_at)}


@router.get("/companies/{company_id}/market")
def list_market(company_id: int, user: User = Depends(sec.current_user), db: Session = Depends(get_db)):
    c = get_company(db, company_id, user)
    return [market_out(e) for e in sorted((e for e in c.market_entries if not e.deleted_at), key=lambda e: (e.as_of, e.id), reverse=True)]


@router.post("/companies/{company_id}/market", status_code=201)
def add_market(company_id: int, body: MarketIn, user: User = Depends(sec.analyst), db: Session = Depends(get_db)):
    company = get_company(db, company_id)
    entry = MarketEntry(company_id=company.id, entered_by=user.email, **body.model_dump())
    db.add(entry)
    sec.audit(db, user, "market_data_added", company, f"as of {body.as_of}")
    take_snapshot(db, company, user.email, f"Market data added ({body.as_of})")
    db.commit()
    # Consistency of the new entry with the latest annual figures. Warnings only: the entry is kept as typed.
    dataset, _ = load_dataset(db, company, company.reporting_basis)
    latest = dataset.periods[max(dataset.periods)] if dataset.periods else None
    checks = market_checks(to_engine(entry), latest, settings.tolerances)
    if latest is None:
        checks = [{"code": "MARKET_CAP_NOT_CHECKED", "level": "info",
                   "message": "No financial year is recorded yet, so the market data was not cross-checked."}]
    return {"id": entry.id, "checks": checks}


@router.delete("/market/{entry_id}")
def delete_market(entry_id: int, user: User = Depends(sec.analyst), db: Session = Depends(get_db)):
    e = db.get(MarketEntry, entry_id)
    if not e or e.deleted_at:
        raise HTTPException(404, "Market data not found")
    company = get_company(db, e.company_id)
    sec.audit(db, user, "market_data_deleted", company, f"as of {e.as_of}")
    e.deleted_at = now()
    take_snapshot(db, company, user.email, f"Market data deleted ({e.as_of})")
    db.commit()
    return {"ok": True}


# ------------------------------------------------------------------ import
@router.get("/import/template.csv")
def template(_: User = Depends(sec.current_user)):
    return PlainTextResponse(importer.template_csv(), media_type="text/csv",
                             headers={"Content-Disposition": 'attachment; filename="finlens_template.csv"'})


@router.get("/import/targets")
def import_targets(_: User = Depends(sec.current_user)):
    return importer.targets()


@router.post("/companies/{company_id}/imports", status_code=201)
def upload(company_id: int, file: UploadFile = File(...), user: User = Depends(sec.analyst),
           db: Session = Depends(get_db)):
    company = get_company(db, company_id)
    data = file.file.read(settings.max_upload_bytes + 1)
    if len(data) > settings.max_upload_bytes:
        raise HTTPException(413, f"File exceeds {settings.max_upload_bytes // 1024} KB")
    name = (file.filename or "upload").replace("\\", "/").split("/")[-1][-200:]
    headers, rows = importer.parse_file(name, data)       # parsed in memory; the file is never written to disk
    batch = ImportBatch(company_id=company.id, filename=name, headers=headers, rows=rows, created_by=user.email)
    db.add(batch)
    db.commit()
    return {"id": batch.id, "filename": name, "headers": headers, "row_count": len(rows),
            "sample": [r[1] for r in rows[:3]], "mapping": importer.suggest_mapping(headers)}


def _batch(db, batch_id) -> ImportBatch:
    b = db.get(ImportBatch, batch_id)
    if not b:
        raise HTTPException(404, "Import not found")
    if b.status != "pending":
        raise HTTPException(409, "This import has already been committed")
    return b


@router.post("/imports/{batch_id}/preview")
def preview(batch_id: int, body: MappingIn, _: User = Depends(sec.analyst), db: Session = Depends(get_db)):
    b = _batch(db, batch_id)
    result = importer.preview(db, get_company(db, b.company_id), b, body.mapping, body.change_note)
    result.pop("_checked", None)
    return result


@router.post("/imports/{batch_id}/commit")
def commit(batch_id: int, body: MappingIn, user: User = Depends(sec.analyst), db: Session = Depends(get_db)):
    b = _batch(db, batch_id)
    company = get_company(db, b.company_id)
    result = importer.preview(db, company, b, body.mapping, body.change_note)
    if not result["can_commit"]:
        raise HTTPException(422, "The import has errors; nothing was saved")
    if body.token != result["token"]:
        raise HTTPException(409, "The preview is out of date. Preview again before importing.")
    if result["needs_acknowledgement"] and not body.acknowledge_replacements:
        raise HTTPException(400, "Confirm that previously recorded fields may become Missing")
    try:
        written = [write_version(db, company, checked, user.email, "import") for checked in result["_checked"]]
        b.status, b.committed_at = "committed", now()
        label = f"{len(result['_checked'])} financial year(s) from {b.filename}"
        sec.audit(db, user, "statements_imported", company, label, version_changes(written))
        take_snapshot(db, company, user.email, "Imported " + label)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Data changed during import; nothing was saved") from None
    return {"imported": len(result["_checked"])}
