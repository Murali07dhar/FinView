"""V2.1 formulas: F8, F9, F19, F76 to F79. Expected values are literal arithmetic on the Zeta figures (helpers_v2)."""
import math
from decimal import Decimal

import pytest

from finlens_engine.formulas import ALIASES, REGISTRY, evaluate
from finlens_engine.model import CompanySettings
from helpers_v2 import zeta, zsettings, NA

IDS = ("F8", "F9", "F19", "F76", "F77", "F78", "F79")


def close(actual, expected):
    return actual is not None and math.isclose(float(actual), float(expected), rel_tol=1e-9, abs_tol=1e-9)


def run(fid, ds=None, year=2025):
    return evaluate(fid, ds or zeta(settings=zsettings()), year)


# ---------------------------------------------------------------- 1. normal values (FY2025 unless stated)
NORMAL = {
    "F8": (2025, (112 - 100) / 1400 * 100),
    "F9": (2025, 100 / 112),
    # n = 3: NOPAT 137.2 (196 x 0.7) vs 105 (150 x 0.7); invested capital 780 (190 + 680 - 90) vs 560 (200 + 440 - 80)
    "F19": (2025, (196 * (1 - 48 / 160) - 150 * (1 - 39 / 130)) / ((60 + 130 + 680 - 90) - (50 + 150 + 440 - 80)) * 100),
    "F76": (2024, (105 - 100) / 100 * 100),
    "F77": (2025, 28 / 112 * 100),
    "F78": (2025, (112 - 28) / 112 * 100),
    # b = 0.75, ROE on closing equity = 112 / 680
    "F79": (2025, (0.75 * (112 / 680)) / (1 - 0.75 * (112 / 680)) * 100),
}


@pytest.mark.parametrize("fid", IDS)
def test_normal(fid, record):
    year, expected = NORMAL[fid]
    r = run(fid, year=year)
    record(fid, "01 normal values", f"Zeta (fictional) FY{year}", f"{expected:.8g}", r["value"] or r["display"],
           r["status"] == "ok" and close(r["value"], expected))


def test_every_v2_formula_is_registered_and_in_the_matrix():
    assert set(IDS) == {f for f in REGISTRY if f in IDS} and set(NORMAL) == set(IDS)
    assert REGISTRY["F8"].category == "earnings_quality" and REGISTRY["F77"].category == "shareholder"


def test_f19_other_window_n1(record):
    # n = 1: NOPAT 137.2 vs 140 (200 x 0.7); invested capital 780 vs 670 (170 + 600 - 100)
    ds = zeta(settings=zsettings(incremental_roic_years=1))
    r = run("F19", ds)
    expected = (196 * 0.7 - 200 * 0.7) / (780 - 670) * 100
    record("F19", "01 normal values", "window n = 1", f"{expected:.8g}", r["value"], close(r["value"], expected))
    assert "Window n = 1 year(s)" in " ".join(r["assumptions"])


def test_f10_is_an_alias_of_f8_not_a_second_metric():
    assert ALIASES == {"F10": "F8"} and "F10" not in REGISTRY
    a, b = run("F10"), run("F8")
    assert a == b and a["formula_id"] == "F8"


# ---------------------------------------------------------------- 2. zero denominators
def test_zero_denominators(record):
    cases = {
        "F8": zeta({y: {"total_assets": 0} for y in (2024, 2025)}, settings=zsettings()),
        "F9": zeta({2025: {"net_income": 0}}, settings=zsettings()),
        "F76": zeta({2024: {"shares_outstanding": 0}}, settings=zsettings()),
        "F19": zeta({y: {"st_borrowings": 0, "lt_borrowings": 0, "parent_equity": 100, "cash": 100, "total_liabilities": 1}
                     for y in (2022, 2025)}, settings=zsettings()),
    }
    for fid, ds in cases.items():
        r = run(fid, ds)
        record(fid, "02 zero denominator", "denominator set to zero", "N/A, ZERO_DENOMINATOR",
               f"{r['status']} {r['reason_code']}", r["status"] == "na" and r["reason_code"] == "ZERO_DENOMINATOR" and r["value"] is None)


