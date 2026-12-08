"""Database schema. Inputs (versions, line values) are append-only and kept
separate from calculated outputs (analysis snapshots)."""
from datetime import date, datetime, timezone

from sqlalchemy import JSON, Boolean, Date, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class _Table:
    __table_args__: tuple | dict = {"sqlite_autoincrement": True}   # never reuse ids
    id: Mapped[int] = mapped_column(primary_key=True)


class User(_Table, Base):
    __tablename__ = "users"
    email: Mapped[str] = mapped_column(String(254), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(10))               # admin | analyst | viewer
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class UserSession(_Table, Base):
    __tablename__ = "sessions"
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    user: Mapped[User] = relationship()


class Company(_Table, Base):
    __tablename__ = "companies"
    name: Mapped[str] = mapped_column(String(200), unique=True)
    industry: Mapped[str] = mapped_column(String(120))
    sector: Mapped[str] = mapped_column(String(120))
    industry_class: Mapped[str] = mapped_column(String(20), default="non_financial")
    country: Mapped[str] = mapped_column(String(80))
    currency: Mapped[str] = mapped_column(String(3))
    fye_month: Mapped[int] = mapped_column(Integer)
    fye_day: Mapped[int] = mapped_column(Integer)
    ticker: Mapped[str] = mapped_column(String(30), default="")
    description: Mapped[str] = mapped_column(Text, default="")          # the business description
    sub_industry: Mapped[str] = mapped_column(String(120), default="", server_default="")
    exchange: Mapped[str] = mapped_column(String(60), default="", server_default="")
    listing_status: Mapped[str] = mapped_column(String(10), default="", server_default="")     # listed | unlisted | delisted | ""
    manufacturer_flag: Mapped[str] = mapped_column(String(20), default="", server_default="")  # manufacturer | non_manufacturer | ""
    segment_mix: Mapped[list] = mapped_column(JSON, default=list)       # [{name, share_percent}]
    sector_notes: Mapped[str] = mapped_column(Text, default="", server_default="")
    reporting_basis: Mapped[str] = mapped_column(String(12))    # preferred basis for analysis
    eps_basis: Mapped[str] = mapped_column(String(8), default="diluted")
    ni_ocf_years: Mapped[int] = mapped_column(Integer, default=2)
    operating_margin_threshold_pp: Mapped[str | None] = mapped_column(String(20), nullable=True)
    # V2 settings (owner decisions D7 and D8 pending; see docs/DECISIONS.md)
    incremental_roic_years: Mapped[int] = mapped_column(Integer, default=3, server_default="3")
    incremental_roic_min_base_pct: Mapped[str | None] = mapped_column(String(20), nullable=True)
    roic_loss_treatment: Mapped[str] = mapped_column(String(10), default="na", server_default="na")   # na | no_tax
    is_sample: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now, onupdate=now)
    statements_updated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_analysed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)   # archived, never deleted
    archived_by: Mapped[str | None] = mapped_column(String(254), nullable=True)
    periods: Mapped[list["FinancialPeriod"]] = relationship(back_populates="company", cascade="all, delete-orphan")
    market_entries: Mapped[list["MarketEntry"]] = relationship(cascade="all, delete-orphan")
    snapshots: Mapped[list["AnalysisSnapshot"]] = relationship(cascade="all, delete-orphan")
    imports: Mapped[list["ImportBatch"]] = relationship(cascade="all, delete-orphan")


class FinancialPeriod(Base):
    __tablename__ = "financial_periods"
    __table_args__ = (UniqueConstraint("company_id", "fiscal_year", "basis", name="uq_period"),
                      {"sqlite_autoincrement": True})
    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    fiscal_year: Mapped[int] = mapped_column(Integer)
    basis: Mapped[str] = mapped_column(String(12))
    archived_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    archived_by: Mapped[str | None] = mapped_column(String(254), nullable=True)
    company: Mapped[Company] = relationship(back_populates="periods")
    versions: Mapped[list["DatasetVersion"]] = relationship(
        back_populates="period", cascade="all, delete-orphan", order_by="DatasetVersion.version_no")


