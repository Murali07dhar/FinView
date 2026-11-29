"""Persisting statement datasets and turning them into engine inputs."""
import calendar
from datetime import date
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from finlens_engine.fields import DECLARATIONS
from finlens_engine.model import CompanySettings, Dataset, Period, Value
from finlens_engine.validation import validate_dataset

from ..models import Company, DatasetVersion, FinancialPeriod, LineValue, now

VIEWS = ("latest", "original")


def periods_of(db: Session, company_id: int, basis: str | None = None) -> list[FinancialPeriod]:
    q = (select(FinancialPeriod).where(FinancialPeriod.company_id == company_id)
         .options(selectinload(FinancialPeriod.versions).selectinload(DatasetVersion.values))
         .order_by(FinancialPeriod.fiscal_year, FinancialPeriod.basis))
    if basis:
        q = q.where(FinancialPeriod.basis == basis)
    return list(db.scalars(q))


def select_version(period: FinancialPeriod, view: str) -> DatasetVersion | None:
    """latest: newest saved version. original: newest version saved before the first restatement."""
    versions = period.versions
    if view == "latest":
        return versions[-1] if versions else None
    before = []
    for v in versions:
        if v.data_nature == "restated":
            break
        before.append(v)
    return before[-1] if before else None


def source_of(period: FinancialPeriod, v: DatasetVersion) -> dict:
    return {
        "version_id": v.id, "version_no": v.version_no, "fiscal_year": period.fiscal_year, "basis": period.basis,
        "source_ref": v.source_ref, "filing_date": v.filing_date.isoformat() if v.filing_date else None,
        "filing_vintage": v.filing_vintage, "data_nature": v.data_nature, "entry_method": v.entry_method,
        "entered_by": v.entered_by, "entered_at": v.created_at.isoformat(timespec="seconds") + "Z",
        "restated_later": any(o.data_nature == "restated" and o.version_no > v.version_no for o in period.versions),
        "version_count": len(period.versions),
    }


def engine_period(period: FinancialPeriod, v: DatasetVersion) -> Period:
    values = {x.field_key: Value(None if x.amount is None else Decimal(x.amount), x.status) for x in v.values}
    return Period(period.fiscal_year, period.basis, v.currency, v.unit, values, share_unit=v.share_unit,
                  period_end=v.period_end, declarations=dict(v.declarations), source=source_of(period, v))


def company_settings(c: Company) -> CompanySettings:
    threshold = c.operating_margin_threshold_pp
    return CompanySettings(c.industry_class, c.eps_basis, c.ni_ocf_years,
                           Decimal(threshold) if threshold else None)


def load_dataset(db: Session, company: Company, basis: str, view: str = "latest") -> tuple[Dataset, list[str]]:
    periods, notices = [], []
    for p in periods_of(db, company.id, basis):
        v = select_version(p, view)
        if v is None:
            notices.append(f"FY{p.fiscal_year} has no as-originally-reported version (only restated data) and is excluded")
            continue
        periods.append(engine_period(p, v))
    return Dataset(basis, periods, company_settings(company)), notices


def default_period_end(company: Company, fiscal_year: int) -> date:
    last = calendar.monthrange(fiscal_year, company.fye_month)[1]
    return date(fiscal_year, company.fye_month, min(company.fye_day, last))


def find_period(db: Session, company_id: int, fiscal_year: int, basis: str) -> FinancialPeriod | None:
    return db.scalar(select(FinancialPeriod).where(
        FinancialPeriod.company_id == company_id, FinancialPeriod.fiscal_year == fiscal_year,
        FinancialPeriod.basis == basis))


def check_dataset(db: Session, company: Company, meta: dict, values: dict) -> dict:
    """Shared by manual entry and import: validation plus database-aware checks."""
    m, clean, errors, warnings = validate_dataset(meta, values)
    existing = None
    if m["fiscal_year"] and m["basis"] in ("consolidated", "standalone"):
        existing = find_period(db, company.id, m["fiscal_year"], m["basis"])
    if m["currency"] and m["currency"] != company.currency:
        warnings.append({"field": "currency", "message": f"Dataset currency {m['currency']} differs from the company "
                         f"currency {company.currency}; cross-currency calculations will be N/A"})
    current = existing.versions[-1] if existing and existing.versions else None
    lost = []
    if current:
        if not m["change_note"]:
            errors.append({"field": "change_note", "message": "Explain why this financial year is being updated"})
        for key, (_, default, label) in DECLARATIONS.items():
            before = current.declarations.get(key, default)
            if before != default and not str(meta.get(key) or "").strip():
                errors.append({"field": key, "message": f"The current version declares '{label}' as '{before}'. "
                               "State it explicitly (it is not carried forward or reset silently)."})
        if (not meta.get("period_end") and current.period_end != default_period_end(company, m["fiscal_year"])):
            errors.append({"field": "period_end", "message": f"The current version ends {current.period_end}. "
                           "State the period end explicitly."})
        for key, label in (("filing_date", "Filing date"), ("filing_vintage", "Filing year")):
            if getattr(current, key) and not meta.get(key):
                warnings.append({"field": key, "message": f"{label} of the current version ({getattr(current, key)}) "
                                 "will be blank in the new version"})
        lost = sorted(x.field_key for x in current.values
                      if x.status != "missing" and x.field_key not in clean)
        if lost:
            warnings.append({"field": "values", "message": "Previously recorded fields will become Missing: " + ", ".join(lost)})
    return {"meta": m, "values": clean, "errors": errors, "warnings": warnings, "lost_fields": lost,
            "existing_version_id": current.id if current else None,
            "next_version_no": (current.version_no + 1) if current else 1}


def write_version(db: Session, company: Company, checked: dict, user_email: str, entry_method: str) -> DatasetVersion:
    """Append a new immutable version. Caller commits."""
    if checked["errors"]:
        raise HTTPException(422, {"message": "Validation failed", "errors": checked["errors"],
                                  "warnings": checked["warnings"]})
    m = checked["meta"]
    period = find_period(db, company.id, m["fiscal_year"], m["basis"])
    if period is None:
        period = FinancialPeriod(company_id=company.id, fiscal_year=m["fiscal_year"], basis=m["basis"])
        db.add(period)
        db.flush()
    version = DatasetVersion(
        period=period, version_no=checked["next_version_no"], currency=m["currency"], unit=m["unit"],
        share_unit=m["share_unit"], period_end=m["period_end"] or default_period_end(company, m["fiscal_year"]),
        data_nature=m["data_nature"], source_ref=m["source_ref"], filing_date=m["filing_date"],
        filing_vintage=m["filing_vintage"], change_note=m["change_note"], declarations=m["declarations"],
        entry_method=entry_method, entered_by=user_email)
    version.values = [LineValue(field_key=k, status=v["status"], note=v["note"],
                                amount=None if v["amount"] is None else str(v["amount"]))
                      for k, v in checked["values"].items()]
    db.add(version)
    company.statements_updated_at = now()
    db.flush()
    return version
