"""The per-formula test matrix required for V1."""
import math
from decimal import Decimal

import pytest

from finlens_engine.formulas import REGISTRY, evaluate
from finlens_engine.model import CompanySettings, Dataset
from helpers import ALPHA, NA, NM, alpha, market, period


def run(fid, ds=None, year=2024, start=None, mkt="default"):
    ds = ds or alpha()
    f = REGISTRY[fid]
    if f.scope == "cagr":
        year = 2025 if year == 2024 else year
        start = 2023 if start is None else start
    if mkt == "default":
        mkt = market()
    return evaluate(fid, ds, year, start_year=start, market=mkt)


def close(actual, expected):
    return actual is not None and math.isclose(float(actual), float(expected), rel_tol=1e-9, abs_tol=1e-9)


# ------------------------------------------------------------------ 1. normal values
D = 365
EXPECTED = {   # FY2024 (CAGR: FY2023 -> FY2025)
    "D01": 1200, "D02": 1200 - 720, "D03": 180, "D04": 180 + 60, "D05": 120, "D06": 1200,
    "D07": 60 + 220 + 20, "D08": 440, "D09": 150, "D10": 90, "FCF": 150 - 90,
    "F3": 600 / 300, "F4": (600 - 170) / 300, "F5": 140 / 300,
    "F11": (1200 - 720) / 1200 * 100, "F12": 180 / 1200 * 100, "F13": (180 + 60) / 1200 * 100,
    "F14": 120 / 1200 * 100, "F15": 120 / ((1000 + 1200) / 2) * 100, "F16": 110 / ((360 + 440) / 2) * 100,
    "F17": 180 / (((1000 - 250) + (1200 - 300)) / 2) * 100,
    "F18": (180 * (1 - 40 / 160)) / (((275 + 400 - 100) + (300 + 500 - 140)) / 2) * 100,
    "F22": 300 / 440, "F23": 300 / 1200, "F25": 180 / 30, "F27": 440 / 1200, "F29": 150 / 300,
    "F30": 1200 / 1100, "F31": 720 / ((150 + 170) / 2), "F32": 1200 / ((120 + 160) / 2),
    "F33": (720 + 170 - 150) / ((80 + 100) / 2), "F35": 160 / 720 * D, "F36": 140 / 1200 * D,
    "F37": 90 / 740 * D, "F34": 160 / 720 * D + 140 / 1200 * D - 90 / 740 * D,
    "F63": 150 / 1200 * 100, "F64": 60 / 1200 * 100, "F65": 60 / 120, "F66": 90 / 150 * 100,
    "F67": 150 / ((250 + 300) / 2), "F68": 150 / ((1000 + 1200) / 2), "F69": 150 / 90,   # F67/F68: average balances (V1.1, D1)
    "F40": (math.sqrt(1440 / 1000) - 1) * 100, "F41": (math.sqrt(121 / 100) - 1) * 100,
    "F42": (math.sqrt(16.9 / 10) - 1) * 100, "F43": (math.sqrt((192.5 + 72) / (150 + 50)) - 1) * 100,
    "F47": 2200 / 110, "F48": 240 / 12, "F49": 2200 / 440, "F50": 2200 + 300 + 0 + 60 - 140,
    "F51": (2200 + 300 + 0 + 60 - 140) / 240, "F55": 110 / 2200 * 100,
}


V2_FORMULAS = {"F8", "F9", "F19", "F76", "F77", "F78", "F79"}   # their matrix is in test_v2_formulas.py


def test_every_registered_formula_has_an_expected_value():
    assert set(EXPECTED) | V2_FORMULAS == set(REGISTRY)
    assert not set(EXPECTED) & V2_FORMULAS


@pytest.mark.parametrize("fid", sorted(EXPECTED))
def test_normal(fid, record):
    r = run(fid)
    record(fid, "01 normal values", "Alpha (fictional) FY2024; CAGR FY2023-25", f"{EXPECTED[fid]:.8g}",
           r["value"] or r["display"], r["status"] == "ok" and close(r["value"], EXPECTED[fid]))


