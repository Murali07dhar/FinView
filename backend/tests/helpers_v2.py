"""Zeta (fictional): four standalone years with every input the V2 formulas and scores need.
All figures are absolute INR and chosen so the V2 expected values can be worked by hand in the tests."""
from datetime import date
from decimal import Decimal

from finlens_engine.model import CompanySettings, Dataset, MarketData, Period, Value

NA = ("not_applicable",)

ZETA = {
    2022: dict(revenue=1000, cogs=600, sga=100, da=40, ebit=150, interest_expense=20, pbt=130, tax_expense=39, net_income=91,
               total_assets=1000, current_assets=400, current_liabilities=200, cash=80, retained_earnings=200,
               total_liabilities=560, parent_equity=440, lt_borrowings=150, st_borrowings=50, current_lt_debt=NA,
               trade_receivables=100, net_ppe=300, shares_outstanding=100, ocf=100, capex=60, dividends_paid="27.3"),
    2023: dict(revenue=1100, cogs=660, sga=121, da=44, ebit=165, interest_expense=22, pbt=140, tax_expense=42, net_income=98,
               total_assets=1100, current_assets=450, current_liabilities=220, cash=90, retained_earnings=280,
               total_liabilities=600, parent_equity=500, lt_borrowings=160, st_borrowings=50, current_lt_debt=NA,
               trade_receivables=121, net_ppe=330, shares_outstanding=100, ocf=110, capex=70, dividends_paid="24.5"),
    2024: dict(revenue=1250, cogs=725, sga=125, da=50, ebit=200, interest_expense=25, pbt=170, tax_expense=51, net_income=119,
               total_assets=1300, current_assets=520, current_liabilities=260, cash=100, retained_earnings=380,
               total_liabilities=700, parent_equity=600, lt_borrowings=120, st_borrowings=50, current_lt_debt=NA,
               trade_receivables=130, net_ppe=380, shares_outstanding=105, ocf=130, capex=90, dividends_paid="35.7"),
    2025: dict(revenue=1400, cogs=840, sga=154, da=56, ebit=196, interest_expense=28, pbt=160, tax_expense=48, net_income=112,
               total_assets=1500, current_assets=580, current_liabilities=330, cash=90, retained_earnings=480,
               total_liabilities=820, parent_equity=680, lt_borrowings=130, st_borrowings=60, current_lt_debt=NA,
               trade_receivables=168, net_ppe=430, shares_outstanding=105, ocf=100, capex=100, dividends_paid=28),
}


def _value(x):
    return Value(None, x[0]) if isinstance(x, tuple) else Value(Decimal(str(x)), "value")


def zeta(overrides=None, years=(2022, 2023, 2024, 2025), settings=None, basis="standalone"):
    """overrides = {year: {field: value | None (= missing) | NA}}"""
    periods = []
    for y in years:
        figures = {**ZETA[y], **(overrides or {}).get(y, {})}
        values = {k: _value(v) for k, v in figures.items() if v is not None}
        periods.append(Period(y, basis, "INR", "absolute", values, period_end=date(y, 3, 31),
                              declarations={"ebit_other_income": "excluded"},
                              source={"version_id": y, "version_no": 1, "fiscal_year": y, "source_ref": f"Fictional Zeta FY{y}",
                                      "data_nature": "reported"}))
    return Dataset(basis, periods, settings)


def zsettings(**kw):
    base = dict(manufacturer_flag="non_manufacturer", listing_status="listed")
    return CompanySettings(**{**base, **kw})


def zmarket(**kw):
    base = dict(as_of=date(2025, 6, 30), currency="INR", source="Fictional exchange close", share_price=None,
                market_cap=Decimal(1800), expected_eps=None, id=1)
    base.update(kw)
    return MarketData(**base)


def zeta_in_thousands(settings=None):
    """The same company restated in thousands (money figures divided by 1,000). Every score must be unchanged."""
    periods = []
    for y, fig in ZETA.items():
        values = {}
        for k, v in fig.items():
            if isinstance(v, tuple):
                values[k] = Value(None, v[0])
            elif k == "shares_outstanding":
                values[k] = _value(v)
            else:
                values[k] = Value(Decimal(str(v)) / 1000, "value")
        periods.append(Period(y, "standalone", "INR", "thousands", values, period_end=date(y, 3, 31),
                              declarations={"ebit_other_income": "excluded"},
                              source={"version_id": y, "version_no": 1, "fiscal_year": y, "source_ref": "x", "data_nature": "reported"}))
    return Dataset("standalone", periods, settings)
