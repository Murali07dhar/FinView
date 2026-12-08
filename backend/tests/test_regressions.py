"""Regression and boundary tests added in the QA remediation. Expected values are worked out by
hand from the fixture figures in helpers.py (comments show the arithmetic), never taken from the engine."""
from datetime import date
from decimal import Decimal

import pytest

from finlens_engine import crosschecks as cc
from finlens_engine.formulas import evaluate
from finlens_engine.history import analyse, compare
from finlens_engine.model import CompanySettings
from finlens_engine.numfmt import fixed, rounded
from finlens_engine.validation import parse_amount, validate_dataset
from helpers import alpha, market

D = Decimal
META = dict(fiscal_year=2024, basis="consolidated", currency="INR", unit="absolute", share_unit="absolute",
            data_nature="reported", source_ref="Fictional AR", period_end="2024-03-31")


def risk_set(over=None, **kw):
    return {(w["rule_id"], tuple(w["years"])) for w in analyse(alpha(over, **kw))["risks"]}


# ---------------------------------------------------------------- gap 1: EV with preference capital
def test_ev_includes_positive_preference_capital():
    # FY2024: market cap 2200 + debt (60+220+20=300) + preference 50 + minority 60 - cash 140 = 2470
    r = evaluate("F50", alpha({2024: {"preference_capital": 50}}), 2024, market=market())
    assert r["status"] == "ok" and D(r["value"]) == D(2470)


def test_ev_preference_not_applicable_counts_as_zero():
    r = evaluate("F50", alpha(), 2024, market=market())
    assert D(r["value"]) == D(2420)                         # 2200 + 300 + 0 + 60 - 140


def test_ev_missing_preference_is_not_silently_zero():
    r = evaluate("F50", alpha({2024: {"preference_capital": None}}), 2024, market=market())
    assert r["status"] == "na"


# ---------------------------------------------------------------- gap 2: parent net income fallback
def test_parent_ni_both_not_applicable_falls_back_to_net_income():
    ds = alpha({2024: {"net_income_parent": ("not_applicable",), "minority_interest": ("not_applicable",)}})
    assert abs(D(evaluate("F47", ds, 2024, market=market())["value"]) - D(2200) / D(120)) < D("1e-9")


def test_parent_ni_only_one_input_not_applicable_does_not_fall_back():
    ds = alpha({2024: {"net_income_parent": ("not_applicable",)}})
    r = evaluate("F47", ds, 2024, market=market())
    assert r["status"] == "na"                              # must not quietly use consolidated 120


# ---------------------------------------------------------------- gap 3: R09 across missing years
OCF_LOW = {"ocf": 50}          # net income > OCF in that year (2023: 100 > 50)


def test_r09_not_triggered_across_a_gap_year():
    # FY2023 and FY2025 both have NI > OCF, but FY2024 is not in the data: not consecutive
    found = risk_set({2023: OCF_LOW}, years=(2023, 2025), settings=CompanySettings(ni_ocf_years=2))
    assert not any(r == "R09" for r, _ in found)


def test_r09_triggered_for_true_consecutive_run():
    found = risk_set({2023: OCF_LOW, 2024: {"ocf": 100}})    # 100>50, 120>100, 121>120
    assert ("R09", (2023, 2024, 2025)) in found


def test_r09_run_broken_by_a_normal_year():
    found = risk_set({2023: OCF_LOW})                         # 2024: 120 < 150 breaks; 2025 alone
    assert not any(r == "R09" for r, _ in found)


# ---------------------------------------------------------------- gap 4: % change from a zero base
def test_percent_change_from_zero_is_not_meaningful():
    rows = {r["formula_id"]: r for r in compare(alpha({2023: {"net_income": 0}}), 2023, 2024)}
    row = rows["D05"]
    assert row["change"] is not None and D(row["change"]) == D(120)
    assert row["percent_change"] is None and row["percent_change_status"] == "nm"


def test_percent_change_from_negative_base_not_meaningful_and_positive_base_computed():
    rows = {r["formula_id"]: r for r in compare(alpha({2023: {"net_income": -10}}), 2023, 2024)}
    assert rows["D05"]["percent_change_status"] == "nm"
    rows = {r["formula_id"]: r for r in compare(alpha(), 2023, 2024)}
    assert D(rows["D05"]["percent_change"]) == D(20)          # (120-100)/100


# ---------------------------------------------------------------- gap 5: ROE with zero equity
def test_roe_with_zero_equity_is_not_meaningful_not_an_error():
    r = evaluate("F16", alpha({2024: {"parent_equity": 0, "minority_interest": 0}}), 2024)
    assert r["status"] == "nm" and r["value"] is None and r["reason_code"] == "NON_POSITIVE_EQUITY"


