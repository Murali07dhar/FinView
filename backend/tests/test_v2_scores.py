"""V2.0 scores: Altman Z'' and Z, Piotroski, Beneish, DuPont. Expected values are literal arithmetic on Zeta."""
import math
from decimal import Decimal
from fractions import Fraction

import pytest

from finlens_engine.formulas import evaluate
from finlens_engine.scores import SCORES, evaluate_score, evaluate_scores, stored_average, _zone
from helpers_v2 import ZETA, zeta, zeta_in_thousands, zmarket, zsettings


def close(actual, expected, tol=1e-9):
    return actual is not None and math.isclose(float(actual), float(expected), rel_tol=tol, abs_tol=tol)


def score(sid, ds=None, year=2025, market=None, vy=2025):
    return evaluate_score(sid, ds or zeta(settings=zsettings()), year, market, vy)


# ======================================================================== Altman
X1, X2, X3, X4 = 250 / 1500, 480 / 1500, 196 / 1500, 680 / 820
Z2 = 6.56 * X1 + 3.26 * X2 + 6.72 * X3 + 1.05 * X4


def test_altman_z2_value_components_and_zone(record):
    r = score("ALTMAN_Z2")
    record("ALTMAN_Z2", "01 normal values", "Zeta FY2025, non-manufacturer", f"{Z2:.8g}", r["value"], r["status"] == "ok" and close(r["value"], Z2))
    comps = {c["id"]: c for c in r["components"]}
    for cid, x, w in (("X1", X1, 6.56), ("X2", X2, 3.26), ("X3", X3, 6.72), ("X4", X4, 1.05)):
        assert close(comps[cid]["value"], x) and close(comps[cid]["weight"], w) and close(comps[cid]["contribution"], x * w)
    assert r["zone"]["name"] == "Safe zone" and r["zone"]["lower"] == "1.10" and r["zone"]["upper"] == "2.60"
    assert "Z''" in r["variant"] and r["formula_version"] == "1.0"


@pytest.mark.parametrize("value,lo,hi,expected", [
    ("2.6000000001", "1.10", "2.60", "Safe zone"), ("2.60", "1.10", "2.60", "Grey zone"), ("1.10", "1.10", "2.60", "Grey zone"),
    ("1.0999999999", "1.10", "2.60", "Distress zone"), ("2.99", "1.81", "2.99", "Grey zone"), ("2.9900000001", "1.81", "2.99", "Safe zone"),
    ("1.81", "1.81", "2.99", "Grey zone"), ("1.80", "1.81", "2.99", "Distress zone"), ("-3", "1.81", "2.99", "Distress zone"),
])
def test_zone_boundaries_follow_the_published_inequalities(value, lo, hi, expected):
    assert _zone(Decimal(value), lo, hi, "x")["name"] == expected


def test_altman_distress_zone_from_a_weak_balance_sheet():
    ds = zeta({2025: {"current_assets": 200, "retained_earnings": -100, "ebit": -50, "parent_equity": 100, "total_liabilities": 1400}},
              settings=zsettings())
    r = score("ALTMAN_Z2", ds)
    z = 6.56 * ((200 - 330) / 1500) + 3.26 * (-100 / 1500) + 6.72 * (-50 / 1500) + 1.05 * (100 / 1400)
    assert close(r["value"], z) and r["zone"]["name"] == "Distress zone"


def test_altman_z2_missing_input_is_na_and_names_it(record):
    r = score("ALTMAN_Z2", zeta({2025: {"retained_earnings": None}}, settings=zsettings()))
    record("ALTMAN_Z2", "03 missing input", "retained earnings missing", "N/A", r["display"],
           r["status"] == "na" and "Retained Earnings" in r["reason"] and r["value"] is None and r["zone"] is None)


