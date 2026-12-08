from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import String, cast, func, or_, select
from sqlalchemy.orm import Session

from .. import security as sec
from ..db import get_db
from ..models import AuditLog, Company, DatasetVersion, FinancialPeriod, User, now
from finlens_engine.classification import LISTING_STATUSES, MANUFACTURER_FLAGS, SUB_INDUSTRIES, SUB_INDUSTRY_GROUPS

from ..schemas import CompanyIn, DeleteCompany
from ..services.snapshots import take_snapshot

router = APIRouter(prefix="/api")


def iso(dt):
    return dt.isoformat(timespec="seconds") + "Z" if dt else None


def get_company(db: Session, company_id: int, admin_view: User | None = None) -> Company:
    """An archived company is hidden from everyone except an administrator reading it for audit."""
    c = db.get(Company, company_id)
    if not c or (c.archived_at and not (admin_view and admin_view.role == "admin")):
        raise HTTPException(404, "Company not found")
    return c


def company_out(db: Session, c: Company) -> dict:
    rows = db.execute(select(FinancialPeriod.fiscal_year, FinancialPeriod.basis)
                      .where(FinancialPeriod.company_id == c.id, FinancialPeriod.archived_at.is_(None))
                      .order_by(FinancialPeriod.fiscal_year)).all()
    years = {"consolidated": [], "standalone": []}
    for year, basis in rows:
        years[basis].append(year)
    fields = ("id", "name", "industry", "sector", "industry_class", "country", "currency", "fye_month", "fye_day",
              "ticker", "description", "reporting_basis", "eps_basis", "ni_ocf_years",
              "operating_margin_threshold_pp", "is_sample", "sub_industry", "exchange", "listing_status",
              "manufacturer_flag", "segment_mix", "sector_notes", "incremental_roic_years",
              "incremental_roic_min_base_pct", "roic_loss_treatment")
    out = {k: getattr(c, k) for k in fields}
    hint = f"{c.industry} {c.sector}".lower()
    out["classification_hint"] = (
        "The industry or sector text suggests a financial company, but it is classified as non-financial. "
        "V1 ratios are not designed for banks, NBFCs or insurers."
        if c.industry_class == "non_financial" and any(w in hint for w in ("bank", "nbfc", "insurance")) else None)
    out["sub_industry_unlisted"] = bool(c.sub_industry and c.sub_industry not in SUB_INDUSTRIES)
    out.update(years=years, archived_at=iso(c.archived_at), archived_by=c.archived_by, updated_at=iso(c.updated_at), statements_updated_at=iso(c.statements_updated_at),
               last_analysed_at=iso(c.last_analysed_at))
    return out


@router.get("/classification")
def classification(_: User = Depends(sec.current_user)):
    """The controlled lists behind the company classification fields."""
    return {"sub_industry_groups": SUB_INDUSTRY_GROUPS, "listing_statuses": LISTING_STATUSES,
            "manufacturer_flags": MANUFACTURER_FLAGS}


@router.get("/companies")
def list_companies(q: str = "", industry: str = "", sector: str = "", archived: bool = False,
                   sub_industry: str = "", listing_status: str = "", manufacturer_flag: str = "", exchange: str = "",
                   user: User = Depends(sec.current_user), db: Session = Depends(get_db)):
    if archived and user.role != "admin":
        raise HTTPException(403, "Only an administrator can view archived companies")
    query = select(Company).where(Company.archived_at.is_not(None) if archived else Company.archived_at.is_(None))
    query = query.order_by(Company.name)
    if q.strip():
        term = q.strip()
        query = query.where(or_(Company.name.icontains(term, autoescape=True),
                                Company.ticker.icontains(term, autoescape=True),
                                Company.sub_industry.icontains(term, autoescape=True),
                                Company.exchange.icontains(term, autoescape=True),
                                Company.description.icontains(term, autoescape=True),
                                cast(Company.segment_mix, String).icontains(term, autoescape=True)))
    if industry:
        query = query.where(Company.industry == industry)
    if sector:
        query = query.where(Company.sector == sector)
    for column, wanted in ((Company.sub_industry, sub_industry), (Company.listing_status, listing_status),
                           (Company.manufacturer_flag, manufacturer_flag), (Company.exchange, exchange)):
        if wanted:
            query = query.where(column == wanted)
    return {
        "companies": [company_out(db, c) for c in db.scalars(query)],
        "industries": list(db.scalars(select(Company.industry).where(Company.archived_at.is_(None)).distinct().order_by(Company.industry))),
        "sectors": list(db.scalars(select(Company.sector).where(Company.archived_at.is_(None)).distinct().order_by(Company.sector))),
    }


def _check_name(db, name, ignore_id=None):
    other = db.scalar(select(Company).where(func.lower(Company.name) == name.lower()))
    if other and other.id != ignore_id:
        raise HTTPException(409, "A company with this name already exists" +
                            (" (it is archived; an administrator can restore it)" if other.archived_at else ""))


