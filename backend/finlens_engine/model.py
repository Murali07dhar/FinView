"""Input data structures consumed by the engine."""
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from .crosschecks import DEFAULT, Tolerances
from .fields import BASES, DECLARATIONS
from .units import multiplier


@dataclass(frozen=True)
class Value:
    amount: Decimal | None
    status: str = "value"     # value | estimated | missing | not_applicable | not_meaningful


MISSING = Value(None, "missing")


@dataclass
class Period:
    fiscal_year: int
    basis: str
    currency: str
    unit: str
    values: dict[str, Value]
    share_unit: str = "absolute"
    period_end: date | None = None
    declarations: dict[str, str] = field(default_factory=dict)
    source: dict = field(default_factory=dict)
    # field key -> {kind, confirmed_by, confirmed_at}: explicit human confirmations (V1.1)
    confirmations: dict[str, dict] = field(default_factory=dict)

    def __post_init__(self):
        if self.basis not in BASES:
            raise ValueError(f"Unknown reporting basis: {self.basis!r}")
        multiplier(self.unit)
        multiplier(self.share_unit)

    def get(self, key: str) -> Value:
        return self.values.get(key, MISSING)

    def declaration(self, key: str) -> str:
        return self.declarations.get(key) or DECLARATIONS[key][1]


@dataclass
class CompanySettings:
    industry_class: str = "non_financial"     # non_financial | bank | nbfc | insurance
    eps_basis: str = "diluted"                # diluted | basic
    ni_ocf_years: int = 2                     # consecutive years for "consistently"
    operating_margin_threshold_pp: Decimal | None = None
    tolerances: Tolerances = DEFAULT          # data-quality cross-check tolerances
    # ---- V2 ----
    manufacturer_flag: str = ""               # manufacturer | non_manufacturer | "" (not stated; never inferred)
    listing_status: str = ""                  # listed | unlisted | delisted | "" (not stated; never inferred)
    incremental_roic_years: int = 3           # D7 (pending): window n for F19
    incremental_roic_min_base_pct: Decimal | None = None   # optional user threshold for the F19 low-confidence flag
    roic_loss_treatment: str = "na"           # D8 (pending): na | no_tax  (ROIC when pre-tax income <= 0)
    beneish_cutoff: Decimal | None = None     # D4: no default. Raw score only until the owner sets one


class Dataset:
    """All periods of ONE company on ONE reporting basis."""

    def __init__(self, basis: str, periods: list[Period], settings: CompanySettings | None = None):
        if basis not in BASES:
            raise ValueError(f"Unknown reporting basis: {basis!r}")
        self.basis = basis
        self.settings = settings or CompanySettings()
        self.periods: dict[int, Period] = {}
        for p in periods:
            if p.basis != basis:
                raise ValueError("Consolidated and standalone data cannot be mixed in one analysis")
            if p.fiscal_year in self.periods:
                raise ValueError(f"Duplicate financial year {p.fiscal_year}")
            self.periods[p.fiscal_year] = p

    @property
    def years(self) -> list[int]:
        return sorted(self.periods)


@dataclass(frozen=True)
class MarketData:
    as_of: date
    currency: str
    source: str
    share_price: Decimal | None = None
    market_cap: Decimal | None = None
    market_cap_unit: str = "absolute"
    expected_eps: Decimal | None = None
    expected_eps_label: str = ""
    id: int | None = None
