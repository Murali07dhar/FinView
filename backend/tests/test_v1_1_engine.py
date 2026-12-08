"""V1.1 engine tests. Expected values are literal arithmetic worked out from the fixtures in helpers.py
(Alpha, fictional), never produced by calling the engine."""
from decimal import Decimal

import pytest

from finlens_engine import ENGINE_VERSION
from finlens_engine.classification import SUB_INDUSTRIES, check_segment_mix
from finlens_engine.context import Context
from finlens_engine.disclosures import reconcile_current_liabilities
from finlens_engine.formulas import REGISTRY, evaluate
from finlens_engine.history import analyse
from finlens_engine.model import CompanySettings
from helpers import ALPHA, alpha, market

D = Decimal


def warn_ids(out):
    return [w["rule_id"] for w in out["risks"]]


def warning(out, rule, years=(2024, 2025)):
    return next(w for w in out["risks"] if w["rule_id"] == rule and tuple(w["years"]) == tuple(years))


# Gross margin falls (40.00% -> 37.50%) while every other profitability measure rises.
#   FY2024: EBIT 180/1200 = 15.00%; EBITDA (180+60)/1200 = 20.00%; net 120/1200 = 10.00%
#   FY2025: EBIT 260/1440 = 18.06%; EBITDA (260+72)/1440 = 23.06%; net 160/1440 = 11.11%
#   ROA FY2024 120/1100 = 10.91%, FY2025 160/1300 = 12.31%; ROE FY2024 110/400 = 27.50%, FY2025 150/485 = 30.93%
GM_DOWN_REST_UP = {2025: dict(revenue=1440, cogs=900, ebit=260, da=72, net_income=160, net_income_parent=150)}


# ------------------------------------------------------------------ 1.1.1 R07 split
def test_titan_pattern_gross_margin_decline_with_other_measures_improving():
    out = analyse(alpha(GM_DOWN_REST_UP))
    r07 = [w for w in out["risks"] if w["rule_id"].startswith("R07")]
    assert [w["rule_id"] for w in r07] == ["R07.GM"]                      # only gross margin is reported as a decline
    assert not any(w["title"] == "Profitability declined" for w in out["risks"])   # no combined line
    by = {m["formula_id"]: m["direction"] for m in r07[0]["movements"]}
    assert by == {"F11": "declined", "F12": "improved", "F13": "improved", "F14": "improved",
                  "F15": "improved", "F16": "improved"}
    text = r07[0]["detected"]
    assert "Gross margin fell from 40.00% in FY2024 to 37.50% in FY2025" in text
    for improved in ("Operating margin improved (from 15.00% to 18.06%)", "EBITDA margin improved (from 20.00% to 23.06%)",
                     "Net margin improved (from 10.00% to 11.11%)", "ROA improved (from 10.91% to 12.31%)",
                     "ROE improved (from 27.50% to 30.93%)"):
        assert improved in text
    # the figures table carries the improved measures as well as the declined one
    assert {f["formula_id"] for f in r07[0]["figures"]} == {"F11", "F12", "F13", "F14", "F15", "F16"}


def test_every_declining_measure_gets_its_own_indicator():
    # revenue up, everything else flat in absolute terms: all margins and returns fall
    out = analyse(alpha({2025: dict(revenue=2400, cogs=1700, ebit=150, da=50, net_income=100, net_income_parent=90)}))
    got = {w["rule_id"] for w in out["risks"] if w["rule_id"].startswith("R07")}
    assert got == {"R07.GM", "R07.EBITDA", "R07.NM", "R07.ROA", "R07.ROE"}
    assert "R11" in warn_ids(out)                       # operating margin is reported by R11, not twice
    assert "R07.OPM" not in warn_ids(out)
    gm = warning(out, "R07.GM")
    assert {m["formula_id"]: m["direction"] for m in gm["movements"]}["F12"] == "declined"


def test_no_decline_means_no_r07_indicator():
    out = analyse(alpha({2025: dict(revenue=1440, cogs=800, ebit=300, da=72, net_income=200, net_income_parent=190)}))
    assert not [w for w in out["risks"] if w["rule_id"].startswith("R07")]


