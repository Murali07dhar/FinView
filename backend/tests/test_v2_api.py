"""V2 through the API: company settings (D7, D8), scores in the analysis, snapshots, PDF, migration 0004."""
import json
from decimal import Decimal

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import select

from test_api import client, company_body, database, make_company  # noqa: F401  (sets the test environment; database = fixture)
from test_v1_1_api import pdf_text  # noqa: E402
from app.config import BACKEND_DIR, settings  # noqa: E402
from app.db import Base, SessionLocal, engine  # noqa: E402
from app.models import AnalysisSnapshot, AuditLog, Company  # noqa: E402
from helpers_v2 import ZETA  # noqa: E402

NA = {"status": "not_applicable", "amount": None}


def zeta_payload(year, **override):
    figures = {**ZETA[year], "net_income_parent": ZETA[year]["net_income"], **override}
    values = {k: (NA if isinstance(v, tuple) else {"status": "value", "amount": str(v)}) for k, v in figures.items() if v is not None}
    values["minority_interest"] = NA
    return {"meta": {"fiscal_year": year, "basis": "consolidated", "currency": "INR", "unit": "absolute", "share_unit": "absolute",
                     "data_nature": "reported", "source_ref": f"Fictional Zeta FY{year}"}, "values": values, "base_version_id": None}


def zeta_company(c, years=(2022, 2023, 2024, 2025), **company):
    cid = make_company(c, name="Zeta (Fictional)", manufacturer_flag="non_manufacturer", listing_status="listed", **company)
    for y in years:
        r = c.post(f"/api/companies/{cid}/datasets", json=zeta_payload(y))
        assert r.status_code == 201, (y, r.text)
    return cid


def analysis(c, cid, **q):
    r = c.get(f"/api/companies/{cid}/analysis", params=q)
    assert r.status_code == 200, r.text
    return r.json()


def score(a, sid, year):
    return next(s for s in a["scores"] if s["id"] == sid)["results"][str(year)]


def formula(a, fid, year):
    return next(m for m in a["metrics"] if m["id"] == fid)["results"][str(year)]


# ------------------------------------------------------------------ scores in the analysis
def test_analysis_returns_all_six_scores_with_zeta_values():
    c = client()
    a = analysis(c, zeta_company(c))
    assert [s["id"] for s in a["scores"]] == ["ALTMAN_Z2", "ALTMAN_Z", "PIOTROSKI_F", "BENEISH_M", "DUPONT_3", "DUPONT_5"]
    z2 = score(a, "ALTMAN_Z2", 2025)
    expected = 6.56 * (250 / 1500) + 3.26 * (480 / 1500) + 6.72 * (196 / 1500) + 1.05 * (680 / 820)
    assert z2["status"] == "ok" and abs(float(z2["value"]) - expected) < 1e-8 and z2["zone"]["name"] == "Safe zone"
    assert score(a, "PIOTROSKI_F", 2025)["display"] == "4 of 9"
    assert score(a, "ALTMAN_Z", 2025)["reason_code"] == "VARIANT_NOT_APPLICABLE"
    assert abs(float(score(a, "DUPONT_5", 2025)["value"]) - 17.5) < 1e-8
    assert score(a, "DUPONT_5", 2025)["reconciliation"]["residual"] == "0"


def test_new_ratios_appear_through_the_api_in_their_own_categories():
    c = client()
    a = analysis(c, zeta_company(c))
    assert formula(a, "F8", 2025)["category"] == "earnings_quality" and formula(a, "F77", 2025)["category"] == "shareholder"
    assert abs(float(formula(a, "F77", 2025)["value"]) - 25.0) < 1e-8
    assert abs(float(formula(a, "F19", 2025)["value"]) - 32.2 / 220 * 100) < 1e-8
    assert "F10" not in [m["id"] for m in a["metrics"]]


def test_altman_needs_the_profile_classification_and_says_so():
    c = client()
    cid = make_company(c, name="Unclassified Co")
    for y in (2022, 2023, 2024, 2025):
        c.post(f"/api/companies/{cid}/datasets", json=zeta_payload(y))
    r = score(analysis(c, cid), "ALTMAN_Z2", 2025)
    assert r["status"] == "na" and r["reason_code"] == "NOT_CLASSIFIED" and "never inferred" in r["reason"]