def test_roe_with_negative_equity_is_not_meaningful():
    r = evaluate("F16", alpha({2024: {"parent_equity": -5, "minority_interest": 0}}), 2024)
    assert r["status"] == "nm"


# ---------------------------------------------------------------- gap 6: "improving" when D/E falls
def test_debt_to_equity_fall_is_improving_and_rise_is_deteriorating():
    # 2024 D/E = 300/240 = 1.25 ; 2025 D/E = 350/700 = 0.5 (lower is conventionally better)
    ds = alpha({2024: {"parent_equity": 240, "minority_interest": 0}, 2025: {"parent_equity": 700, "minority_interest": 0}})
    row = {r["formula_id"]: r for r in compare(ds, 2024, 2025)}["F22"]
    assert D(row["a"]["value"]) == D("1.25") and D(row["b"]["value"]) == D("0.5")
    assert row["direction"] == "decreased" and row["reading"] == "improving"
    row = {r["formula_id"]: r for r in compare(ds, 2025, 2024)}["F22"]
    assert row["direction"] == "increased" and row["reading"] == "deteriorating"


def test_unchanged_and_context_dependent_readings():
    rows = {r["formula_id"]: r for r in compare(alpha(), 2023, 2024)}
    assert rows["D01"]["reading"] == "context-dependent"      # revenue has no approved good/bad direction
    same = {r["formula_id"]: r for r in compare(alpha(), 2024, 2024)}
    assert same["F3"]["reading"] == "unchanged"


# ---------------------------------------------------------------- gap 7: period-end year, both directions
@pytest.mark.parametrize("end", ["2025-03-31", "2023-12-31"])
def test_period_end_year_must_match_fiscal_year_either_direction(end):
    _, _, errors, _ = validate_dataset({**META, "period_end": end}, {"revenue": {"amount": "5"}})
    assert any(e["field"] == "period_end" for e in errors)


def test_period_end_in_fiscal_year_is_accepted():
    _, _, errors, _ = validate_dataset({**META, "period_end": "2024-12-31"}, {"revenue": {"amount": "5"}})
    assert not any(e["field"] == "period_end" for e in errors)


# ---------------------------------------------------------------- gap 8: market date warning
def test_market_date_before_period_end_warns():
    r = evaluate("F47", alpha(), 2024, market=market(as_of=date(2024, 3, 30)))
    assert any("precedes the FY2024 period end" in w for w in r["warnings"])


@pytest.mark.parametrize("as_of", [date(2024, 3, 31), date(2024, 6, 30)])
def test_market_date_on_or_after_period_end_does_not_warn(as_of):
    r = evaluate("F47", alpha(), 2024, market=market(as_of=as_of))
    assert not any("precedes" in w for w in r["warnings"])


# ---------------------------------------------------------------- gap 9: D&A mismatch
def test_da_mismatch_warns_and_pl_figure_is_used():
    r = evaluate("F13", alpha({2024: {"da_cashflow": 70}}), 2024)      # EBITDA = 180 + 60 (P&L), not 250
    assert any("differs from the cash flow add-back" in w for w in r["warnings"])
    assert abs(D(r["value"]) - D(240) / D(1200) * 100) < D("1e-9")


def test_da_match_does_not_warn():
    r = evaluate("F13", alpha({2024: {"da_cashflow": 60}}), 2024)
    assert not any("add-back" in w for w in r["warnings"])


# ---------------------------------------------------------------- gap 10: R04 on an unchanged ratio
def test_r04_not_triggered_when_current_ratio_unchanged():
    # 2024: 600/300 = 2.0 ; 2025: 660/330 = 2.0
    assert not any(r == "R04" for r, _ in risk_set())


def test_r04_triggered_only_by_a_strict_fall():
    assert ("R04", (2024, 2025)) in risk_set({2025: {"current_assets": 659}})
    assert not any(r == "R04" for r, _ in risk_set({2025: {"current_assets": 661}}))


# ---------------------------------------------------------------- tolerances: identities
def test_identity_allowance_is_the_smaller_of_absolute_and_relative():
    t = cc.Tolerances()
    assert cc.identity_allowance(D(1000000), t) == D(1)       # 0.5% = 5000, absolute 1 is smaller
    assert cc.identity_allowance(D(50), t) == D("0.25")        # 0.5% of 50
    assert cc.identity_allowance(D(0), t) == D(0)