# ------------------------------------------------------------------ 2. zero denominators
ZERO_CASES = {
    "F3": {2024: {"current_liabilities": 0}}, "F4": {2024: {"current_liabilities": 0}},
    "F5": {2024: {"current_liabilities": 0}}, "F11": {2024: {"revenue": 0}}, "F12": {2024: {"revenue": 0}},
    "F13": {2024: {"revenue": 0}}, "F14": {2024: {"revenue": 0}},
    "F15": {2023: {"total_assets": 0}, 2024: {"total_assets": 0}},
    "F17": {y: {"total_assets": 300, "current_liabilities": 300} for y in (2023, 2024)},
    "F18": {y: {"st_borrowings": 0, "lt_borrowings": 0, "current_lt_debt": 0, "parent_equity": 40,
                "minority_interest": 0, "cash": 40} for y in (2023, 2024)},
    "F22": {2024: {"parent_equity": 0}}, "F23": {2024: {"total_assets": 0}},
    "F25": {2024: {"interest_expense": 0}}, "F27": {2024: {"total_assets": 0}},
    "F29": {2024: {"st_borrowings": 0, "lt_borrowings": 0, "current_lt_debt": 0}},
    "F30": {y: {"total_assets": 0} for y in (2023, 2024)},
    "F31": {y: {"inventory": 0} for y in (2023, 2024)},
    "F32": {y: {"trade_receivables": 0} for y in (2023, 2024)},
    "F33": {y: {"trade_payables": 0} for y in (2023, 2024)},
    "F35": {2024: {"cogs": 0}}, "F36": {2024: {"revenue": 0}},
    "F37": {2024: {"cogs": 0, "inventory": 150}}, "F34": {2024: {"cogs": 0}},
    "F63": {2024: {"revenue": 0}}, "F64": {2024: {"revenue": 0}}, "F65": {2024: {"net_income": 0}},
    "F66": {2024: {"ocf": 0}}, "F67": {y: {"current_liabilities": 0} for y in (2023, 2024)},
    "F68": {y: {"total_assets": 0} for y in (2023, 2024)}, "F69": {2024: {"capex": 0}},
}


@pytest.mark.parametrize("fid", sorted(ZERO_CASES))
def test_zero_denominator(fid, record):
    r = run(fid, alpha(ZERO_CASES[fid]))
    record(fid, "02 zero denominator", ZERO_CASES[fid], "N/A", r["display"],
           r["status"] == "na" and r["value"] is None and bool(r["reason"]))


@pytest.mark.parametrize("fid,mkt", [("F47", None), ("F48", {"expected_eps": Decimal(0)}),
                                     ("F49", None), ("F51", None), ("F55", {"market_cap": Decimal(0)})])
def test_zero_denominator_valuation(fid, mkt, record):
    over = {"F47": {2024: {"net_income_parent": 0}}, "F49": {2024: {"parent_equity": 0}},
            "F51": {2024: {"ebit": 0, "da": 0}}}.get(fid)
    r = run(fid, alpha(over), mkt=market(**(mkt or {})))
    record(fid, "02 zero denominator", over or mkt, "N/A", r["display"], r["status"] == "na")


@pytest.mark.parametrize("fid", ["F40", "F41", "F42", "F43"])
def test_zero_beginning_cagr(fid, record):
    over = {2023: {"revenue": 0, "net_income": 0, "eps_diluted": 0, "ebit": 0, "da": 0}}
    r = run(fid, alpha(over))
    record(fid, "02 zero denominator", "beginning value 0", "N/M", r["display"], r["status"] == "nm")


# ------------------------------------------------------------------ 3. missing inputs
DEBT = [("st_borrowings", 2024), ("lt_borrowings", 2024), ("current_lt_debt", 2024)]


def at(*keys, year=2024):
    return [(k, year) for k in keys]


def both(*keys):
    return at(*keys, year=2023) + at(*keys)


