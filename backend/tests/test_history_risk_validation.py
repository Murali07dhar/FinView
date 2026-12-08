from decimal import Decimal

import pytest

from finlens_engine.history import analyse, compare
from finlens_engine.model import CompanySettings
from finlens_engine.validation import parse_amount, parse_cell, validate_dataset
from helpers import alpha

META = dict(fiscal_year=2024, basis="consolidated", currency="INR", unit="crores", share_unit="absolute",
            data_nature="reported", source_ref="Fictional AR")


def risks(over=None, **kw):
    return {(w["rule_id"], tuple(w["years"])) for w in analyse(alpha(over, **kw))["risks"]}


def test_baseline_risks_only_reflect_actual_movements():
    found = risks()
    assert ("R02", (2025,)) in found                      # 120 - 150
    assert ("R06", (2024, 2025)) in found                 # coverage 6 -> 5
    assert ("R11", (2024, 2025)) in found                 # 15% -> 13.37%
    assert ("R10", (2024, 2025)) in found                 # debt 300->350, OCF 150->120
    assert ("R01", (2025,)) not in found and ("R03", (2025,)) not in found
    assert not any(r == "R08" for r, _ in found)          # revenue and NI both rose


@pytest.mark.parametrize("rule,over,years", [
    ("R01", {2025: {"ocf": -1}}, (2025,)),
    ("R03", {2025: {"parent_equity": -1}}, (2025,)),
    ("R04", {2025: {"current_assets": 400}}, (2024, 2025)),
    ("R05", {2025: {"lt_borrowings": 600}}, (2024, 2025)),
    ("R07.NM", {2025: {"net_income": 60}}, (2024, 2025)),
    ("R08", {2025: {"net_income": 60}}, (2024, 2025)),
])
def test_each_rule(rule, over, years):
    assert (rule, years) in risks(over)


def test_ni_exceeds_ocf_needs_consecutive_years():
    one = {2025: {"net_income": 500}}
    two = {2024: {"net_income": 500}, 2025: {"net_income": 500}}
    assert not any(r == "R09" for r, _ in risks(one))
    assert ("R09", (2024, 2025)) in risks(two)
    assert ("R09", (2025,)) in risks(one, settings=CompanySettings(ni_ocf_years=1))


def test_threshold_is_only_mentioned_when_configured():
    text = lambda a: next(w for w in a["risks"] if w["rule_id"] == "R11")["detected"]
    assert "threshold" not in text(analyse(alpha()))
    assert "meets the company-configured" in text(analyse(alpha(settings=CompanySettings(
        operating_margin_threshold_pp=Decimal(1)))))


def test_warning_carries_required_content():
    w = analyse(alpha())["risks"][0]
    for key in ("detected", "figures", "years", "why", "limitations", "sources"):
        assert w[key]


def test_unevaluable_rules_are_reported():
    out = analyse(alpha({2025: {"current_assets": None}}))
    assert any(s["rule_id"] == "R04" for s in out["risks_not_evaluated"])


def test_compare_directions_and_percent():
    rows = {r["formula_id"]: r for r in compare(alpha(), 2024, 2025)}
    assert Decimal(rows["D01"]["percent_change"]) == 20 and rows["D01"]["reading"] == "context-dependent"
    assert rows["F25"]["reading"] == "deteriorating" and rows["F34"]["reading"] == "context-dependent"
    neg = {r["formula_id"]: r for r in compare(alpha({2024: {"ocf": -10}}), 2024, 2025)}
    assert neg["D09"]["percent_change_status"] == "nm"


def test_analyse_range_and_empty():
    out = analyse(alpha(), 2024, 2025)
    assert out["years"] == [2024, 2025] and out["growth"][0]["status"] == "na"
    assert analyse(alpha(years=()))["years"] == []


@pytest.mark.parametrize("text,expected", [("1234.5", "1234.5"), ("1,234,567", "1234567"),
                                           ("12,34,567.89", "1234567.89"), ("(45)", "-45"), ("-3", "-3")])