def test_unchanged_measure_is_reported_as_unchanged():
    # make FY2025 gross margin identical to FY2024 (40%) and net margin lower
    out = analyse(alpha({2025: dict(revenue=1200, cogs=720, net_income=100, net_income_parent=90)}))
    nm = warning(out, "R07.NM")
    assert {m["formula_id"]: m["direction"] for m in nm["movements"]}["F11"] == "unchanged"
    assert "Gross margin was unchanged at 40.00%" in nm["detected"]


def test_measures_that_cannot_be_evaluated_are_named_not_scored_as_declines():
    # FY2023 has no earlier year, so ROA and ROE cannot be compared for FY2023 -> FY2024
    out = analyse(alpha({2024: dict(cogs=800)}, years=(2023, 2024)))
    gm = warning(out, "R07.GM", (2023, 2024))
    directions = {m["formula_id"]: m["direction"] for m in gm["movements"]}
    assert directions["F15"] == directions["F16"] == "not_evaluated"
    assert "ROA could not be evaluated" in gm["detected"] and "ROE could not be evaluated" in gm["detected"]
    skipped = {(s["rule_id"], tuple(s["years"])) for s in out["risks_not_evaluated"]}
    assert ("R07.ROA", (2023, 2024)) in skipped and ("R07.ROE", (2023, 2024)) in skipped
    assert not any(w["rule_id"] in ("R07.ROA", "R07.ROE") for w in out["risks"])


def test_one_missing_input_does_not_block_the_other_measures():
    # EBITDA needs D&A; remove it in FY2025 only. Gross margin and net margin are still evaluated.
    out = analyse(alpha({2025: dict(cogs=1000, net_income=60, da=None)}))
    ids = set(warn_ids(out))
    assert {"R07.GM", "R07.NM"} <= ids and "R07.EBITDA" not in ids
    assert any(s["rule_id"] == "R07.EBITDA" for s in out["risks_not_evaluated"])


# ------------------------------------------------------------------ 1.1.2 de-duplication
def test_each_rule_and_reason_is_listed_once_with_years_merged():
    out = analyse(alpha({2024: {"ocf": None}, 2025: {"ocf": None}}))
    rows = out["risks_not_evaluated"]
    keys = [(s["rule_id"], s["reason"]) for s in rows]
    assert len(keys) == len(set(keys))
    r01 = [s for s in rows if s["rule_id"] == "R01"]
    assert r01 == [{"rule_id": "R01", "years": [2024, 2025],
                    "reason": "Missing input: Cash Flow from Operating Activities (that year)"}]


def test_single_year_reason_keeps_its_own_year_when_not_merged():
    out = analyse(alpha({2025: {"ocf": None}}))
    r01 = [s for s in out["risks_not_evaluated"] if s["rule_id"] == "R01"]
    assert r01 == [{"rule_id": "R01", "years": [2025],
                    "reason": "Missing input: Cash Flow from Operating Activities (FY2025)"}]


@pytest.mark.parametrize("over", [{}, {2025: {"ocf": None}}, {2024: {"current_assets": None}},
                                  {2023: {"revenue": None}, 2025: {"revenue": None}}])
def test_not_evaluated_table_never_repeats_a_row(over):
    rows = analyse(alpha(over))["risks_not_evaluated"]
    keys = [(s["rule_id"], s["reason"]) for s in rows]
    assert len(keys) == len(set(keys))
    assert all(s["years"] == sorted(set(s["years"])) for s in rows)


# ------------------------------------------------------------------ 1.1.4 F67 / F68
def test_f67_f68_use_average_balances_and_say_so():
    f67, f68 = evaluate("F67", alpha(), 2024), evaluate("F68", alpha(), 2024)
    assert abs(D(f67["value"]) - D("150") / D("275")) < D("1e-9")      # OCF 150 / ((250 + 300) / 2)
    assert abs(D(f68["value"]) - D("150") / D("1100")) < D("1e-9")     # OCF 150 / ((1000 + 1200) / 2)
    assert f67["formula_version"] == f68["formula_version"] == "1.1"
    assert "Average Current Liabilities" in f67["expression"] and "Average Total Assets" in f68["expression"]
    assert any("Average of opening and closing Current Liabilities" in a for a in f67["assumptions"])
    assert not any("Closing" in a for a in f67["assumptions"] + f68["assumptions"])
    assert any(s["label"] == "Average Current Liabilities" and D(s["value"]) == 275 for s in f67["steps"])