REQUIRED = {
    "D01": at("revenue"), "D02": at("revenue", "cogs"), "D03": at("ebit"), "D04": at("ebit", "da"),
    "D05": at("net_income"), "D06": at("total_assets"), "D07": DEBT, "D08": at("parent_equity"),
    "D09": at("ocf"), "D10": at("capex"), "FCF": at("ocf", "capex"),
    "F3": at("current_assets", "current_liabilities"),
    "F4": at("current_assets", "inventory", "current_liabilities"), "F5": at("cash", "current_liabilities"),
    "F11": at("revenue", "cogs"), "F12": at("ebit", "revenue"), "F13": at("ebit", "da", "revenue"),
    "F14": at("net_income", "revenue"), "F15": at("net_income") + both("total_assets"),
    "F16": at("net_income_parent") + both("parent_equity"),
    "F17": at("ebit") + both("total_assets", "current_liabilities"),
    "F18": at("ebit", "tax_expense", "pbt") + DEBT + both("parent_equity", "minority_interest", "cash"),
    "F22": DEBT + at("parent_equity"), "F23": DEBT + at("total_assets"),
    "F25": at("ebit", "interest_expense"), "F27": at("parent_equity", "total_assets"), "F29": DEBT + at("ocf"),
    "F30": at("revenue") + both("total_assets"), "F31": at("cogs") + both("inventory"),
    "F32": at("revenue") + both("trade_receivables"), "F33": at("cogs") + both("trade_payables"),
    "F35": at("cogs") + both("inventory"), "F36": at("revenue") + both("trade_receivables"),
    "F37": at("cogs") + both("trade_payables"),
    "F34": at("cogs", "revenue") + both("inventory", "trade_receivables", "trade_payables"),
    "F63": at("ocf", "revenue"), "F64": at("ocf", "capex", "revenue"), "F65": at("ocf", "capex", "net_income"),
    "F66": at("capex", "ocf"), "F67": at("ocf") + both("current_liabilities"), "F68": at("ocf") + both("total_assets"),
    "F69": at("ocf", "capex"),
    "F40": at("revenue", year=2023) + at("revenue", year=2025),
    "F41": at("net_income", year=2023) + at("net_income", year=2025),
    "F42": at("eps_diluted", year=2023) + at("eps_diluted", year=2025),
    "F43": at("ebit", "da", year=2023) + at("ebit", "da", year=2025),
    "F47": at("net_income_parent"), "F49": at("parent_equity"),
    "F50": DEBT + at("preference_capital", "minority_interest", "cash"),
    "F51": DEBT + at("preference_capital", "minority_interest", "cash", "ebit", "da"),
    "F55": at("net_income_parent"),
}


@pytest.mark.parametrize("fid,key,year", [(f, k, y) for f, l in sorted(REQUIRED.items()) for k, y in l])
def test_missing_input(fid, key, year, record):
    from finlens_engine.fields import FIELD_MAP
    r = run(fid, alpha({year: {key: None}}))
    label = FIELD_MAP[key].label
    named = label in (r["reason"] or "") or (key == "da" and "Depreciation" in (r["reason"] or ""))
    record(fid, "03 missing input", f"{key} FY{year} missing", "N/A naming the input",
           f"{r['display']}: {r['reason']}", r["status"] == "na" and r["value"] is None and named)


@pytest.mark.parametrize("fid,attr", [("F47", "market_cap"), ("F48", "share_price"), ("F48", "expected_eps"),
                                      ("F49", "market_cap"), ("F50", "market_cap"), ("F51", "market_cap"),
                                      ("F55", "market_cap")])
def test_missing_market_input(fid, attr, record):
    r = run(fid, mkt=market(**{attr: None}))
    record(fid, "03 missing input", f"market {attr} missing", "N/A", f"{r['display']}: {r['reason']}",
           r["status"] == "na" and "market data" in r["reason"])


def test_all_missing_inputs_are_named_together():
    r = run("F3", alpha({2024: {"current_assets": None, "current_liabilities": None}}))
    assert "Current Assets" in r["reason"] and "Current Liabilities" in r["reason"]


@pytest.mark.parametrize("status,expected", [(NA, "na"), (NM, "nm")])
def test_declared_status_is_respected(status, expected):
    assert run("F25", alpha({2024: {"interest_expense": status}}))["status"] == expected


def test_zero_is_not_missing():
    r = run("F5", alpha({2024: {"cash": 0}}))
    assert r["status"] == "ok" and Decimal(r["value"]) == 0