def test_altman_zero_denominators_are_na(record):
    for override, label in (({"total_assets": 0}, "total assets"), ({"total_liabilities": 0}, "total liabilities")):
        r = score("ALTMAN_Z2", zeta({2025: override}, settings=zsettings()))
        record("ALTMAN_Z2", "02 zero denominator", label + " = 0", "N/A ZERO_DENOMINATOR", f"{r['status']} {r['reason_code']}",
               r["status"] == "na" and r["reason_code"] == "ZERO_DENOMINATOR")


def test_altman_z_original_needs_a_listed_manufacturer_and_market_cap(record):
    ds = zeta(settings=zsettings(manufacturer_flag="manufacturer", listing_status="listed"))
    r = score("ALTMAN_Z", ds, market=zmarket())
    expected = 1.2 * X1 + 1.4 * X2 + 3.3 * X3 + 0.6 * (1800 / 820) + 1.0 * (1400 / 1500)
    record("ALTMAN_Z", "01 normal values", "Zeta FY2025, listed manufacturer, market cap 1,800", f"{expected:.8g}", r["value"],
           r["status"] == "ok" and close(r["value"], expected))
    assert r["zone"]["name"] == "Safe zone" and r["zone"]["upper"] == "2.99"
    assert any(i["role"] == "market" for i in r["inputs"])
    assert evaluate_score("ALTMAN_Z2", ds, 2025)["gated"]      # Z'' does not apply to a listed manufacturer


def test_altman_z_without_market_cap_or_outside_the_valuation_year_is_na():
    ds = zeta(settings=zsettings(manufacturer_flag="manufacturer", listing_status="listed"))
    none = score("ALTMAN_Z", ds, market=None)
    assert none["status"] == "na" and none["reason_code"] == "NO_MARKET_DATA"
    other = score("ALTMAN_Z", ds, year=2024, market=zmarket())
    assert other["status"] == "na" and other["reason_code"] == "MARKET_YEAR" and "FY2025" in other["reason"]


GATING = [   # manufacturer flag, listing status, Z'' applies?, Z applies?
    ("non_manufacturer", "listed", True, False), ("non_manufacturer", "unlisted", True, False), ("non_manufacturer", "", True, False),
    ("manufacturer", "listed", False, True), ("manufacturer", "unlisted", False, False), ("manufacturer", "delisted", False, False),
    ("manufacturer", "", False, False), ("", "listed", False, False), ("", "", False, False),
]


@pytest.mark.parametrize("flag,listing,z2,z", GATING)
def test_variant_gating_uses_the_profile_never_inference(flag, listing, z2, z):
    ds = zeta(settings=zsettings(manufacturer_flag=flag, listing_status=listing))
    a = score("ALTMAN_Z2", ds, market=zmarket())
    b = score("ALTMAN_Z", ds, market=zmarket())
    assert (a["status"] == "ok") is z2 and (b["status"] == "ok") is z
    for r, applies in ((a, z2), (b, z)):
        if not applies:
            assert r["gated"] and r["value"] is None and r["reason_code"] in ("NOT_CLASSIFIED", "VARIANT_NOT_APPLICABLE", "VARIANT_OUT_OF_SCOPE")


def test_gating_messages_name_the_missing_classification_and_decision_d6():
    unset = score("ALTMAN_Z2", zeta(settings=zsettings(manufacturer_flag="", listing_status="")))
    assert "manufacturer flag is not set" in unset["reason"] and "never inferred" in unset["reason"]
    private = score("ALTMAN_Z2", zeta(settings=zsettings(manufacturer_flag="manufacturer", listing_status="unlisted")))
    assert "D6" in private["reason"]


# ======================================================================== Piotroski
def pio(year, ds=None):
    return {s["id"]: s["status"] for s in score("PIOTROSKI_F", ds, year)["signals"]}, score("PIOTROSKI_F", ds, year)