def test_f67_f68_are_na_without_an_opening_balance_never_closing_substituted():
    for fid in ("F67", "F68"):
        r = evaluate(fid, alpha(years=(2024,)), 2024)
        assert r["status"] == "na" and r["value"] is None and r["reason_code"] == "NO_OPENING_BALANCE"
    # first year of a multi-year set
    assert evaluate("F67", alpha(), 2023)["status"] == "na"


def test_f67_f68_use_an_explicit_opening_balance():
    ds = alpha({2024: {"opening_current_liabilities": 200, "opening_total_assets": 800}}, years=(2024,))
    assert D(evaluate("F67", ds, 2024)["value"]) == D("0.6")                 # 150 / ((200 + 300) / 2)
    assert D(evaluate("F68", ds, 2024)["value"]) == D("0.15")                # 150 / ((800 + 1200) / 2)


# ------------------------------------------------------------------ invariants
@pytest.mark.parametrize("year", [2024, 2025])
def test_f69_equals_one_hundred_over_f66(year):
    ds = alpha()
    f66, f69 = D(evaluate("F66", ds, year)["value"]), D(evaluate("F69", ds, year)["value"])
    assert abs(f69 - 100 / f66) < D("1e-9")


MONEY_FIELDS = [k for k in ALPHA[2025] if not k.startswith("eps") and k != "preference_capital"]


def test_scaling_all_money_by_one_thousand_changes_no_ratio():
    scaled = {y: {k: D(str(ALPHA[y][k])) * 1000 for k in MONEY_FIELDS if not isinstance(ALPHA[y][k], tuple)}
              for y in ALPHA}
    base, big = alpha(), alpha(scaled)
    checked = 0
    for fid, f in REGISTRY.items():
        if f.scope != "annual" or f.unit == "currency":
            continue
        for y in (2024, 2025):
            a, b = evaluate(fid, base, y), evaluate(fid, big, y)
            assert (a["status"], a["value"]) == (b["status"], b["value"]), (fid, y)
            checked += 1
    assert checked > 60


def test_display_unit_change_changes_no_ratio():
    units = {y: ("crores", 10**7) for y in (2023, 2024, 2025)}
    base, crores = alpha(), alpha(units=units)
    for fid, f in REGISTRY.items():
        if f.scope == "annual":
            a, b = evaluate(fid, base, 2025), evaluate(fid, crores, 2025)
            assert (a["status"], a["value"]) == (b["status"], b["value"]), fid


def test_engine_version_is_bumped_for_the_new_formula_basis():
    assert ENGINE_VERSION == "1.1.0"


# ------------------------------------------------------------------ 1.1.5 disclosures and reconciliation
FY2025_LINES = dict(current_liabilities=330, trade_payables=120, st_borrowings=70, current_lt_debt=30,
                    current_lease_liabilities=20, customer_advances=25, deposit_schemes_current=30, gold_on_lease=15,
                    other_financial_liabilities_current=10, current_provisions=5, other_current_liabilities_other=5)


def period_2025(over=None, **decl):
    ds = alpha({2025: {**FY2025_LINES, **(over or {})}}, years=(2025,), **decl)
    return ds.periods[2025], ds


def test_current_liabilities_reconcile_exactly_when_every_line_is_captured():
    # 120 + 70 + 30 + 20 + 25 + 30 + 15 + 10 + 5 + 5 = 330
    p, _ = period_2025()
    r = reconcile_current_liabilities(p)
    assert r["state"] == "reconciled" and D(r["captured"]) == 330 and D(r["remainder"]) == 0
    assert r["not_recorded"] == []


def test_unclassified_remainder_is_shown_never_absorbed():
    # provisions 5 and the other line 5 are not captured: 320 captured, 10 remains
    p, _ = period_2025({"current_provisions": None, "other_current_liabilities_other": None})
    r = reconcile_current_liabilities(p)
    assert r["state"] == "unclassified_remainder"
    assert D(r["captured"]) == 320 and D(r["remainder"]) == 10
    assert r["not_recorded"] == ["Current Provisions", "Other Current Liabilities (not captured above)"]
    assert any("may explain part of the remainder" in n for n in r["notes"])