# ------------------------------------------------------------------ 4. negative values
NEGATIVE = [
    # id, overrides, market, status, value, warning fragment
    ("D03", {2024: {"ebit": -50}}, None, "ok", -50, None),
    ("D04", {2024: {"ebit": -100}}, None, "ok", -40, None),
    ("D05", {2024: {"net_income": -5}}, None, "ok", -5, None),
    ("D08", {2024: {"parent_equity": -5}}, None, "ok", -5, None),
    ("D09", {2024: {"ocf": -5}}, None, "ok", -5, None),
    ("FCF", {2024: {"ocf": -50}}, None, "ok", -140, "negative"),
    ("F4", {2024: {"inventory": 900}}, None, "ok", -1, None),
    ("F11", {2024: {"cogs": 1500}}, None, "ok", -25, None),
    ("F12", {2024: {"ebit": -120}}, None, "ok", -10, None),
    ("F13", {2024: {"ebit": -120}}, None, "ok", -5, None),
    ("F14", {2024: {"net_income": -60}}, None, "ok", -5, None),
    ("F15", {2024: {"net_income": -110}}, None, "ok", -10, None),
    ("F16", {2024: {"net_income_parent": -40}}, None, "ok", -10, None),
    ("F16", {2024: {"parent_equity": -10}}, None, "nm", None, None),
    ("F16", {2023: {"parent_equity": -10}}, None, "nm", None, None),
    ("F17", {2024: {"ebit": -165}}, None, "ok", -20, None),
    ("F17", {y: {"current_liabilities": 5000} for y in (2023, 2024)}, None, "nm", None, None),
    ("F18", {2024: {"pbt": -1}}, None, "na", None, None),
    ("F18", {2024: {"pbt": 0}}, None, "na", None, None),
    ("F18", {y: {"cash": 5000} for y in (2023, 2024)}, None, "nm", None, None),
    ("F18", {2024: {"ebit": -100}}, None, "ok", -75 / 617.5 * 100, "operating loss"),
    ("F22", {2024: {"parent_equity": -100}}, None, "nm", None, None),
    ("F25", {2024: {"ebit": -60}}, None, "ok", -2, "negative"),
    ("F27", {2024: {"parent_equity": -120}}, None, "ok", -0.1, "negative"),
    ("F29", {2024: {"ocf": -30}}, None, "ok", -0.1, "negative"),
    ("F63", {2024: {"ocf": -120}}, None, "ok", -10, "negative"),
    ("F64", {2024: {"ocf": -30}}, None, "ok", -10, "negative"),
    ("F65", {2024: {"ocf": -30, "net_income": -60}}, None, "ok", 2, "Both"),
    ("F65", {2024: {"net_income": -60}}, None, "ok", -1, "Net Income is negative"),
    ("F66", {2024: {"ocf": -180}}, None, "ok", -50, "negative"),
    ("F67", {2024: {"ocf": -30}}, None, "ok", -30 / 275, "negative"),
    ("F68", {2024: {"ocf": -120}}, None, "ok", -120 / 1100, "negative"),
    ("F69", {2024: {"ocf": -45}}, None, "ok", -0.5, "negative"),
    ("F40", {2025: {"revenue": 0}}, None, "nm", None, None),
    ("F41", {2023: {"net_income": -100}}, None, "nm", None, None),
    ("F41", {2025: {"net_income": -100}}, None, "nm", None, None),
    ("F41", {2023: {"net_income": -100}, 2025: {"net_income": -50}}, None, "nm", None, None),
    ("F42", {2023: {"eps_diluted": -1}}, None, "nm", None, None),
    ("F43", {2025: {"ebit": -500}}, None, "nm", None, None),
    ("F47", {2024: {"net_income_parent": -10}}, None, "na", None, None),
    ("F48", None, {"expected_eps": Decimal(-2)}, "na", None, None),
    ("F49", {2024: {"parent_equity": -10}}, None, "na", None, None),
    ("F50", None, {"market_cap": Decimal(0), "share_price": None}, "ok", 220, None),
    ("F50", {2024: {"cash": 5000}}, None, "ok", 2200 + 300 + 60 - 5000, "negative"),
    ("F51", {2024: {"ebit": -100}}, None, "na", None, None),
    ("F55", {2024: {"net_income_parent": -22}}, None, "ok", -1, "negative"),
]


@pytest.mark.parametrize("fid,over,mkt,status,expected,warning", NEGATIVE)
def test_negative(fid, over, mkt, status, expected, warning, record):
    r = run(fid, alpha(over), mkt=market(**(mkt or {})))
    ok = r["status"] == status and (expected is None or close(r["value"], expected))
    if warning:
        ok = ok and any(warning.lower() in w.lower() for w in r["warnings"])
    record(fid, "04 negative values", over or mkt, expected if status == "ok" else status.upper(),
           r["value"] or r["display"], ok)


# ------------------------------------------------------------------ 5. insufficient history
AVERAGE_BASED = ["F15", "F16", "F17", "F18", "F30", "F31", "F32", "F33", "F34", "F35", "F36", "F37", "F67", "F68"]