def test_parse_amount(text, expected):
    assert parse_amount(text) == Decimal(expected)


@pytest.mark.parametrize("text", ["abc", "1,2,3", "NaN", "inf", "1e9", "12,34", "$5", "5%", "1.2.3", "1e999"])
def test_parse_amount_rejects(text):
    with pytest.raises(ValueError):
        parse_amount(text)


def test_cell_syntax_distinguishes_statuses():
    assert parse_cell("")["status"] == "missing" and parse_cell("0") == {"status": "value", "amount": "0"}
    assert parse_cell("NA")["status"] == "not_applicable" and parse_cell("N/A")["status"] == "not_applicable"
    assert parse_cell("nm")["status"] == "not_meaningful" and parse_cell("E:5")["status"] == "estimated"


def check(values, **meta):
    return validate_dataset({**META, **meta}, {k: {"amount": str(v)} for k, v in values.items()})


@pytest.mark.parametrize("key", ["fiscal_year", "basis", "currency", "unit", "share_unit", "data_nature", "source_ref"])
def test_required_metadata(key):
    errors = check({"revenue": 1}, **{key: ""})[2]
    assert any(e["field"] == key for e in errors)


@pytest.mark.parametrize("key", ["cogs", "sga", "interest_expense", "da", "capex", "revenue"])
def test_negative_expenses_rejected(key):
    assert check({key: -1})[2]


@pytest.mark.parametrize("key", ["net_income", "ebit", "ocf", "parent_equity", "tax_expense"])
def test_legitimately_negative_allowed(key):
    assert not check({key: -1})[2]


def test_blank_is_not_zero_and_unknown_rejected():
    _, clean, errors, _ = validate_dataset(META, {"revenue": {"amount": "5"}, "cogs": {"amount": ""}})
    assert "cogs" not in clean and not errors
    assert validate_dataset(META, {"bogus": {"amount": "1"}})[2]
    assert validate_dataset(META, {})[2]


def test_cross_checks():
    assert check({"current_assets": 10, "total_assets": 5})[2]
    assert check({"minority_interest": 5}, basis="standalone")[2]
    warnings = check({"total_assets": 100, "total_liabilities": 50, "parent_equity": 20}, basis="standalone")[3]
    assert any("does not balance" in w["message"] for w in warnings)


def test_risk_text_uses_reporting_unit():
    ds = alpha({2025: {"ocf": -20000000}}, units={2025: ("crores", 1)})
    ds.periods[2025].values["ocf"] = type(ds.periods[2025].values["ocf"])(Decimal(-2), "value")
    w = next(w for w in analyse(ds)["risks"] if w["rule_id"] == "R01")
    assert w["detected"].startswith("Operating cash flow was INR -2.00 crores")


def test_amounts_are_not_compared_across_currencies():
    ds = alpha()
    ds.periods[2025].currency = "USD"
    out = analyse(ds)
    assert not any(w["rule_id"] in ("R08", "R10") and 2025 in w["years"] for w in out["risks"])
    assert any(s["rule_id"] == "R08, R10" for s in out["risks_not_evaluated"])


def test_total_equity_not_applicable_falls_back_to_components():
    from finlens_engine.formulas import evaluate
    r = evaluate("F18", alpha({2024: {"total_equity": ("not_applicable",)}}), 2024)
    assert r["status"] == "ok"


def test_threshold_uses_unrounded_drop():
    over = {2024: {"ebit": 288, "revenue": 1440}, 2025: {"ebit": "216.072", "revenue": 1440}}    # 20% -> 15.005%
    w = next(w for w in analyse(alpha(over, settings=CompanySettings(operating_margin_threshold_pp=Decimal(5))))["risks"]
             if w["rule_id"] == "R11" and 2025 in w["years"])
    assert "is below" in w["detected"]


def test_generic_cagr_rejects_one_year():
    from finlens_engine.formulas import Unavailable, cagr
    for span in (0, 1):
        with pytest.raises(Unavailable) as e:
            cagr(Decimal(100), Decimal(120), span)
        assert e.value.code == "INSUFFICIENT_SPAN"