def test_balance_sheet_check_boundaries():
    def warns(assets, liabilities, equity):
        vals = {"total_assets": assets, "total_liabilities": liabilities, "parent_equity": equity}
        return any("does not balance" in w["message"] for w in
                   validate_dataset({**META, "basis": "standalone"}, {k: {"amount": str(v)} for k, v in vals.items()})[3])
    assert not warns(1000000, 600000, 400000)                  # exact
    assert not warns(1000000, 600000, 400001)                  # off by 1 on a large balance sheet: rounding
    assert warns(1000000, 600000, 400002)                      # off by 2
    assert not warns(100, 60, 40.2)                            # 0.2 <= 0.5% of 100 = 0.5
    assert warns(100, 60, 41)                                  # 1 > 0.5
    assert warns(10, 6, 4.2)                                   # 0.2 > 0.5% of 10 = 0.05 (small company)


# ---------------------------------------------------------------- EBIT cross-check
T = cc.Tolerances()


def test_ebit_within_tolerance_is_silent():
    # PBT 140 + interest 25 = 165 (other income included)
    assert cc.ebit_check(D(165), D(140), D(25), None, "included", T) == []
    assert cc.ebit_check(D(167), D(140), D(25), None, "included", T) == []      # 2/167 = 1.2% < 2%


def test_ebit_material_difference_is_flagged_and_not_replaced():
    msgs = cc.ebit_check(D(200), D(140), D(25), None, "included", T)           # 35 / 200 = 17.5%
    assert len(msgs) == 1 and "17.5%" in msgs[0] and "used as entered" in msgs[0]


def test_ebit_excluded_treatment_subtracts_other_income():
    # PBT 140 + 25 - other income 10 = 155
    assert cc.ebit_check(D(155), D(140), D(25), D(10), "excluded", T) == []
    assert cc.ebit_check(D(165), D(140), D(25), D(10), "excluded", T)


def test_ebit_not_stated_accepts_either_reading():
    assert cc.ebit_check(D(155), D(140), D(25), D(10), "not_stated", T) == []
    assert cc.ebit_check(D(165), D(140), D(25), D(10), "not_stated", T) == []


def test_ebit_missing_inputs_give_no_message():
    assert cc.ebit_check(None, D(1), D(1), None, "included", T) == []
    assert cc.ebit_check(D(1), D(1), None, None, "included", T) == []


# ---------------------------------------------------------------- EPS x shares versus net income
def test_eps_check_agrees_within_typed_rounding():
    # EPS 10.00 x 10,000,000 shares = 100,000,000 ; net income 10 crore = 100,000,000
    assert cc.eps_check("Diluted EPS", D("10.00"), D(10000000), D(10), "net income", "crores", "absolute", T) == []


def test_eps_check_flags_unit_mistake_with_factor_hint():
    # same EPS and shares but net income typed as 100 crore (a factor of 10 too large)
    msgs = cc.eps_check("Diluted EPS", D("10.00"), D(10000000), D(100), "net income", "crores", "absolute", T)
    assert len(msgs) == 1 and "factor of 10" in msgs[0]


def test_eps_check_share_unit_conversion():
    # 1.00 crore shares = 10,000,000 ; EPS 10 -> 100,000,000 = 10 crore
    assert cc.eps_check("EPS", D(10), D(1), D(10), "net income", "crores", "crores", T) == []


def test_eps_check_zero_shares_is_skipped():
    assert cc.eps_check("EPS", D(10), D(0), D(10), "net income", "crores", "absolute", T) == []


def test_eps_check_boundary_five_percent():
    # implied 10.00 x 10,000,000 = 100,000,000. Net income 10.4 crore = 104,000,000: gap 4.0m is below
    # 5% of 104m (5.2m) + 50,000 (EPS rounding) + 500,000 (net income typed to 0.1 crore)
    assert cc.eps_check("EPS", D("10.00"), D(10000000), D("10.4"), "net income", "crores", "absolute", T) == []
    # 10.6 crore: gap 6.0m exceeds 5.3m + 50,000 + 500,000 = 5.85m
    assert cc.eps_check("EPS", D("10.00"), D(10000000), D("10.6"), "net income", "crores", "absolute", T)


# ---------------------------------------------------------------- market cap = price x shares, every unit
def mk(price, cap, cap_unit, shares, share_unit, currency="INR", mcur="INR"):
    ds = alpha({2024: {"shares_outstanding": shares}})
    ds.periods[2024].share_unit = share_unit
    m = market(share_price=D(price), market_cap=D(cap), market_cap_unit=cap_unit, currency=mcur)
    return cc.market_checks(m, ds.periods[2024], T)