@pytest.mark.parametrize("fid", AVERAGE_BASED)
def test_no_opening_balance_with_one_year(fid, record):
    r = run(fid, alpha(years=(2024,)))
    record(fid, "05 insufficient history", "only FY2024 available", "N/A (no closing-balance substitution)",
           f"{r['display']}: {r['reason']}", r["status"] == "na" and "Opening balance unavailable" in r["reason"])


@pytest.mark.parametrize("fid", AVERAGE_BASED)
def test_gap_year_is_not_bridged(fid, record):
    r = run(fid, alpha(years=(2023, 2025)), year=2025)
    record(fid, "05 insufficient history", "FY2024 absent; analysing FY2025", "N/A", r["display"], r["status"] == "na")


@pytest.mark.parametrize("fid", ["F40", "F41", "F42", "F43"])
def test_cagr_needs_two_year_span_and_endpoints(fid, record):
    one = run(fid, start=2024)
    absent = run(fid, alpha(years=(2024, 2025)), start=2023)
    record(fid, "05 insufficient history", "1-year span", "N/A", one["display"], one["status"] == "na")
    record(fid, "05 insufficient history", "start year absent", "N/A", absent["display"], absent["status"] == "na")


@pytest.mark.parametrize("fid", sorted(set(EXPECTED) - set(AVERAGE_BASED) - {"F40", "F41", "F42", "F43"}))
def test_single_year_formulas_work_with_one_year(fid, record):
    r = run(fid, alpha(years=(2024,)))
    record(fid, "05 insufficient history", "only FY2024 available (not needed)", f"{EXPECTED[fid]:.8g}",
           r["value"], close(r["value"], EXPECTED[fid]))


# ------------------------------------------------------------------ 6. average balances
OPENING = {2024: {"opening_total_assets": 800, "opening_current_liabilities": 200, "opening_parent_equity": 360,
                  "opening_minority_interest": 40, "opening_cash": 100, "opening_inventory": 150,
                  "opening_trade_receivables": 120, "opening_trade_payables": 80, "opening_st_borrowings": 50,
                  "opening_lt_borrowings": 200, "opening_current_lt_debt": 25}}
OPENING_EXPECTED = {**{f: EXPECTED[f] for f in AVERAGE_BASED},
                    "F15": 120 / ((800 + 1200) / 2) * 100, "F30": 1200 / 1000,
                    "F17": 180 / (((800 - 200) + 900) / 2) * 100,
                    "F67": 150 / ((200 + 300) / 2), "F68": 150 / ((800 + 1200) / 2)}


@pytest.mark.parametrize("fid", AVERAGE_BASED)
def test_explicit_opening_balance(fid, record):
    r = run(fid, alpha(OPENING, years=(2024,)))
    record(fid, "06 average balances", "single year with explicit opening balances", f"{OPENING_EXPECTED[fid]:.8g}",
           r["value"] or r["reason"], close(r["value"], OPENING_EXPECTED[fid]))


def test_explicit_opening_overrides_prior_year_and_warns():
    r = run("F15", alpha(OPENING))
    assert close(r["value"], 12) and any("differs" in w for w in r["warnings"])


# ------------------------------------------------------------------ 7. unit normalisation
UNITS = {"thousands": 10**3, "lakhs": 10**5, "millions": 10**6, "crores": 10**7, "billions": 10**9}


@pytest.mark.parametrize("fid", sorted(EXPECTED))
def test_units(fid, record):
    """The same amounts stated in different units (a different one each year) give identical results."""
    stated = {2023: ("lakhs", 10**5), 2024: ("thousands", 10**3), 2025: ("crores", 10**7)}
    r = run(fid, alpha(units=stated))
    record(fid, "07 unit normalisation", "FY23 lakhs, FY24 thousands, FY25 crores", f"{EXPECTED[fid]:.8g}",
           r["value"], close(r["value"], EXPECTED[fid]))


@pytest.mark.parametrize("unit,mult", UNITS.items())
def test_unit_multiplier(unit, mult):
    ds = Dataset("consolidated", [period(2024, ALPHA[2024], unit=unit)])
    assert Decimal(evaluate("D01", ds, 2024)["value"]) == 1200 * mult


def test_share_unit_and_per_share_are_not_money_scaled():
    p = period(2024, {"eps_diluted": "12", "shares_outstanding": 5, "revenue": 1}, unit="crores")
    p.share_unit = "lakhs"
    from finlens_engine.context import Context
    c = Context(Dataset("consolidated", [p]), 2024)
    assert c.value("eps_diluted") == 12 and c.value("shares_outstanding") == 500000