def test_piotroski_fy2025_signal_by_signal(record):
    signals, r = pio(2025)
    expected = {"P1": "pass",   # NI 112 > 0
                "P2": "pass",   # OCF 100 > 0
                "P3": "fail",   # ROA 112/1300 = 8.62% vs 119/1100 = 10.82%
                "P4": "fail",   # OCF 100 is below NI 112
                "P5": "pass",   # 130/1400 = 0.0929 vs 120/1200 = 0.1
                "P6": "fail",   # 580/330 = 1.76 vs 520/260 = 2.0
                "P7": "pass",   # 105 <= 105
                "P8": "fail",   # 40% vs 42%
                "P9": "fail"}   # 1400/1300 = 1.077 vs 1250/1100 = 1.136
    assert signals == expected
    record("PIOTROSKI_F", "01 normal values", "Zeta FY2025", "4 of 9", r["display"], r["display"] == "4 of 9" and r["value"] == "4.0000000000")
    assert r["evaluable"] == 9 and r["passed"] == 4 and r["extreme_note"] is None


def test_piotroski_fy2024_scores_seven(record):
    signals, r = pio(2024)
    assert [k for k, v in signals.items() if v == "fail"] == ["P6", "P7"]    # CR 2.0 vs 2.045; shares 105 vs 100
    record("PIOTROSKI_F", "01 normal values", "Zeta FY2024", "7 of 9", r["display"], r["display"] == "7 of 9")


def test_piotroski_signal_carries_the_inputs_behind_it():
    r = score("PIOTROSKI_F")
    p3 = next(s for s in r["signals"] if s["id"] == "P3")
    assert [v["label"] for v in p3["values"]] == ["ROA FY2025", "ROA FY2024"]
    assert close(p3["values"][0]["value"], 112 / 1300 * 100) and close(p3["values"][1]["value"], 119 / 1100 * 100)
    assert {i["key"] for i in r["inputs"]} >= {"net_income", "ocf", "total_assets", "lt_borrowings", "shares_outstanding"}


def test_piotroski_unevaluable_signals_are_not_scored_as_fails(record):
    # FY2023 is the second year of data: ROA, leverage and turnover need an opening balance for FY2022 (none)
    signals, r = pio(2023, zeta(settings=zsettings()))
    assert signals["P3"] == signals["P5"] == signals["P9"] == "not_evaluable"
    assert r["evaluable"] == 6 and r["display"] == f"{r['passed']} pass · 6 of 9 evaluable"
    passes = [k for k, v in signals.items() if v == "pass"]
    record("PIOTROSKI_F", "05 insufficient history", "FY2023 (no FY2021 balances)", f"{len(passes)} pass, 6 of 9 evaluable",
           r["display"], r["passed"] == len(passes) and r["status"] == "ok")
    assert any("not comparable with a full nine-signal score" in w for w in r["warnings"])
    assert all(s["reason"] for s in r["signals"] if s["status"] == "not_evaluable")


def test_piotroski_with_an_explicit_opening_balance_evaluates_the_signal():
    ds = zeta({2022: {"opening_total_assets": 950}}, settings=zsettings())
    # opening_total_assets is an opening field: use the period-level helper through the dataset values
    from finlens_engine.model import Value
    ds.periods[2022].values["opening_total_assets"] = Value(Decimal(950), "value")
    signals, r = pio(2023, ds)
    assert signals["P3"] == "pass" and signals["P5"] == "pass" and signals["P9"] == "pass"   # ROA 98/1000 vs 91/950; etc.
    assert r["evaluable"] == 9


def test_piotroski_all_nine_and_none(record):
    best = zeta({2025: dict(revenue=1600, cogs=900, net_income=150, ocf=160, current_assets=700)}, settings=zsettings())
    r = score("PIOTROSKI_F", best)
    record("PIOTROSKI_F", "01 normal values", "all nine pass", "9 of 9", r["display"], r["display"] == "9 of 9")
    assert r["extreme_note"] == "All nine signals pass."
    worst = zeta({2025: dict(net_income=-10, ocf=-20, lt_borrowings=400, shares_outstanding=120)}, settings=zsettings())
    w = score("PIOTROSKI_F", worst)
    record("PIOTROSKI_F", "04 negative", "no signal passes", "0 of 9", w["display"], w["display"] == "0 of 9")
    assert w["extreme_note"] == "No signal passes."