# ---------------------------------------------------------------- 3. missing input
@pytest.mark.parametrize("fid,year,missing", [
    ("F8", 2025, {2025: {"ocf": None}}), ("F9", 2025, {2025: {"ocf": None}}), ("F19", 2025, {2022: {"pbt": None}}),
    ("F76", 2025, {2024: {"shares_outstanding": None}}), ("F77", 2025, {2025: {"dividends_paid": None}}),
    ("F78", 2025, {2025: {"net_income": None}}), ("F79", 2025, {2025: {"parent_equity": None}}),
])
def test_missing_input_is_na_never_zero(fid, year, missing, record):
    r = run(fid, zeta(missing, settings=zsettings()), year)
    record(fid, "03 missing input", str(missing), "N/A, value None", f"{r['display']} {r['value']}",
           r["status"] == "na" and r["value"] is None and "issing" in r["reason"])


# ---------------------------------------------------------------- 4. negative and N/A propagation (F77 to F79)
@pytest.mark.parametrize("fid", ["F77", "F78", "F79"])
@pytest.mark.parametrize("ni", [0, -10])
def test_payout_family_is_na_when_net_income_is_zero_or_negative(fid, ni, record):
    r = run(fid, zeta({2025: {"net_income": ni}}, settings=zsettings()))
    record(fid, "04 negative", f"net income {ni}", "N/A NON_POSITIVE_EARNINGS", f"{r['status']} {r['reason_code']}",
           r["status"] == "na" and r["reason_code"] == "NON_POSITIVE_EARNINGS" and r["value"] is None)


def test_negative_equity_makes_higgins_not_meaningful(record):
    r = run("F79", zeta({2025: {"parent_equity": -50}}, settings=zsettings()))
    record("F79", "04 negative", "closing equity -50", "N/M", f"{r['status']} {r['reason_code']}", r["status"] == "nm")


def test_dividends_above_net_income_give_negative_retention_with_warning():
    r78 = run("F78", zeta({2025: {"dividends_paid": 140}}, settings=zsettings()))
    assert close(r78["value"], (112 - 140) / 112 * 100) and any("exceed net income" in w for w in r78["warnings"])
    r79 = run("F79", zeta({2025: {"dividends_paid": 140}}, settings=zsettings()))
    b = (112 - 140) / 112
    assert close(r79["value"], b * (112 / 680) / (1 - b * (112 / 680)) * 100) and r79["warnings"]


def test_f9_negative_net_income_is_computed_with_a_warning():
    r = run("F9", zeta({2025: {"net_income": -20}}, settings=zsettings()))
    assert close(r["value"], 100 / -20) and any("difficult to interpret" in w for w in r["warnings"])


def test_f8_sign_positive_means_earnings_exceed_cash_flow():
    r = run("F8", zeta({2025: {"ocf": 200}}, settings=zsettings()))
    assert close(r["value"], (112 - 200) / 1400 * 100) and Decimal(r["value"]) < 0


def test_f19_low_confidence_when_invested_capital_falls(record):
    # FY2025 invested capital pushed below FY2022's 560: 60 + 130 + 400 - 90 = 500
    ds = zeta({2025: {"parent_equity": 400, "total_liabilities": 1100}}, settings=zsettings())
    r = run("F19", ds)
    expected = (196 * 0.7 - 105) / (500 - 560) * 100
    record("F19", "04 negative", "change in invested capital -60", f"{expected:.8g} low confidence", r["value"],
           r["status"] == "ok" and close(r["value"], expected) and r["low_confidence"])
    assert any("fell over the window" in x for x in r["low_confidence_reasons"])


def test_f19_low_confidence_only_below_a_user_threshold():
    # change in invested capital 220 against 560 starting: 220 < 50% of 560 (280) -> flagged; 30% (168) -> not flagged
    flagged = run("F19", zeta(settings=zsettings(incremental_roic_min_base_pct=Decimal(50))))
    clear = run("F19", zeta(settings=zsettings(incremental_roic_min_base_pct=Decimal(30))))
    default = run("F19")
    assert flagged["low_confidence"] and "set by the user" in flagged["low_confidence_reasons"][0]
    assert not clear["low_confidence"] and not default["low_confidence"]