# ------------------------------------------------------------------ 8. multiple years
Y2025 = {"F3": 660 / 330, "F15": 121 / 1300 * 100, "FCF": -30, "F63": 120 / 1440 * 100,
         "F31": 900 / 180, "F22": 350 / 530, "F25": 192.5 / 38.5}
MULTI = {f: Y2025.get(f) for f in EXPECTED}


@pytest.mark.parametrize("fid", sorted(EXPECTED))
def test_multiple_years_are_independent(fid, record):
    """Changing a year outside the formula's window must not change its result."""
    junk = {k: 7 for k in ALPHA[2025] if k != "preference_capital"}
    if REGISTRY[fid].scope == "cagr":
        r = run(fid, alpha({2024: junk}))
    else:
        r = run(fid, alpha({2025: junk}))
    record(fid, "08 multiple years", "unrelated year overwritten with other figures", f"{EXPECTED[fid]:.8g}",
           r["value"], close(r["value"], EXPECTED[fid]))


@pytest.mark.parametrize("fid", sorted(Y2025))
def test_second_year(fid, record):
    r = run(fid, year=2025)
    record(fid, "08 multiple years", "Alpha FY2025", f"{Y2025[fid]:.8g}", r["value"], close(r["value"], Y2025[fid]))


# ------------------------------------------------------------------ 9. basis separation
@pytest.mark.parametrize("fid", sorted(EXPECTED))
def test_basis_separation(fid, record):
    mixed_rejected = False
    try:
        Dataset("consolidated", [period(2023, ALPHA[2023], "standalone"), period(2024, ALPHA[2024])])
    except ValueError:
        mixed_rejected = True
    standalone = alpha({y: {"minority_interest": NA, "net_income_parent": None} for y in ALPHA}, basis="standalone")
    r = run(fid, standalone)
    record(fid, "09 basis separation", "mixed-basis dataset; standalone-only dataset",
           "mixing rejected; result labelled standalone", f"rejected={mixed_rejected}; basis={r['basis']}",
           mixed_rejected and r["basis"] == "standalone" and all(
               i["role"] == "market" or i["source"]["fiscal_year"] in standalone.periods for i in r["inputs"]))


def test_standalone_uses_own_income_and_nil_nci():
    ds = alpha({y: {"minority_interest": None, "net_income_parent": None} for y in ALPHA}, basis="standalone")
    assert close(run("F16", ds)["value"], 120 / 400 * 100)
    assert close(run("F50", ds)["value"], 2200 + 300 - 140)


def test_consolidated_roe_never_falls_back_to_total_income():
    assert run("F16", alpha({2024: {"net_income_parent": None}}))["status"] == "na"


# ------------------------------------------------------------------ 10. trace
@pytest.mark.parametrize("fid", sorted(EXPECTED))
def test_trace(fid, record):
    r = run(fid)
    f = REGISTRY[fid]
    ok = (r["formula_id"] == fid and r["name"] == f.name and r["expression"] == f.expression
          and r["formula_version"] == f.version and r["unit"] == f.unit and r["inputs"]
          and all(i["label"] and i["status"] and i["source"].get("source_ref") for i in r["inputs"]))
    record(fid, "10 calculation trace", "Alpha FY2024", "id, expression, version, unit, sourced inputs",
           f"{len(r['inputs'])} inputs, {len(r['steps'])} steps", bool(ok))


def test_debt_to_equity_trace_shows_components():
    r = run("F22")
    assert [i["key"] for i in r["inputs"]] == ["st_borrowings", "lt_borrowings", "current_lt_debt", "parent_equity"]
    assert any(s["label"].startswith("Total Debt") and Decimal(s["value"]) == 300 for s in r["steps"])
    assert any("lease" in a for a in r["assumptions"])


# ------------------------------------------------------------------ method-specific rules
def test_lease_liabilities_excluded_from_debt():
    r = run("D07", alpha({2024: {"current_lease_liabilities": 999, "noncurrent_lease_liabilities": 999}}))
    assert Decimal(r["value"]) == 300


@pytest.mark.parametrize("presentation", ["current_in_short_term", "current_in_long_term"])
def test_embedded_current_portion_not_double_counted(presentation):
    r = run("D07", alpha(debt_presentation=presentation))
    assert Decimal(r["value"]) == 280