def test_piotroski_with_one_year_is_na_and_names_why(record):
    r = score("PIOTROSKI_F", zeta(years=(2025,), settings=zsettings()))
    record("PIOTROSKI_F", "05 insufficient history", "FY2025 only", "evaluable P1, P2, P4 only", r["display"],
           r["status"] == "ok" and r["evaluable"] == 3)
    empty = score("PIOTROSKI_F", zeta({2025: {k: None for k in ZETA[2025]}}, years=(2025,), settings=zsettings()))
    assert empty["status"] == "na" and empty["reason_code"] == "NO_SIGNAL_EVALUABLE" and empty["value"] is None


def test_piotroski_missing_input_makes_only_its_signals_unevaluable():
    signals, r = pio(2025, zeta({2025: {"shares_outstanding": None}}, settings=zsettings()))
    assert signals["P7"] == "not_evaluable" and sum(v == "not_evaluable" for v in signals.values()) == 1
    assert r["evaluable"] == 8 and r["passed"] == 3 and "x of 9" not in r["display"]


# ======================================================================== Beneish
def beneish_expected():
    dsri = (168 / 1400) / (130 / 1250)
    gmi = ((1250 - 725) / 1250) / ((1400 - 840) / 1400)
    aqi = (1 - (580 + 430) / 1500) / (1 - (520 + 380) / 1300)
    sgi = 1400 / 1250
    depi = (50 / (50 + 380)) / (56 / (56 + 430))
    sgai = (154 / 1400) / (125 / 1250)
    lvgi = ((330 + 130) / 1500) / ((260 + 120) / 1300)
    tata = (112 - 100) / 1500
    m = (-4.84 + 0.920 * dsri + 0.528 * gmi + 0.404 * aqi + 0.892 * sgi + 0.115 * depi - 0.172 * sgai + 4.679 * tata - 0.327 * lvgi)
    return dict(DSRI=dsri, GMI=gmi, AQI=aqi, SGI=sgi, DEPI=depi, SGAI=sgai, LVGI=lvgi, TATA=tata), m


def test_beneish_indices_and_score(record):
    idx, m = beneish_expected()
    r = score("BENEISH_M")
    record("BENEISH_M", "01 normal values", "Zeta FY2025", f"{m:.8g}", r["value"], r["status"] == "ok" and close(r["value"], m))
    got = {c["id"]: c["value"] for c in r["components"]}
    for k, v in idx.items():
        assert close(got[k], v), k
    assert r["zone"] is None and r["cutoff"] is None, "no verdict and no cutoff by default (decision D4)"
    assert any("proxy for income from continuing operations" in a for a in r["assumptions"])
    assert any("TATA" in w for w in r["warnings"])


def test_beneish_with_a_cutoff_states_it_as_the_owners_setting():
    _, m = beneish_expected()
    low = score("BENEISH_M", zeta(settings=zsettings(beneish_cutoff=Decimal(str(round(m - 1, 4))))))
    high = score("BENEISH_M", zeta(settings=zsettings(beneish_cutoff=Decimal(str(round(m + 1, 4))))))
    assert low["cutoff"]["relation"] == "above" and high["cutoff"]["relation"] == "not above"
    assert "owner" in low["cutoff"]["note"] and "not as a statistical finding" in low["cutoff"]["note"]