# ---------------------------------------------------------------- 5. insufficient history
def test_insufficient_history(record):
    r = run("F19", zeta(years=(2023, 2024, 2025)))
    record("F19", "05 insufficient history", "no FY2022", "N/A", f"{r['status']} {r['reason']}",
           r["status"] == "na" and "FY2022" in r["reason"])
    for fid in ("F76", "F8"):
        r = run(fid, zeta(years=(2025,)), 2025)
        record(fid, "05 insufficient history", "FY2025 only", "N/A", r["display"], r["status"] == "na")


# ---------------------------------------------------------------- 6. D8: ROIC under zero or negative pre-tax income
LOSS = {2025: {"pbt": -10, "tax_expense": 0, "net_income": -10}}


def test_f18_is_unchanged_by_default_when_pbt_is_not_positive(record):
    r = evaluate("F18", zeta(LOSS, settings=zsettings()), 2025)
    record("F18", "06 pre-tax loss, default", "PBT -10", "N/A NON_POSITIVE_PBT", f"{r['status']} {r['reason_code']}",
           r["status"] == "na" and r["reason_code"] == "NON_POSITIVE_PBT")


def test_f18_and_f19_with_the_no_tax_setting_use_ebit_untaxed(record):
    ds = zeta(LOSS, settings=zsettings(roic_loss_treatment="no_tax"))
    f18 = evaluate("F18", ds, 2025)
    # invested capital 780 (closing 2025) and 670 (2024): average 725; NOPAT = EBIT 196
    expected = 196 / ((780 + 670) / 2) * 100
    record("F18", "06 pre-tax loss, setting", "PBT -10, no_tax", f"{expected:.8g}", f18["value"], close(f18["value"], expected))
    assert any("no tax applied" in a for a in f18["assumptions"]) and any("no tax applied" in w for w in f18["warnings"])
    f19 = evaluate("F19", ds, 2025)
    assert close(f19["value"], (196 - 105) / 220 * 100)


def test_f19_follows_the_default_na_when_either_year_has_a_pretax_loss():
    r = run("F19", zeta({2022: {"pbt": -5, "tax_expense": 0}}, settings=zsettings()))
    assert r["status"] == "na" and "FY2022" in r["reason"] and r["reason_code"] == "NON_POSITIVE_PBT"


# ---------------------------------------------------------------- 7. units and trace
@pytest.mark.parametrize("fid", IDS)
def test_restating_in_thousands_changes_no_result(fid):
    from helpers_v2 import ZETA, _value
    from datetime import date
    from finlens_engine.model import Dataset, Period, Value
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
    scaled = Dataset("standalone", periods, zsettings())
    year = NORMAL[fid][0]
    a, b = evaluate(fid, scaled, year), evaluate(fid, zeta(settings=zsettings()), year)
    assert a["status"] == b["status"] == "ok" and a["value"] == b["value"]


@pytest.mark.parametrize("fid", IDS)
def test_trace_carries_inputs_version_and_expression(fid):
    r = run(fid, year=NORMAL[fid][0])
    assert r["formula_version"] == "1.0" and r["expression"] and r["inputs"]
    assert all(i["source"].get("version_id") for i in r["inputs"])


def test_consolidated_payout_uses_parent_net_income():
    ds = zeta({2025: {"net_income_parent": 100, "minority_interest": 12, "net_income": 112}}, settings=zsettings(), basis="consolidated")
    r = run("F77", ds)
    assert close(r["value"], 28 / 100 * 100) and any("Consolidated basis" in a for a in r["assumptions"])


def test_banks_nbfcs_insurers_are_withheld():
    for kind in ("bank", "nbfc", "insurance"):
        for fid in IDS:
            r = run(fid, zeta(settings=zsettings(industry_class=kind)), NORMAL[fid][0])
            assert r["status"] == "na" and r["reason_code"] == "UNSUPPORTED_INDUSTRY"