@pytest.mark.parametrize("price,cap,cap_unit,shares,share_unit", [
    (100, 1000000, "absolute", 10000, "absolute"),    # 100 x 10,000 = 1,000,000
    (100, 10, "lakhs", 10000, "absolute"),            # 10 lakh = 1,000,000
    (100, 1, "crores", 100000, "absolute"),           # 1 crore = 10,000,000 = 100 x 100,000
    (100, 1, "millions", 10000, "absolute"),          # 1 million = 1,000,000
    (100, 1, "billions", 10, "millions"),             # 1 billion = 100 x 10 million
    (100, 10, "lakhs", 1, "lakhs"),                   # 100 x 1 lakh = 10,000,000 ... see below
])
def test_market_cap_agrees_across_units(price, cap, cap_unit, shares, share_unit):
    # the last case is 100 x 100,000 = 10,000,000 versus 10 lakh = 1,000,000: a true mismatch
    out = mk(price, cap, cap_unit, shares, share_unit)
    if (price, cap, cap_unit, shares, share_unit) == (100, 10, "lakhs", 1, "lakhs"):
        assert [o["code"] for o in out] == ["MARKET_CAP_MISMATCH"]
    else:
        assert out == []


def test_market_cap_unit_mistake_gets_factor_hint():
    out = mk(100, 10, "crores", 100000, "absolute")        # 10 crore = 100,000,000 vs 10,000,000: factor 10
    assert out[0]["code"] == "MARKET_CAP_MISMATCH" and out[0]["level"] == "warning"
    assert "factor of 10" in out[0]["message"] and "not changed" in out[0]["message"]


def test_market_cap_ten_percent_boundary():
    assert mk(100, 1090000, "absolute", 10000, "absolute") == []             # 9% of the larger figure
    assert mk(100, 1200000, "absolute", 10000, "absolute")[0]["code"] == "MARKET_CAP_MISMATCH"


def test_market_cap_missing_inputs_and_currency_mismatch_are_info_not_warnings():
    m = market(share_price=None)
    out = cc.market_checks(m, alpha({2024: {"shares_outstanding": 10}}).periods[2024], T)
    assert [o["level"] for o in out] == ["info"]
    out = cc.market_checks(market(), alpha().periods[2024], T)               # no share count recorded
    assert [o["level"] for o in out] == ["info"]
    out = mk(100, 1, "crores", 100000, "absolute", mcur="USD")
    assert out[0]["code"] == "MARKET_CURRENCY" and out[0]["level"] == "info"


def test_checks_never_change_entered_figures():
    ds = alpha({2024: {"shares_outstanding": 10}})
    before = {k: v.amount for k, v in ds.periods[2024].values.items()}
    analyse(ds, market=market(market_cap=D(5)))
    assert {k: v.amount for k, v in ds.periods[2024].values.items()} == before


def test_custom_tolerance_changes_outcome():
    loose = cc.Tolerances(market_cap_rel=D("0.5"))
    ds = alpha({2024: {"shares_outstanding": 10000}})
    m = market(share_price=D(100), market_cap=D(1200000), market_cap_unit="absolute")
    assert cc.market_checks(m, ds.periods[2024], loose) == []
    assert cc.market_checks(m, ds.periods[2024], T)


# ---------------------------------------------------------------- P4: formatting and parsing
@pytest.mark.parametrize("value,places,expected", [
    (D("2.665"), 2, "2.67"), (D("-2.665"), 2, "-2.67"), (D("-0.004"), 2, "0.00"), (D("0"), 2, "0.00"),
    (D("1234567.891"), 1, "1,234,567.9"), (D("0.5"), 0, "1"), (D("-0.5"), 0, "-1"), (D("-0.4"), 0, "0"),
])
def test_fixed_rounds_half_up_without_negative_zero(value, places, expected):
    assert fixed(value, places) == expected


def test_rounded_is_never_negative_zero():
    assert str(rounded(D("-0.0001"), 2)) == "0.00"


@pytest.mark.parametrize("text", ["١٢٣", "１２３", "12３", "१२३"])
def test_non_ascii_digits_rejected_in_amounts(text):
    with pytest.raises(Exception):
        parse_amount(text)


def test_non_ascii_digits_rejected_in_dates():
    _, _, errors, _ = validate_dataset({**META, "period_end": "２０２４-03-31"}, {"revenue": {"amount": "5"}})
    assert any(e["field"] == "period_end" for e in errors)


def test_risk_skip_message_names_the_actual_cause():
    # a missing FIELD is reported as a missing input, not as a missing year
    out = analyse(alpha({2025: {"ocf": None}}))["risks_not_evaluated"]
    r01 = next(s for s in out if s["rule_id"] == "R01")
    assert r01["reason"] == "Missing input: Cash Flow from Operating Activities (FY2025)"
    # a missing YEAR is reported as a missing year, not as a missing field
    out = analyse(alpha(years=(2023, 2025)))["risks_not_evaluated"]
    assert out == [{"rule_id": "R04-R11", "years": [2025],
                    "reason": "No FY2024 data is recorded for a year-on-year comparison"}]