def test_listed_manufacturer_gets_the_original_z_from_entered_market_cap():
    c = client()
    cid = zeta_company(c, years=(2024, 2025))
    c.put(f"/api/companies/{cid}", json=company_body(name="Zeta (Fictional)", manufacturer_flag="manufacturer", listing_status="listed"))
    m = c.post(f"/api/companies/{cid}/market", json={"as_of": "2025-06-30", "currency": "INR", "market_cap": "1800",
                                                      "market_cap_unit": "absolute", "source": "Fictional exchange close"})
    assert m.status_code == 201, m.text
    a = analysis(c, cid)
    z = score(a, "ALTMAN_Z", 2025)
    expected = 1.2 * (250 / 1500) + 1.4 * (480 / 1500) + 3.3 * (196 / 1500) + 0.6 * (1800 / 820) + (1400 / 1500)
    assert z["status"] == "ok" and abs(float(z["value"]) - expected) < 1e-8
    assert score(a, "ALTMAN_Z2", 2025)["reason_code"] == "VARIANT_NOT_APPLICABLE"
    assert score(a, "ALTMAN_Z", 2024)["reason_code"] == "MARKET_YEAR"


@pytest.mark.parametrize("industry_class", ["bank", "nbfc", "insurance"])
def test_financial_companies_get_scores_withheld_through_the_api(industry_class):
    c = client()
    cid = zeta_company(c, industry_class=industry_class)
    a = analysis(c, cid)
    assert a["industry_warning"]
    for s in a["scores"]:
        assert all(r["status"] == "na" and r["withheld"] for r in s["results"].values())


def test_beneish_shows_no_cutoff_until_the_owner_sets_one(monkeypatch):
    c = client()
    cid = zeta_company(c)
    assert score(analysis(c, cid), "BENEISH_M", 2025)["cutoff"] is None
    monkeypatch.setattr(settings, "beneish_cutoff", Decimal("-1.78"))
    r = score(analysis(c, cid), "BENEISH_M", 2025)
    assert r["cutoff"]["value"] == "-1.78" and r["cutoff"]["relation"] in ("above", "not above")


def test_restatement_changes_latest_view_scores_but_not_the_original_view_and_change_report_lists_them():
    c = client()
    cid = zeta_company(c, years=(2024,))
    first = c.post(f"/api/companies/{cid}/datasets", json=zeta_payload(2025)).json()["version_id"]
    c.post(f"/api/companies/{cid}/datasets", json=zeta_payload(2023))
    restated = zeta_payload(2025, net_income=150, net_income_parent=150, pbt=200, tax_expense=50)
    restated["base_version_id"] = first
    restated["meta"].update(data_nature="restated", change_note="Restated in FY2026 filing", source_ref="FY2026 AR",
                            filing_date="2026-05-30", filing_vintage=2026)
    r = c.post(f"/api/companies/{cid}/datasets", json=restated)
    assert r.status_code == 201, r.text
    latest = score(analysis(c, cid, view="latest"), "DUPONT_3", 2025)
    original = score(analysis(c, cid, view="original"), "DUPONT_3", 2025)
    assert abs(float(original["value"]) - 17.5) < 1e-8
    assert abs(float(latest["value"]) - 150 / 640 * 100) < 1e-8
    history = c.get(f"/api/companies/{cid}/history").json()
    keys = {x["key"] for x in history[0]["output_changes"]}
    assert {"DUPONT_3|2025", "DUPONT_5|2025", "PIOTROSKI_F|2025"} <= keys
    change = next(x for x in history[0]["output_changes"] if x["key"] == "DUPONT_3|2025")
    assert change["name"] == "DuPont analysis, three-factor"


def test_scores_never_mix_bases():
    c = client()
    cid = zeta_company(c)
    solo = analysis(c, cid, basis="standalone")
    assert solo["years"] == []
    assert all(r["status"] == "na" for s in solo["scores"] for r in s["results"].values()) or all(not s["results"] for s in solo["scores"])


# ------------------------------------------------------------------ settings D7 / D8
def test_company_settings_defaults_roundtrip_and_audit():
    c = client()
    cid = make_company(c)
    co = c.get(f"/api/companies/{cid}").json()
    assert (co["incremental_roic_years"], co["incremental_roic_min_base_pct"], co["roic_loss_treatment"]) == (3, None, "na")
    r = c.put(f"/api/companies/{cid}", json=company_body(incremental_roic_years=5, incremental_roic_min_base_pct="25",
                                                         roic_loss_treatment="no_tax"))
    assert r.status_code == 200
    co = r.json()
    assert (co["incremental_roic_years"], co["incremental_roic_min_base_pct"], co["roic_loss_treatment"]) == (5, "25", "no_tax")
    with SessionLocal() as db:
        entry = db.scalars(select(AuditLog).where(AuditLog.action == "company_updated").order_by(AuditLog.id.desc())).first()
        fields = {d["field"] for d in json.loads(entry.changes)} if isinstance(entry.changes, str) else {d["field"] for d in entry.changes}
        assert {"incremental_roic_years", "incremental_roic_min_base_pct", "roic_loss_treatment"} <= fields