def test_a_missing_line_is_not_counted_as_zero_but_not_applicable_is():
    p, _ = period_2025({"gold_on_lease": ("not_applicable",)})
    r = reconcile_current_liabilities(p)
    line = next(x for x in r["lines"] if x["key"] == "gold_on_lease")
    assert line["counted"] and line["value"] == "0" and "nil" in line["note"]
    assert D(r["remainder"]) == 15          # the 15 that was gold on lease is now unexplained
    p2, _ = period_2025({"gold_on_lease": None})
    line2 = next(x for x in reconcile_current_liabilities(p2)["lines"] if x["key"] == "gold_on_lease")
    assert not line2["counted"] and line2["value"] is None and line2["status"] == "missing"


def test_captured_lines_exceeding_the_total_is_called_out():
    p, _ = period_2025({"customer_advances": 60})
    r = reconcile_current_liabilities(p)
    assert r["state"] == "lines_exceed_total" and D(r["remainder"]) == -35


def test_current_portion_already_in_borrowings_is_not_counted_twice():
    p, _ = period_2025(debt_presentation="current_in_short_term")
    r = reconcile_current_liabilities(p)
    line = next(x for x in r["lines"] if x["key"] == "current_lt_debt")
    assert line["status"] == "included_elsewhere" and not line["counted"]
    assert D(r["captured"]) == 300 and D(r["remainder"]) == 30      # 330 - (330 - 30)


def test_current_portion_inside_long_term_borrowings_cannot_be_separated():
    p, _ = period_2025(debt_presentation="current_in_long_term")
    r = reconcile_current_liabilities(p)
    assert r["state"] == "unclassified_remainder"
    assert any("cannot be separated" in n for n in r["notes"])


def test_missing_current_liabilities_cannot_be_assessed():
    p, _ = period_2025({"current_liabilities": None})
    r = reconcile_current_liabilities(p)
    assert r["state"] == "not_assessable" and r["remainder"] is None


def test_small_rounding_difference_is_tolerated_like_the_other_identity_checks():
    # absolute tolerance: smaller of 1 reporting unit and 0.5% of 330 = 1 unit (absolute units here)
    p, _ = period_2025({"other_current_liabilities_other": D("4.5")})
    assert reconcile_current_liabilities(p)["state"] == "reconciled"
    p2, _ = period_2025({"other_current_liabilities_other": 3})
    assert reconcile_current_liabilities(p2)["state"] == "unclassified_remainder"


def test_debt_like_items_never_enter_total_debt_or_any_ratio():
    base = alpha({2025: {"current_liabilities": 330}}, years=(2024, 2025))
    heavy = alpha({2025: FY2025_LINES}, years=(2024, 2025))
    for fid in ("D07", "F22", "F23", "F29", "F18", "F3", "F67"):
        a, b = evaluate(fid, base, 2025), evaluate(fid, heavy, 2025)
        assert (a["status"], a["value"]) == (b["status"], b["value"]), fid
    assert D(evaluate("D07", heavy, 2025)["value"]) == 350            # 70 + 250 + 30, nothing else
    assert any("debt-like items" in a for a in evaluate("D07", heavy, 2025)["assumptions"])


def test_disclosure_lines_are_listed_separately_with_no_total_and_not_as_missing_data():
    out = analyse(alpha({2025: FY2025_LINES}, years=(2024, 2025)))
    lines = {r["key"]: r["values"] for r in out["disclosures"]["debt_like"]}
    assert set(lines) == {"customer_advances", "deposit_schemes_current", "deposit_schemes_noncurrent", "gold_on_lease",
                          "other_financial_liabilities_current", "other_financial_liabilities_noncurrent"}
    assert lines["customer_advances"]["2025"] == {"status": "value", "value": "25"}
    assert lines["customer_advances"]["2024"] == {"status": "missing", "value": None}
    assert "total" not in " ".join(out["disclosures"]).lower() or "no total" in out["disclosures"]["debt_scope_note"]
    missing = {f["key"] for m in out["missing_data"] for f in m["fields"]}
    assert not missing & {"customer_advances", "gold_on_lease", "current_provisions", "deposit_schemes_current"}
    assert [r["fiscal_year"] for r in out["disclosures"]["current_liabilities"]] == [2024, 2025]


def test_disclosure_lines_are_unit_normalised():
    ds = alpha({2025: FY2025_LINES}, years=(2025,), units={2025: ("crores", 10**7)})
    out = analyse(ds)
    adv = next(r for r in out["disclosures"]["debt_like"] if r["key"] == "customer_advances")
    assert D(adv["values"]["2025"]["value"]) == 25          # entered as 25 / 1e7 crores -> 25 absolute
    assert out["disclosures"]["current_liabilities"][0]["state"] == "reconciled"