def test_beneish_is_na_when_any_index_is_unavailable_and_says_which(record):
    r = score("BENEISH_M", zeta({2025: {"sga": None}}, settings=zsettings()))
    record("BENEISH_M", "03 missing input", "SG&A missing", "N/A naming SGAI", r["display"],
           r["status"] == "na" and "SGAI" in r["reason"] and r["value"] is None)
    assert [c["status"] for c in r["components"] if c["id"] == "SGAI"] == ["na"]
    assert [c["status"] for c in r["components"] if c["id"] == "SGI"] == ["ok"]


@pytest.mark.parametrize("override,code", [
    ({2024: {"revenue": 0}}, "SGI"), ({2025: {"revenue": 0}}, "DSRI"),
    ({2025: {"cogs": 1400}}, "GMI"),           # current gross margin zero
    ({2024: {"trade_receivables": 0}}, "DSRI"),  # prior ratio zero
])
def test_beneish_zero_denominators(override, code, record):
    r = score("BENEISH_M", zeta(override, settings=zsettings()))
    record("BENEISH_M", "02 zero denominator", str(override), f"N/A naming {code}", r["display"],
           r["status"] == "na" and code in r["reason"])


def test_beneish_without_a_prior_year_is_na(record):
    r = score("BENEISH_M", zeta(years=(2025,), settings=zsettings()))
    record("BENEISH_M", "05 insufficient history", "FY2025 only", "N/A", r["display"], r["status"] == "na" and "FY2024" in r["reason"])


def test_beneish_uses_cash_flow_da_when_pl_da_is_missing():
    ds = zeta({2025: {"da": None, "da_cashflow": 56}, 2024: {"da": None, "da_cashflow": 50}}, settings=zsettings())
    assert close(score("BENEISH_M", ds)["value"], beneish_expected()[1])


# ======================================================================== DuPont
def test_dupont_three_and_five_factor_values(record):
    r3, r5 = score("DUPONT_3"), score("DUPONT_5")
    roe = 112 / ((600 + 680) / 2) * 100
    record("DUPONT_3", "01 normal values", "Zeta FY2025", f"{roe:.8g}", r3["value"], close(r3["value"], roe))
    record("DUPONT_5", "01 normal values", "Zeta FY2025", f"{roe:.8g}", r5["value"], close(r5["value"], roe))
    c3 = {c["id"]: c["value"] for c in r3["components"]}
    assert close(c3["NPM"], 112 / 1400 * 100) and close(c3["AT"], 1400 / 1400) and close(c3["EM"], 1400 / 640)
    c5 = {c["id"]: c["value"] for c in r5["components"]}
    assert close(c5["TB"], 112 / 160) and close(c5["IB"], 160 / 196) and close(c5["OM"], 196 / 1400 * 100)
    assert close(c5["AT"], 1.0) and close(c5["EM"], 1400 / 640)