class DatasetVersion(Base):
    __tablename__ = "dataset_versions"
    __table_args__ = (UniqueConstraint("period_id", "version_no", name="uq_version"),
                      {"sqlite_autoincrement": True})
    id: Mapped[int] = mapped_column(primary_key=True)
    period_id: Mapped[int] = mapped_column(ForeignKey("financial_periods.id", ondelete="CASCADE"), index=True)
    version_no: Mapped[int] = mapped_column(Integer)
    currency: Mapped[str] = mapped_column(String(3))
    unit: Mapped[str] = mapped_column(String(12))
    share_unit: Mapped[str] = mapped_column(String(12))
    period_end: Mapped[date] = mapped_column(Date)
    data_nature: Mapped[str] = mapped_column(String(10))
    source_ref: Mapped[str] = mapped_column(String(500))
    filing_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    filing_vintage: Mapped[int | None] = mapped_column(Integer, nullable=True)
    change_note: Mapped[str] = mapped_column(Text, default="")
    declarations: Mapped[dict] = mapped_column(JSON, default=dict)
    entry_method: Mapped[str] = mapped_column(String(10), default="manual")     # manual | import | sample
    entered_by: Mapped[str] = mapped_column(String(254))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    content_hash: Mapped[str] = mapped_column(String(64), default="", server_default="")   # see integrity.py
    period: Mapped[FinancialPeriod] = relationship(back_populates="versions")
    values: Mapped[list["LineValue"]] = relationship(cascade="all, delete-orphan")
    confirmations: Mapped[list["FieldConfirmation"]] = relationship(cascade="all, delete-orphan")


class LineValue(Base):
    __tablename__ = "line_values"
    __table_args__ = (UniqueConstraint("version_id", "field_key", name="uq_line"),
                      {"sqlite_autoincrement": True})
    id: Mapped[int] = mapped_column(primary_key=True)
    version_id: Mapped[int] = mapped_column(ForeignKey("dataset_versions.id", ondelete="CASCADE"), index=True)
    field_key: Mapped[str] = mapped_column(String(60))
    status: Mapped[str] = mapped_column(String(16))
    amount: Mapped[str | None] = mapped_column(String(40), nullable=True)    # exact decimal text, as reported
    note: Mapped[str] = mapped_column(String(500), default="")


class FieldConfirmation(_Table, Base):
    """A person's explicit confirmation about one field of one dataset version (V1.1: 'none issued').

    Kept beside, not inside, the line values: the value stays a plain reported figure while this row
    records who confirmed it and when. Each confirmation is also written to the audit chain."""
    __tablename__ = "field_confirmations"
    version_id: Mapped[int] = mapped_column(ForeignKey("dataset_versions.id", ondelete="CASCADE"), index=True)
    field_key: Mapped[str] = mapped_column(String(60))
    kind: Mapped[str] = mapped_column(String(40))                      # none_issued
    confirmed_by: Mapped[str] = mapped_column(String(254))
    confirmed_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class MarketEntry(_Table, Base):
    __tablename__ = "market_data"
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    as_of: Mapped[date] = mapped_column(Date)
    currency: Mapped[str] = mapped_column(String(3))
    share_price: Mapped[str | None] = mapped_column(String(40), nullable=True)
    market_cap: Mapped[str | None] = mapped_column(String(40), nullable=True)
    market_cap_unit: Mapped[str] = mapped_column(String(12), default="absolute")
    expected_eps: Mapped[str | None] = mapped_column(String(40), nullable=True)
    expected_eps_label: Mapped[str] = mapped_column(String(120), default="")
    source: Mapped[str] = mapped_column(String(500))
    entered_by: Mapped[str] = mapped_column(String(254))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)   # retained for history


class AnalysisSnapshot(_Table, Base):
    __tablename__ = "analysis_snapshots"
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    basis: Mapped[str] = mapped_column(String(12))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    created_by: Mapped[str] = mapped_column(String(254))
    trigger: Mapped[str] = mapped_column(String(300))
    engine_version: Mapped[str] = mapped_column(String(20))
    input_versions: Mapped[dict] = mapped_column(JSON)
    outputs: Mapped[dict] = mapped_column(JSON)
    output_changes: Mapped[list] = mapped_column(JSON)
    input_changes: Mapped[list] = mapped_column(JSON)
    content_hash: Mapped[str] = mapped_column(String(64), default="", server_default="")


class ImportBatch(_Table, Base):
    __tablename__ = "import_batches"
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    filename: Mapped[str] = mapped_column(String(255))
    headers: Mapped[list] = mapped_column(JSON)
    rows: Mapped[list] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(10), default="pending")
    created_by: Mapped[str] = mapped_column(String(254))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    committed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class AuditLog(_Table, Base):
    __tablename__ = "audit_log"
    at: Mapped[datetime] = mapped_column(DateTime, default=now, index=True)
    user_email: Mapped[str] = mapped_column(String(254))
    action: Mapped[str] = mapped_column(String(40))
    company_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    company_name: Mapped[str] = mapped_column(String(200), default="")
    detail: Mapped[str] = mapped_column(String(500), default="")
    actor_role: Mapped[str] = mapped_column(String(10), default="", server_default="")
    changes: Mapped[list | None] = mapped_column(JSON, nullable=True)         # [{field, old, new}]; never secrets
    prev_hash: Mapped[str] = mapped_column(String(64), default="", server_default="")
    entry_hash: Mapped[str] = mapped_column(String(64), default="", server_default="")