# ------------------------------------------------------------------ 1.1.3 confirmation in the trace
def test_pref_capital_missing_keeps_ev_na_until_a_confirmed_zero_exists():
    base = alpha({2025: {"preference_capital": None}}, years=(2025,))
    mk = market()
    ev = evaluate("F50", base, 2025, market=mk)
    assert ev["status"] == "na" and "Preference Share Capital" in ev["reason"]
    assert evaluate("F51", base, 2025, market=mk)["status"] == "na"
    # a reported zero with a recorded confirmation computes: 2200 + 350 + 0 + 70 - 160 = 2460
    confirmed = alpha({2025: {"preference_capital": 0}}, years=(2025,))
    confirmed.periods[2025].confirmations = {"preference_capital": {
        "kind": "none_issued", "confirmed_by": "analyst@test.local", "confirmed_at": "2026-12-05T10:00:00Z"}}
    ev = evaluate("F50", confirmed, 2025, market=mk)
    assert ev["status"] == "ok" and D(ev["value"]) == 2460
    pref = next(i for i in ev["inputs"] if i["key"] == "preference_capital")
    assert pref["confirmation"] == {"kind": "none_issued", "confirmed_by": "analyst@test.local",
                                    "confirmed_at": "2026-12-05T10:00:00Z"}
    assert any("confirmed by analyst@test.local on 2026-12-05" in a for a in ev["assumptions"])


def test_an_unconfirmed_zero_has_no_confirmation_in_the_trace():
    ds = alpha({2025: {"preference_capital": 0}}, years=(2025,))
    ev = evaluate("F50", ds, 2025, market=market())
    assert D(ev["value"]) == 2460
    assert "confirmation" not in next(i for i in ev["inputs"] if i["key"] == "preference_capital")


# ------------------------------------------------------------------ 1.1.6 classification
def test_sub_industry_list_is_controlled_and_has_no_duplicates():
    assert len(SUB_INDUSTRIES) == len(set(SUB_INDUSTRIES)) > 40
    assert "Jewellery and watches retail" in SUB_INDUSTRIES


@pytest.mark.parametrize("raw,expected", [
    (None, ([], [])), ("", ([], [])), ([], ([], [])),
    ([{"name": " Jewellery ", "share_percent": "92.5"}, {"name": "Watches", "share_percent": 5}],
     ([{"name": "Jewellery", "share_percent": "92.5"}, {"name": "Watches", "share_percent": "5"}], [])),
    ([{"name": "A", "share_percent": "100"}], ([{"name": "A", "share_percent": "100"}], [])),
    ([{"name": "A", "share_percent": "0"}], ([{"name": "A", "share_percent": "0"}], [])),
])
def test_segment_mix_accepts_valid_input(raw, expected):
    assert check_segment_mix(raw) == expected


@pytest.mark.parametrize("raw,fragment", [
    ("text", "must be a list"),
    ([{"name": "", "share_percent": "10"}], "name is required"),
    ([{"name": "A", "share_percent": "abc"}], "must be a number"),
    ([{"name": "A", "share_percent": ""}], "must be a number"),
    ([{"name": "A", "share_percent": "NaN"}], "must be a number"),
    ([{"name": "A", "share_percent": "-1"}], "between 0 and 100"),
    ([{"name": "A", "share_percent": "100.1"}], "between 0 and 100"),
    ([{"name": "A", "share_percent": "60"}, {"name": "B", "share_percent": "40.5"}], "more than 100%"),
    ([{"name": "A", "share_percent": "10"}, {"name": "a", "share_percent": "10"}], "listed twice"),
    ([{"name": "S%d" % i, "share_percent": "1"} for i in range(21)], "At most 20"),
    ([{"name": "A" * 121, "share_percent": "1"}], "longer than 120"),
    (["x"], "invalid entry"),
])
def test_segment_mix_rejects_invalid_input(raw, fragment):
    clean, errors = check_segment_mix(raw)
    assert errors and fragment in " ".join(errors)


def test_segments_may_total_less_than_one_hundred_and_are_never_padded():
    clean, errors = check_segment_mix([{"name": "Core", "share_percent": "70"}])
    assert errors == [] and sum(D(s["share_percent"]) for s in clean) == 70


def test_company_settings_default_unchanged():
    s = CompanySettings()
    assert s.industry_class == "non_financial" and Context is not None
