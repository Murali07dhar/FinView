import calendar
import re
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from finlens_engine.classification import LISTING_STATUSES, MANUFACTURER_FLAGS, SUB_INDUSTRIES, check_segment_mix
from finlens_engine.validation import parse_amount

Role = Literal["admin", "analyst", "viewer"]
EMAIL = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class LoginIn(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=200)


class PasswordChange(BaseModel):
    current_password: str = Field(max_length=200)
    new_password: str = Field(min_length=10, max_length=200)


class AccountIn(BaseModel):
    """No whitespace stripping: a password is stored exactly as typed."""
    model_config = ConfigDict(extra="forbid")


class UserIn(AccountIn):
    email: str = Field(pattern=EMAIL, max_length=254)
    name: str = Field(min_length=1, max_length=120, pattern=r"\S")
    role: Role
    password: str = Field(min_length=10, max_length=200)


class UserPatch(AccountIn):
    role: Role | None = None
    is_active: bool | None = None
    password: str | None = Field(default=None, min_length=10, max_length=200)


class CompanyIn(Strict):
    name: str = Field(min_length=1, max_length=200)
    industry: str = Field(min_length=1, max_length=120)
    sector: str = Field(min_length=1, max_length=120)
    industry_class: Literal["non_financial", "bank", "nbfc", "insurance"]
    country: str = Field(min_length=1, max_length=80)
    currency: str
    fye_month: int = Field(ge=1, le=12)
    fye_day: int = Field(ge=1, le=31)
    ticker: str = Field(default="", max_length=30)
    description: str = Field(default="", max_length=5000)
    reporting_basis: Literal["consolidated", "standalone"]
    eps_basis: Literal["diluted", "basic"] = "diluted"
    ni_ocf_years: int = Field(default=2, ge=1, le=10)
    operating_margin_threshold_pp: str | None = None
    # V2 settings
    incremental_roic_years: int = Field(default=3, ge=1, le=10)
    incremental_roic_min_base_pct: str | None = None
    roic_loss_treatment: Literal["na", "no_tax"] = "na"
    # V1.1 structured classification. All optional so that existing companies stay valid.
    sub_industry: str = Field(default="", max_length=120)
    exchange: str = Field(default="", max_length=60)
    listing_status: str = ""
    manufacturer_flag: str = ""
    segment_mix: list[dict] = Field(default_factory=list)
    sector_notes: str = Field(default="", max_length=3000)

    @field_validator("sub_industry")
    @classmethod
    def sub_industry_listed(cls, v):
        if v and v not in SUB_INDUSTRIES:
            raise ValueError("Choose a sub-industry from the list")
        return v

    @field_validator("listing_status")
    @classmethod
    def listing_known(cls, v):
        if v and v not in LISTING_STATUSES:
            raise ValueError("Listing status must be one of: " + ", ".join(LISTING_STATUSES))
        return v

    @field_validator("manufacturer_flag")
    @classmethod
    def manufacturer_known(cls, v):
        if v and v not in MANUFACTURER_FLAGS:
            raise ValueError("Choose manufacturer or non-manufacturer")
        return v

    @field_validator("segment_mix", mode="before")
    @classmethod
    def segments(cls, v):
        clean, errors = check_segment_mix(v)
        if errors:
            raise ValueError("; ".join(errors))
        return clean

    @field_validator("currency")
    @classmethod
    def currency_code(cls, v):
        v = v.upper()
        if not re.match(r"^[A-Z]{3}$", v):
            raise ValueError("Use a 3-letter currency code, e.g. INR")
        return v

    @field_validator("operating_margin_threshold_pp")
    @classmethod
    def threshold(cls, v):
        if v in (None, ""):
            return None
        d = parse_amount(v)
        if not 0 < d <= 1000:
            raise ValueError("Threshold must be a positive number of percentage points")
        return str(d)

    @field_validator("incremental_roic_min_base_pct")
    @classmethod
    def min_base(cls, v):
        if v in (None, ""):
            return None
        d = parse_amount(v)
        if not 0 < d <= 1000:
            raise ValueError("The threshold must be a positive percentage of starting invested capital")
        return str(d)

    @model_validator(mode="after")
    def valid_day(self):
        if self.fye_day > calendar.monthrange(2024, self.fye_month)[1]:
            raise ValueError("Financial year-end day does not exist in that month")
        return self


class DeleteCompany(BaseModel):
    confirm_name: str


class DatasetIn(BaseModel):
    meta: dict
    values: dict[str, dict]
    base_version_id: int | None = None


class DeletePeriod(BaseModel):
    confirm: str


class MarketIn(Strict):
    as_of: date
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    share_price: str | None = None
    market_cap: str | None = None
    market_cap_unit: Literal["absolute", "thousands", "lakhs", "millions", "crores", "billions"]
    expected_eps: str | None = None
    expected_eps_label: str = Field(default="", max_length=120)
    source: str = Field(min_length=1, max_length=500)

    @field_validator("share_price", "market_cap", "expected_eps")
    @classmethod
    def number(cls, v, info):
        if v in (None, ""):
            return None
        d = parse_amount(v)
        if info.field_name != "expected_eps" and d < 0:
            raise ValueError("Cannot be negative")
        return str(d)

    @model_validator(mode="after")
    def something(self):
        if self.share_price is None and self.market_cap is None and self.expected_eps is None:
            raise ValueError("Enter at least one market figure")
        if self.expected_eps is not None and not self.expected_eps_label:
            raise ValueError("Describe the expected EPS estimate (period and whose estimate)")
        if self.as_of > date.today():
            raise ValueError("Market data date cannot be in the future")
        return self


class ConfirmNoPreference(Strict):
    """The person states that no preference share capital was issued. Nothing is inferred."""
    confirmed: bool
    note: str = Field(default="", max_length=300)


class MappingIn(BaseModel):
    mapping: dict[str, str | None]
    token: str | None = None
    acknowledge_replacements: bool = False
    change_note: str = Field(default="", max_length=1000)
