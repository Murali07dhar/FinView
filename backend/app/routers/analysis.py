import re
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from finlens_engine.history import compare

from .. import security as sec
from ..db import get_db
from ..models import AnalysisSnapshot, AuditLog, User, now
from ..services.datasets import VIEWS, load_dataset
from ..services.pdf import render_pdf
from ..services.reporting import build_analysis
from ..services.snapshots import ensure_formula_versions
from .companies import company_out, get_company, iso

router = APIRouter(prefix="/api/companies/{company_id}")


def _mark_viewed(db, user, company, action, detail):
    recent = db.scalar(select(AuditLog.id).where(
        AuditLog.user_email == user.email, AuditLog.action == action, AuditLog.company_id == company.id,
        AuditLog.at > now() - timedelta(minutes=15)).limit(1))
    company.last_analysed_at = now()
    flag_modified(company, "updated_at")      # viewing must not count as editing the profile
    if not recent:
        sec.audit(db, user, action, company, detail)


@router.get("/analysis")
def analysis(company_id: int, basis: str | None = None, view: str = "latest", start: int | None = None,
             end: int | None = None, valuation_year: int | None = None, market_id: int | None = None,
             user: User = Depends(sec.current_user), db: Session = Depends(get_db)):
    company = get_company(db, company_id)
    chosen = basis or company.reporting_basis
    if chosen in ("consolidated", "standalone"):
        ensure_formula_versions(db, company, chosen, user.email)
    result = build_analysis(db, company, basis, view, start, end, valuation_year, market_id)
    _mark_viewed(db, user, company, "analysis_viewed", f"{result['basis']} basis")
    db.commit()
    return result


@router.get("/compare")
def compare_years(company_id: int, a: int, b: int, basis: str | None = None, view: str = "latest",
                  _: User = Depends(sec.current_user), db: Session = Depends(get_db)):
    company = get_company(db, company_id)
    basis = basis or company.reporting_basis
    if basis not in ("consolidated", "standalone") or view not in VIEWS:
        raise HTTPException(422, "Invalid basis or view")
    ds, _notices = load_dataset(db, company, basis, view)
    if a not in ds.periods or b not in ds.periods:
        raise HTTPException(404, f"Both years must have {basis} data")
    return {"a": a, "b": b, "basis": basis, "rows": compare(ds, a, b)}


@router.get("/history")
def history(company_id: int, basis: str | None = None, user: User = Depends(sec.current_user),
            db: Session = Depends(get_db)):
    company = get_company(db, company_id, user)
    q = select(AnalysisSnapshot).where(AnalysisSnapshot.company_id == company.id,
                                       AnalysisSnapshot.basis == (basis or company.reporting_basis))
    return [{"id": s.id, "created_at": iso(s.created_at), "created_by": s.created_by, "trigger": s.trigger,
             "engine_version": s.engine_version, "input_changes": s.input_changes,
             "output_changes": s.output_changes} for s in db.scalars(q.order_by(AnalysisSnapshot.id.desc()))]


@router.get("/history/{snapshot_id}")
def snapshot(company_id: int, snapshot_id: int, user: User = Depends(sec.current_user), db: Session = Depends(get_db)):
    get_company(db, company_id, user)
    s = db.get(AnalysisSnapshot, snapshot_id)
    if not s or s.company_id != company_id:
        raise HTTPException(404, "Snapshot not found")
    return {"id": s.id, "created_at": iso(s.created_at), "trigger": s.trigger, "basis": s.basis,
            "engine_version": s.engine_version, "input_versions": s.input_versions, "outputs": list(s.outputs.values())}


@router.get("/report.pdf")
def report_pdf(company_id: int, basis: str | None = None, view: str = "latest", start: int | None = None,
               end: int | None = None, valuation_year: int | None = None, market_id: int | None = None,
               prepared_by: str = "", include_email: bool = False,
               user: User = Depends(sec.current_user), db: Session = Depends(get_db)):
    company = get_company(db, company_id)
    data = build_analysis(db, company, basis, view, start, end, valuation_year, market_id)
    prepared_by = " ".join(prepared_by.split())[:120]
    # The generating user's email is private by default: it is printed only when the person asks for it.
    pdf = render_pdf(company_out(db, company), data, prepared_by=prepared_by, email=user.email if include_email else "")
    _mark_viewed(db, user, company, "report_exported",
                 f"PDF, {data['basis']} basis" + (", email printed" if include_email else ""))
    db.commit()
    slug = re.sub(r"[^A-Za-z0-9]+", "_", company.name).strip("_") or "company"
    return Response(pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{slug}_report.pdf"'})