@pytest.mark.parametrize("bad", [{"incremental_roic_years": 0}, {"incremental_roic_years": 11}, {"incremental_roic_years": 2.5},
                                 {"roic_loss_treatment": "statutory_rate"}, {"incremental_roic_min_base_pct": "-5"},
                                 {"incremental_roic_min_base_pct": "abc"}, {"incremental_roic_min_base_pct": "2000"}])
def test_invalid_settings_are_rejected(bad):
    c = client()
    assert c.post("/api/companies", json=company_body(**bad)).status_code == 422


def test_window_setting_changes_f19_and_snapshots_the_change():
    c = client()
    cid = zeta_company(c)
    f3 = float(formula(analysis(c, cid), "F19", 2025)["value"])
    assert abs(f3 - 32.2 / 220 * 100) < 1e-8
    c.put(f"/api/companies/{cid}", json=company_body(name="Zeta (Fictional)", manufacturer_flag="non_manufacturer",
                                                     listing_status="listed", incremental_roic_years=1))
    f1 = float(formula(analysis(c, cid), "F19", 2025)["value"])
    assert abs(f1 - (196 * 0.7 - 140) / 110 * 100) < 1e-8
    with SessionLocal() as db:
        snap = db.scalars(select(AnalysisSnapshot).order_by(AnalysisSnapshot.id.desc())).first()
        assert "incremental_roic_years" in snap.trigger
        assert "F19|2025" in snap.outputs and "DUPONT_3|2025" in snap.outputs and "PIOTROSKI_F|2025" in snap.outputs


def test_roic_loss_setting_through_the_api():
    c = client()
    cid = zeta_company(c, years=(2024,))
    c.post(f"/api/companies/{cid}/datasets", json=zeta_payload(2025, pbt=-10, tax_expense=0, net_income=-10, net_income_parent=-10,
                                                                 retained_earnings=480, ebit=196, interest_expense=206))
    na = formula(analysis(c, cid), "F18", 2025)
    assert na["status"] == "na" and na["reason_code"] == "NON_POSITIVE_PBT"
    c.put(f"/api/companies/{cid}", json=company_body(name="Zeta (Fictional)", manufacturer_flag="non_manufacturer",
                                                     listing_status="listed", roic_loss_treatment="no_tax"))
    ok = formula(analysis(c, cid), "F18", 2025)
    assert ok["status"] == "ok" and any("no tax applied" in w for w in ok["warnings"])


# ------------------------------------------------------------------ report
def test_pdf_contains_scores_dupont_and_no_composite():
    c = client()
    cid = zeta_company(c)
    r = c.get(f"/api/companies/{cid}/report.pdf")
    assert r.status_code == 200 and r.content.startswith(b"%PDF")
    text = pdf_text(r.content)
    for needle in ("Distress and earnings-quality scores", "Altman Z''-Score", "Safe zone", "Piotroski F-Score", "4 of 9",
                   "Beneish M-Score", "DuPont decomposition", "Residual: 0", "What moved:", "Sloan Accruals Ratio",
                   "Dividend Payout Ratio", "Incremental ROIC"):
        assert needle in text, needle
    assert "composite" not in text.lower().replace("no composite or blended", "")


def test_json_report_lists_limitations_for_scores():
    c = client()
    a = analysis(c, zeta_company(c))
    joined = " ".join(a["methodology_limitations"])
    assert "Altman, Piotroski and Beneish" in joined and "composite or blended" in joined


# ------------------------------------------------------------------ migration 0004
def test_upgrade_from_0003_gives_existing_companies_the_v1_behaviour():
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    Base.metadata.drop_all(engine)
    with engine.begin() as cn:
        cn.exec_driver_sql("DROP TABLE IF EXISTS alembic_version")
    command.upgrade(cfg, "0003")
    with engine.begin() as cn:
        cn.exec_driver_sql("INSERT INTO companies (id,name,industry,sector,industry_class,country,currency,fye_month,fye_day,"
                           "ticker,description,reporting_basis,eps_basis,ni_ocf_years,is_sample,created_at,updated_at,sub_industry,"
                           "exchange,listing_status,manufacturer_flag,segment_mix,sector_notes) VALUES "
                           "(1,'Old Co','I','S','non_financial','India','INR',3,31,'T','d','consolidated','diluted',2,0,"
                           "'2026-01-01 10:00:00.000000','2026-01-01 10:00:00.000000','','','','','[]','')")
    command.upgrade(cfg, "head")
    with SessionLocal() as db:
        co = db.scalar(select(Company))
        assert (co.incremental_roic_years, co.incremental_roic_min_base_pct, co.roic_loss_treatment) == (3, None, "na")
    command.downgrade(cfg, "0003")
    with engine.begin() as cn:
        cols = {r[1] for r in cn.exec_driver_sql("PRAGMA table_info(companies)")}
    assert not {"incremental_roic_years", "roic_loss_treatment", "incremental_roic_min_base_pct"} & cols
    command.upgrade(cfg, "head")