@router.post("/companies", status_code=201)
def create_company(body: CompanyIn, user: User = Depends(sec.analyst), db: Session = Depends(get_db)):
    _check_name(db, body.name)
    c = Company(**body.model_dump())
    db.add(c)
    db.flush()
    sec.audit(db, user, "company_created", c)
    db.commit()
    return company_out(db, c)


@router.get("/companies/{company_id}")
def read_company(company_id: int, user: User = Depends(sec.current_user), db: Session = Depends(get_db)):
    return company_out(db, get_company(db, company_id, user))


@router.put("/companies/{company_id}")
def update_company(company_id: int, body: CompanyIn, user: User = Depends(sec.analyst),
                   db: Session = Depends(get_db)):
    c = get_company(db, company_id)
    _check_name(db, body.name, c.id)
    new_values = body.model_dump()
    before = {k: getattr(c, k) for k in new_values}
    changed = [k for k, v in new_values.items() if before[k] != v]
    for k, v in new_values.items():
        setattr(c, k, v)
    if changed:
        sec.audit(db, user, "company_updated", c, ", ".join(changed), sec.diff(before, new_values, changed))
        take_snapshot(db, c, user.email, "Company settings changed: " + ", ".join(changed))
    db.commit()
    return company_out(db, get_company(db, company_id))


@router.delete("/companies/{company_id}")
def archive_company(company_id: int, body: DeleteCompany, user: User = Depends(sec.admin),
                    db: Session = Depends(get_db)):
    """Archive, never delete: financial years, versions, snapshots and the audit trail are all kept."""
    c = get_company(db, company_id)
    if body.confirm_name != c.name:
        raise HTTPException(400, "Type the exact company name to confirm archiving")
    periods = db.scalar(select(func.count(FinancialPeriod.id)).where(FinancialPeriod.company_id == c.id))
    c.archived_at, c.archived_by = now(), user.email
    sec.audit(db, user, "company_archived", c, f"{periods} financial year(s) and their history are retained",
              [{"field": "archived", "old": "no", "new": "yes"}])
    db.commit()
    return {"ok": True, "archived": True}


@router.post("/companies/{company_id}/restore")
def restore_company(company_id: int, user: User = Depends(sec.admin), db: Session = Depends(get_db)):
    c = db.get(Company, company_id)
    if not c or not c.archived_at:
        raise HTTPException(404, "Archived company not found")
    c.archived_at = c.archived_by = None
    sec.audit(db, user, "company_restored", c, "", [{"field": "archived", "old": "yes", "new": "no"}])
    db.commit()
    return company_out(db, c)


def _visible(db: Session, company_id: int) -> bool:
    c = db.get(Company, company_id)
    return bool(c and not c.archived_at)


@router.get("/dashboard")
def dashboard(_: User = Depends(sec.current_user), db: Session = Depends(get_db)):
    count = db.scalar(select(func.count(Company.id)).where(Company.archived_at.is_(None)))
    analysed = db.scalars(select(Company).where(Company.last_analysed_at.is_not(None), Company.archived_at.is_(None))
                          .order_by(Company.last_analysed_at.desc()).limit(6))
    versions = db.execute(
        select(DatasetVersion, FinancialPeriod, Company).join(FinancialPeriod, DatasetVersion.period_id == FinancialPeriod.id)
        .join(Company, FinancialPeriod.company_id == Company.id)
        .where(Company.archived_at.is_(None), FinancialPeriod.archived_at.is_(None))
        .order_by(DatasetVersion.id.desc()).limit(8)).all()
    activity = db.scalars(select(AuditLog).where(AuditLog.action.not_like("user_%"), AuditLog.action.not_like("login_%"),
                                              AuditLog.action.not_in(("logout", "password_changed", "password_change_failed")))
                          .order_by(AuditLog.id.desc()).limit(12))
    return {
        "company_count": count,
        "period_count": db.scalar(select(func.count(FinancialPeriod.id)).join(Company, FinancialPeriod.company_id == Company.id)
                                  .where(Company.archived_at.is_(None), FinancialPeriod.archived_at.is_(None))),
        "recently_analysed": [{"id": c.id, "name": c.name, "at": iso(c.last_analysed_at)} for c in analysed],
        "recently_updated": [{"company_id": c.id, "company": c.name, "fiscal_year": p.fiscal_year, "basis": p.basis,
                              "version_no": v.version_no, "data_nature": v.data_nature, "by": v.entered_by,
                              "at": iso(v.created_at)} for v, p, c in versions],
        "companies": [{"id": c.id, "name": c.name, "sector": c.sector, "is_sample": c.is_sample}
                      for c in db.scalars(select(Company).where(Company.archived_at.is_(None)).order_by(Company.name).limit(50))],
        "activity": [{"id": a.id, "at": iso(a.at), "user": a.user_email, "action": a.action,
                      "company_id": a.company_id if a.company_id and _visible(db, a.company_id) else None,
                      "company": a.company_name, "detail": a.detail} for a in activity],
    }
