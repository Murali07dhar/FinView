"""Hand-built fictional fixtures. Expected results in the tests are literal arithmetic
worked out from these figures, never produced by calling the engine."""
from datetime import date
from decimal import Decimal

from finlens_engine.model import CompanySettings, Dataset, MarketData, Period, Value

NA = ("not_applicable",)
NM = ("not_meaningful",)

ALPHA = {
    2023: dict(current_assets=500, total_assets=1000, cash=100, inventory=150, trade_receivables=120,
               current_liabilities=250, total_liabilities=600, st_borrowings=50, lt_borrowings=200,
               current_lt_debt=25, trade_payables=80, parent_equity=360, minority_interest=40,
               preference_capital=NA, revenue=1000, cogs=600, ebit=150, interest_expense=25, pbt=140,
               tax_expense=40, net_income=100, net_income_parent=90, da=50, eps_diluted="10", eps_basic="11",
               ocf=130, capex=60),
    2024: dict(current_assets=600, total_assets=1200, cash=140, inventory=170, trade_receivables=160,
               current_liabilities=300, total_liabilities=700, st_borrowings=60, lt_borrowings=220,
               current_lt_debt=20, trade_payables=100, parent_equity=440, minority_interest=60,
               preference_capital=NA, revenue=1200, cogs=720, ebit=180, interest_expense=30, pbt=160,
               tax_expense=40, net_income=120, net_income_parent=110, da=60, eps_diluted="12", eps_basic="13",
               ocf=150, capex=90),
    2025: dict(current_assets=660, total_assets=1400, cash=160, inventory=190, trade_receivables=200,
               current_liabilities=330, total_liabilities=800, st_borrowings=70, lt_borrowings=250,
               current_lt_debt=30, trade_payables=120, parent_equity=530, minority_interest=70,
               preference_capital=NA, revenue=1440, cogs=900, ebit="192.5", interest_expense="38.5", pbt=161,
               tax_expense=40, net_income=121, net_income_parent=111, da=72, eps_diluted="16.9", eps_basic="17.875",
               ocf=120, capex=150),
}


def value(x) -> Value:
    if isinstance(x, tuple):
        return Value(None, x[0])
    return Value(Decimal(str(x)), "value")


def period(year, figures, basis="consolidated", unit="absolute", currency="INR", scale=1, **declarations):
    values = {k: (value(v) if isinstance(v, tuple) else value(Decimal(str(v)) / Decimal(scale)
                  if not k.startswith("eps") else v)) for k, v in figures.items() if v is not None}
    decl = {"ebit_other_income": "excluded", **declarations}
    return Period(year, basis, currency, unit, values, period_end=date(year, 3, 31), declarations=decl,
                  source={"version_id": year, "version_no": 1, "fiscal_year": year,
                          "source_ref": f"Fictional annual report FY{year}", "data_nature": "reported"})


def alpha(overrides: dict | None = None, years=(2023, 2024, 2025), basis="consolidated",
          settings: CompanySettings | None = None, units: dict | None = None, **declarations):
    """Alpha (fictional). overrides = {year: {field: value | None (= missing)}}."""
    periods = []
    for y in years:
        figures = {**ALPHA[y], **(overrides or {}).get(y, {})}
        unit, scale = (units or {}).get(y, ("absolute", 1))
        periods.append(period(y, figures, basis, unit, scale=scale, **declarations))
    return Dataset(basis, periods, settings)


def market(**kw):
    base = dict(as_of=date(2024, 6, 30), currency="INR", source="Fictional exchange close",
                share_price=Decimal(240), market_cap=Decimal(2200), expected_eps=Decimal(12), id=1)
    base.update(kw)
    return MarketData(**base)