@pytest.mark.parametrize("sid", ["DUPONT_3", "DUPONT_5"])
@pytest.mark.parametrize("year", [2023, 2024, 2025])
def test_dupont_zero_residual_against_net_income_over_average_equity_and_f16(sid, year, record):
    ds = zeta(settings=zsettings())
    r = evaluate_score(sid, ds, year)
    avg_eq = Fraction(str(ZETA[year - 1]["parent_equity"])) / 2 + Fraction(str(ZETA[year]["parent_equity"])) / 2
    exact = Fraction(str(ZETA[year]["net_income"])) / avg_eq * 100
    record(sid, "07 reconciliation", f"FY{year}", "residual 0 against NI / average equity and F16",
           r["reconciliation"]["residual"], r["reconciliation"]["residual"] == "0" and r["reconciliation"]["exact"])
    assert Decimal(r["value"]) == Decimal(exact.numerator * 10 ** 12 // exact.denominator) / Decimal(10 ** 12) or close(r["value"], float(exact))
    assert r["value"] == evaluate("F16", ds, year)["value"], "the chain equals F16 to ten places"


def test_dupont_factors_multiply_exactly_when_rebuilt_from_the_raw_figures():
    ds = zeta(settings=zsettings())
    ni, rev, pbt, ebit = (Fraction(str(ZETA[2025][k])) for k in ("net_income", "revenue", "pbt", "ebit"))
    ta = (Fraction(1300) + Fraction(1500)) / 2
    eq = (Fraction(600) + Fraction(680)) / 2
    assert (ni / pbt) * (pbt / ebit) * (ebit / rev) * (rev / ta) * (ta / eq) == ni / eq
    assert (ni / rev) * (rev / ta) * (ta / eq) == ni / eq


def test_asset_turnover_in_dupont_equals_f30_and_net_margin_equals_f14_on_standalone():
    ds = zeta(settings=zsettings())
    r = evaluate_score("DUPONT_3", ds, 2025)
    c = {x["id"]: x["value"] for x in r["components"]}
    assert close(c["AT"], evaluate("F30", ds, 2025)["value"]) and close(c["NPM"], evaluate("F14", ds, 2025)["value"])


def test_one_stored_average_per_company_year_is_shared_by_both_forms():
    ds = zeta(settings=zsettings())
    a, b = stored_average(ds, "parent_equity", 2025), stored_average(ds, "parent_equity", 2025)
    assert a is b and a.average == Decimal(640) and a.opening == Decimal(600) and a.closing == Decimal(680)
    t = stored_average(ds, "total_assets", 2025)
    assert t.average == Decimal(1400)
    r3, r5 = evaluate_score("DUPONT_3", ds, 2025), evaluate_score("DUPONT_5", ds, 2025)
    assert r3["reconciliation"]["average_equity"] == r5["reconciliation"]["average_equity"] == "640"
    assert r3["reconciliation"]["average_total_assets"] == r5["reconciliation"]["average_total_assets"] == "1400"


def test_dupont_uses_an_explicit_opening_balance_like_f16():
    from finlens_engine.model import Value
    ds = zeta(settings=zsettings())
    ds.periods[2025].values["opening_parent_equity"] = Value(Decimal(560), "value")
    r = evaluate_score("DUPONT_3", ds, 2025)
    assert close(r["value"], 112 / ((560 + 680) / 2) * 100) and r["value"] == evaluate("F16", ds, 2025)["value"]


def test_dupont_negative_or_zero_equity_is_not_meaningful_like_f16(record):
    for sid in ("DUPONT_3", "DUPONT_5"):
        r = score(sid, zeta({2025: {"parent_equity": -50}}, settings=zsettings()))
        record(sid, "04 negative", "closing equity -50", "N/M", r["display"], r["status"] == "nm" and r["value"] is None)
    assert evaluate("F16", zeta({2025: {"parent_equity": -50}}, settings=zsettings()), 2025)["status"] == "nm"


def test_dupont_zero_denominators_and_missing_inputs(record):
    cases = [("DUPONT_3", {"revenue": 0}, "Revenue"), ("DUPONT_5", {"pbt": 0}, "Pre-Tax Income"),
             ("DUPONT_5", {"ebit": 0}, "EBIT"), ("DUPONT_3", {"net_income": None}, "Missing input")]
    for sid, override, text in cases:
        r = score(sid, zeta({2025: override}, settings=zsettings()))
        record(sid, "02 zero denominator" if "issing" not in text else "03 missing input", str(override), "N/A", r["display"],
               r["status"] == "na" and text in r["reason"])
    first = score("DUPONT_3", zeta(years=(2025,), settings=zsettings()))
    assert first["status"] == "na" and "opening" in first["reason"].lower()


def test_dupont_five_factor_warns_when_pretax_income_is_negative():
    ds = zeta({2025: {"pbt": -10, "tax_expense": 0, "net_income": -10}}, settings=zsettings())
    r = score("DUPONT_5", ds)
    assert r["status"] == "ok" and r["reconciliation"]["residual"] == "0" and any("loss by a loss" in w for w in r["warnings"])


def test_dupont_on_a_consolidated_basis_uses_parent_attributable_figures():
    ds = zeta({2025: {"net_income_parent": 100, "minority_interest": 12, "net_income": 112}}, settings=zsettings(), basis="consolidated")
    r = score("DUPONT_5", ds)
    assert close(r["value"], 100 / 640 * 100) and r["value"] == evaluate("F16", ds, 2025)["value"]
    assert any("minority interest" in a for a in r["assumptions"])


# ======================================================================== cross-cutting
@pytest.mark.parametrize("kind", ["bank", "nbfc", "insurance"])
def test_scores_are_withheld_for_financial_companies(kind):
    ds = zeta(settings=zsettings(industry_class=kind, manufacturer_flag="non_manufacturer"))
    for sid in SCORES:
        r = score(sid, ds, market=zmarket())
        assert r["status"] == "na" and r["withheld"] and r["reason_code"] == "UNSUPPORTED_INDUSTRY" and r["value"] is None


@pytest.mark.parametrize("sid", sorted(SCORES))
def test_scaling_money_by_a_thousand_changes_no_score(sid):
    s = zsettings(manufacturer_flag="manufacturer", listing_status="listed") if sid == "ALTMAN_Z" else zsettings()
    a = evaluate_score(sid, zeta(settings=s), 2025, zmarket(market_cap=Decimal(1800)), 2025)
    b = evaluate_score(sid, zeta_in_thousands(s), 2025, zmarket(market_cap=Decimal(1800)), 2025)
    assert a["status"] == "ok" and (a["status"], a["value"], a["display"]) == (b["status"], b["value"], b["display"])


@pytest.mark.parametrize("sid", sorted(SCORES))
def test_every_result_has_the_trace_fields_and_a_version(sid):
    s = zsettings(manufacturer_flag="manufacturer", listing_status="listed") if sid == "ALTMAN_Z" else zsettings()
    r = evaluate_score(sid, zeta(settings=s), 2025, zmarket(), 2025)
    for key in ("formula_id", "formula_version", "expression", "inputs", "steps", "assumptions", "warnings", "status", "reason",
                "basis", "fiscal_year", "unit", "display", "citation"):
        assert key in r
    assert r["formula_version"] == "1.0" and r["inputs"] and r["citation"]
    assert all(i["source"].get("version_id") for i in r["inputs"] if i["role"] != "market")


def test_no_composite_score_and_no_verdict_vocabulary():
    results = evaluate_scores(zeta(settings=zsettings()), [2024, 2025], None, 2025)
    assert [s["id"] for s in results] == ["ALTMAN_Z2", "ALTMAN_Z", "PIOTROSKI_F", "BENEISH_M", "DUPONT_3", "DUPONT_5"]
    banned = ("composite", "overall score", "buy", "sell", "strong", "weak", "healthy", "bankrupt", "manipulat", "fraud", "red flag")
    for s in results:
        for r in s["results"].values():
            text = " ".join(filter(None, [r["display"], r["driver"], r["reason"], r["extreme_note"] or "",
                                          (r["zone"] or {}).get("name", "")])).lower()
            assert not any(b in text for b in banned), (s["id"], text)
    zones = {r["zone"]["name"] for s in results for r in s["results"].values() if r["zone"]}
    assert zones <= {"Safe zone", "Grey zone", "Distress zone"}


# ======================================================================== plain-language driver
def test_altman_driver_names_the_largest_weighted_movements():
    ds = zeta(settings=zsettings())
    r = evaluate_score("ALTMAN_Z2", ds, 2025)
    z24 = 6.56 * ((520 - 260) / 1300) + 3.26 * (380 / 1300) + 6.72 * (200 / 1300) + 1.05 * (600 / 700)
    assert r["driver"].startswith("Altman Z''-Score ")
    assert ("fell" if Z2 < z24 else "rose") in r["driver"]
    assert "Largest movements in weighted contribution" in r["driver"] and "X" in r["driver"]
    deltas = {"X1": 6.56 * (250 / 1500 - 260 / 1300), "X2": 3.26 * (480 / 1500 - 380 / 1300),
              "X3": 6.72 * (196 / 1500 - 200 / 1300), "X4": 1.05 * (680 / 820 - 600 / 700)}
    biggest = max(deltas, key=lambda k: abs(deltas[k]))
    assert r["driver"].split("Largest movements in weighted contribution: ")[1].startswith(biggest)


def test_piotroski_driver_lists_changed_signals():
    r = evaluate_score("PIOTROSKI_F", zeta(settings=zsettings()), 2025)
    assert "7 of 9 in FY2024" in r["driver"] and "4 of 9 in FY2025" in r["driver"]
    for name in ("Higher gross margin: pass to fail", "No increase in shares outstanding: fail to pass"):
        assert name in r["driver"]
    assert "Net income positive" not in r["driver"]      # unchanged signals are not listed


def test_dupont_driver_describes_every_factor_without_judgement():
    r = evaluate_score("DUPONT_5", zeta(settings=zsettings()), 2025)
    assert "fell from" in r["driver"] and "Factor by factor" in r["driver"]
    for label in ("Tax burden", "Interest burden", "EBIT margin", "Asset turnover", "Equity multiplier"):
        assert label in r["driver"]


def test_driver_says_when_there_is_nothing_to_compare():
    first = evaluate_score("ALTMAN_Z2", zeta(years=(2025,), settings=zsettings()), 2025)
    assert first["driver"] == "No FY2024 data to compare with, so no movement is described."
    ds = zeta({2024: {"retained_earnings": None}}, settings=zsettings())
    r = evaluate_score("ALTMAN_Z2", ds, 2025)
    assert "FY2024 could not be calculated" in r["driver"]


# ---- boundary cases added after mutation testing
def test_piotroski_p4_requires_cash_flow_strictly_above_net_income():
    equal = zeta({2025: {"ocf": 112}}, settings=zsettings())
    signals = {s["id"]: s["status"] for s in score("PIOTROSKI_F", equal)["signals"]}
    assert signals["P4"] == "fail"
    above = zeta({2025: {"ocf": 112.01}}, settings=zsettings())
    assert {s["id"]: s["status"] for s in score("PIOTROSKI_F", above)["signals"]}["P4"] == "pass"


def test_piotroski_p7_equal_share_count_passes_and_p5_equal_leverage_fails():
    s = {x["id"]: x["status"] for x in score("PIOTROSKI_F")["signals"]}
    assert s["P7"] == "pass"                       # 105 and 105
    # leverage equal to last year's 120/1200 = 0.1: 130 -> 140 over average assets 1400
    s = {x["id"]: x["status"] for x in score("PIOTROSKI_F", zeta({2025: {"lt_borrowings": 140}}, settings=zsettings()))["signals"]}
    assert s["P5"] == "fail"


@pytest.mark.parametrize("sid", ["DUPONT_3", "DUPONT_5"])
def test_dupont_is_not_meaningful_when_only_opening_equity_is_not_positive(sid):
    ds = zeta({2024: {"parent_equity": -50, "total_liabilities": 1350}}, settings=zsettings())
    r = score(sid, ds)                 # FY2025 opening equity is FY2024's closing: -50
    assert r["status"] == "nm" and "zero or negative" in r["reason"]
    assert evaluate("F16", ds, 2025)["status"] == "nm"


def test_unset_manufacturer_flag_is_never_treated_as_either_value():
    ds = zeta(settings=zsettings(manufacturer_flag=""))
    for sid in ("ALTMAN_Z2", "ALTMAN_Z"):
        r = score(sid, ds, market=zmarket())
        assert r["status"] == "na" and r["reason_code"] == "NOT_CLASSIFIED"