def test_not_applicable_debt_component_is_nil_but_disclosed():
    r = run("D07", alpha({2024: {"current_lt_debt": NA}}))
    assert Decimal(r["value"]) == 280 and any("Not Applicable" in a for a in r["assumptions"])


def test_purchases_method_1_requires_suitability():
    over = {2024: {"purchases_stock_in_trade": 900}}
    used = run("F33", alpha(over, purchases_suitable="yes"))
    assert close(used["value"], 900 / 90) and "reported" in used["method"] and not used["estimated"]
    skipped = run("F33", alpha(over))
    assert close(skipped["value"], 740 / 90) and skipped["method"].startswith("Estimated") and skipped["estimated"]


def test_purchases_method_3_cogs_proxy():
    # Opening inventory unavailable, opening payables available through an explicit entry.
    ds = alpha({2024: {"opening_trade_payables": 80, "opening_inventory": None}, 2023: {"inventory": None}})
    for fid, expected in (("F33", 720 / 90), ("F37", 90 / 720 * 365)):
        r = run(fid, ds)
        assert close(r["value"], expected), r["reason"]
        assert r["method"].startswith("COGS-only") and r["estimated"]


def test_negative_estimated_purchases():
    r = run("F33", alpha({2023: {"inventory": 2000}}))
    assert r["status"] == "na" and r["reason_code"] == "NON_POSITIVE_PURCHASES"


def test_f33_and_f37_share_method():
    assert run("F33")["method"] == run("F37")["method"] == run("F34")["method"]


def test_inventory_not_applicable():
    ds = alpha({y: {"inventory": NA} for y in ALPHA})
    assert close(run("F4", ds)["value"], 2)
    assert run("F31", ds)["status"] == "na" and run("F34", ds)["status"] == "na"
    assert run("F33", ds)["method"].startswith("COGS-only")


def test_da_falls_back_to_cash_flow():
    r = run("F13", alpha({2024: {"da": None, "da_cashflow": 60}}))
    assert close(r["value"], 20) and any("cash flow" in a for a in r["assumptions"])


@pytest.mark.parametrize("method,expected", [("pbt_plus_interest", 160 + 30),
                                             ("pbt_plus_interest_less_other_income", 160 + 30 - 15)])
def test_derived_ebit(method, expected):
    r = run("D03", alpha({2024: {"other_income": 15}}, ebit_method=method))
    assert Decimal(r["value"]) == expected


def test_ebit_other_income_warning():
    assert any("INCLUDE" in w for w in run("F12", alpha(ebit_other_income="included"))["warnings"])
    assert any("not stated" in w for w in run("F12", alpha(ebit_other_income="not_stated"))["warnings"])


def test_roe_preference_warning():
    assert any("Preference" in w for w in run("F16", alpha({2024: {"preference_capital": 10}}))["warnings"])


def test_eps_basis_setting():
    r = run("F42", alpha(settings=CompanySettings(eps_basis="basic")))
    assert close(r["value"], (math.sqrt(17.875 / 11) - 1) * 100)


def test_currency_mismatch_blocks_averages_cagr_and_valuation():
    ds = alpha()
    ds.periods[2023].currency = "USD"
    assert run("F15", ds)["reason_code"] == "CURRENCY_MISMATCH"
    assert run("F40", ds)["reason_code"] == "CURRENCY_MISMATCH"
    assert run("F47", mkt=market(currency="USD"))["reason_code"] == "CURRENCY_MISMATCH"


def test_market_cap_unit():
    assert close(run("F47", alpha(units={2024: ("lakhs", 1)}), mkt=market(market_cap_unit="lakhs"))["value"], 20)


@pytest.mark.parametrize("industry", ["bank", "nbfc", "insurance"])
def test_unsupported_industry_withholds_ratios(industry):
    ds = alpha(settings=CompanySettings(industry_class=industry))
    assert run("F22", ds)["reason_code"] == "UNSUPPORTED_INDUSTRY"
    assert run("D01", ds)["status"] == "ok"


@pytest.mark.parametrize("b,e,n,expected", [(100, 121, 2, 0.1), (100, 100, 3, 0), (200, 100, 2, math.sqrt(.5) - 1),
                                            (100, 200, 5, 2 ** .2 - 1)])
def test_generic_cagr(b, e, n, expected):
    from finlens_engine.formulas import cagr
    assert close(cagr(Decimal(b), Decimal(e), n), expected)
