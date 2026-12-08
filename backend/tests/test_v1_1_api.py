"""V1.1 through the API: confirmation of 'no preference capital', classification, report privacy, migration."""
import shutil
import subprocess
import tempfile
from decimal import Decimal

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import select

# test_api first: it points the application at a temporary database before any app module is imported.
# It also provides the shared fixtures: a freshly migrated database and signed-in clients.
from test_api import PASSWORD, client, company_body, database, dataset, make_company, result  # noqa: F401,E402
from app.config import BACKEND_DIR  # noqa: E402
from app.db import Base, SessionLocal, engine  # noqa: E402
from app.models import Company, FieldConfirmation  # noqa: E402
from app.services.integrity_check import verify  # noqa: E402

CRORE = 10**7


def ev_dataset(year=2025, **extra):
    d = dataset(year, {"revenue": "1000", "cogs": "600", "ebit": "150", "da": "50", "net_income": "100",
                       "cash": "100", "st_borrowings": "50", "lt_borrowings": "200", "current_lt_debt": "25",
                       "current_assets": "500", "current_liabilities": "250", "total_assets": "1000", **extra})
    d["values"]["minority_interest"] = {"status": "not_applicable", "amount": None}
    return d


def setup_ev(c, **extra):
    cid = make_company(c)
    assert c.post(f"/api/companies/{cid}/datasets", json=ev_dataset(**extra)).status_code == 201
    r = c.post(f"/api/companies/{cid}/market", json={
        "as_of": "2025-06-30", "currency": "INR", "market_cap": "2000", "market_cap_unit": "crores",
        "source": "Fictional exchange close"})
    assert r.status_code == 201, r.text
    return cid


def period_id(c, cid):
    return c.get(f"/api/companies/{cid}/periods").json()[0]["id"]


def valuation(c, cid, fid):
    a = c.get(f"/api/companies/{cid}/analysis").json()
    return next(r for r in a["valuation"] if r["formula_id"] == fid)


def pdf_text(content: bytes) -> str:
    if not shutil.which("pdftotext"):
        pytest.skip("pdftotext is not installed")
    with tempfile.NamedTemporaryFile(suffix=".pdf") as f:
        f.write(content)
        f.flush()
        return subprocess.run(["pdftotext", "-layout", f.name, "-"], capture_output=True, text=True, check=True).stdout


# ------------------------------------------------------------------ 1.1.3 preference capital confirmation
def test_ev_is_na_until_confirmed_then_computes_with_the_confirmation_in_the_trace():
    c = client()
    cid = setup_ev(c)
    for fid in ("F50", "F51"):
        r = valuation(c, cid, fid)
        assert r["status"] == "na" and "Preference Share Capital" in r["reason"]
    pid = period_id(c, cid)

    r = c.post(f"/api/periods/{pid}/confirm-no-preference-capital", json={"confirmed": True, "note": "Per note 14"})
    assert r.status_code == 200, r.text
    assert r.json()["new_version"] is True and r.json()["version_no"] == 2 and r.json()["confirmed_by"] == "analyst@test.local"

    ev = valuation(c, cid, "F50")
    # 2000 + (50 + 200 + 25) + 0 + 0 - 100 = 2175 crores
    assert ev["status"] == "ok" and Decimal(ev["value"]) == 2175 * CRORE
    assert valuation(c, cid, "F51")["status"] == "ok"              # EBITDA 150 + 50 = 200 -> 2175 / 200 = 10.875
    assert Decimal(valuation(c, cid, "F51")["value"]) == Decimal("10.875")
    pref = next(i for i in ev["inputs"] if i["key"] == "preference_capital")
    assert pref["status"] == "value" and Decimal(pref["value"]) == 0
    assert pref["confirmation"]["kind"] == "none_issued"
    assert pref["confirmation"]["confirmed_by"] == "analyst@test.local" and pref["confirmation"]["confirmed_at"].endswith("Z")
    assert any("confirmed by analyst@test.local" in a for a in ev["assumptions"])


def test_confirmation_is_audited_snapshotted_and_keeps_the_chain_valid():
    c = client()
    cid = setup_ev(c)
    c.post(f"/api/periods/{period_id(c, cid)}/confirm-no-preference-capital", json={"confirmed": True})
    rows = client("admin").get("/api/audit", params={"action": "preference_capital_confirmed"}).json()
    assert len(rows) == 1 and rows[0]["user"] == "analyst@test.local" and rows[0]["role"] == "analyst"
    assert "none issued, confirmed by user" in rows[0]["detail"]
    assert rows[0]["changes"] == [{"field": "preference_capital", "old": "missing",
                                   "new": "0 (none issued, confirmed by user)"}]
    history = c.get(f"/api/companies/{cid}/history").json()
    assert any("Preference share capital confirmed as none" in h["trigger"] for h in history)
    with SessionLocal() as db:
        conf = db.scalar(select(FieldConfirmation))
        assert conf.field_key == "preference_capital" and conf.confirmed_by == "analyst@test.local"
        r = verify(db)
        assert r["ok"], r["problems"]


def test_confirmation_requires_an_explicit_true_and_the_analyst_role():
    c = client()
    cid = setup_ev(c)
    pid = period_id(c, cid)
    assert c.post(f"/api/periods/{pid}/confirm-no-preference-capital", json={"confirmed": False}).status_code == 422
    assert c.post(f"/api/periods/{pid}/confirm-no-preference-capital", json={}).status_code == 422
    assert client("viewer").post(f"/api/periods/{pid}/confirm-no-preference-capital",
                                 json={"confirmed": True}).status_code == 403
    # nothing was recorded by the failed attempts
    assert valuation(c, cid, "F50")["status"] == "na"
    with SessionLocal() as db:
        assert db.scalar(select(FieldConfirmation)) is None


def test_confirmation_cannot_override_a_recorded_amount_and_cannot_repeat():
    c = client()
    cid = setup_ev(c, preference_capital="40")
    pid = period_id(c, cid)
    r = c.post(f"/api/periods/{pid}/confirm-no-preference-capital", json={"confirmed": True})
    assert r.status_code == 409 and "already recorded" in r.json()["detail"]
    # a different company: confirm once, then a second time is refused
    c2 = client()
    cid2 = make_company(c2, name="Second Co (Fictional)")
    c2.post(f"/api/companies/{cid2}/datasets", json=ev_dataset())
    pid2 = c2.get(f"/api/companies/{cid2}/periods").json()[0]["id"]
    assert c2.post(f"/api/periods/{pid2}/confirm-no-preference-capital", json={"confirmed": True}).status_code == 200
    again = c2.post(f"/api/periods/{pid2}/confirm-no-preference-capital", json={"confirmed": True})
    assert again.status_code == 409 and "already confirmed" in again.json()["detail"]


def test_an_already_reported_zero_gets_the_confirmation_without_a_new_version():
    c = client()
    cid = setup_ev(c, preference_capital="0")
    pid = period_id(c, cid)
    r = c.post(f"/api/periods/{pid}/confirm-no-preference-capital", json={"confirmed": True})
    assert r.status_code == 200 and r.json()["new_version"] is False and r.json()["version_no"] == 1
    assert len(c.get(f"/api/companies/{cid}/periods").json()[0]["versions"]) == 1
    pref = next(i for i in valuation(c, cid, "F50")["inputs"] if i["key"] == "preference_capital")
    assert pref["confirmation"]["confirmed_by"] == "analyst@test.local"


def test_not_applicable_is_replaced_only_by_an_explicit_confirmation():
    c = client()
    cid = make_company(c)
    d = ev_dataset()
    d["values"]["preference_capital"] = {"status": "not_applicable", "amount": None}
    c.post(f"/api/companies/{cid}/datasets", json=d)
    c.post(f"/api/companies/{cid}/market", json={"as_of": "2025-06-30", "currency": "INR", "market_cap": "2000",
                                                 "market_cap_unit": "crores", "source": "x"})
    before = valuation(c, cid, "F50")
    assert "confirmation" not in next(i for i in before["inputs"] if i["key"] == "preference_capital")
    c.post(f"/api/periods/{period_id(c, cid)}/confirm-no-preference-capital", json={"confirmed": True})
    after = valuation(c, cid, "F50")
    pref = next(i for i in after["inputs"] if i["key"] == "preference_capital")
    assert pref["status"] == "value" and "confirmation" in pref


def test_confirmation_follows_an_unchanged_value_and_is_dropped_when_the_value_changes():
    c = client()
    cid = setup_ev(c)
    pid = period_id(c, cid)
    c.post(f"/api/periods/{pid}/confirm-no-preference-capital", json={"confirmed": True})
    v = c.get(f"/api/companies/{cid}/periods").json()[0]["versions"][-1]
    assert v["confirmations"]["preference_capital"]["kind"] == "none_issued"
    # a later edit that leaves preference capital at the confirmed zero keeps the confirmation
    same = ev_dataset(preference_capital="0")
    same["meta"].update(change_note="Corrected revenue", unit="crores")
    same["values"]["revenue"]["amount"] = "1010"
    same["values"]["minority_interest"] = {"status": "not_applicable", "amount": None}
    same["base_version_id"] = v["id"]
    assert c.post(f"/api/companies/{cid}/datasets", json=same).status_code == 201
    v3 = c.get(f"/api/companies/{cid}/periods").json()[0]["versions"][-1]
    assert v3["version_no"] == 3 and "preference_capital" in v3["confirmations"]
    # a later edit that changes the figure does not
    changed = ev_dataset(preference_capital="5")
    changed["meta"].update(change_note="Preference shares found in note 9")
    changed["values"]["minority_interest"] = {"status": "not_applicable", "amount": None}
    changed["base_version_id"] = v3["id"]
    assert c.post(f"/api/companies/{cid}/datasets", json=changed).status_code == 201
    v4 = c.get(f"/api/companies/{cid}/periods").json()[0]["versions"][-1]
    assert v4["version_no"] == 4 and v4["confirmations"] == {}


# ------------------------------------------------------------------ 1.1.5 debt-like items through the API
def test_debt_like_items_flow_through_entry_import_and_the_analysis_payload():
    c = client()
    cid = make_company(c)
    lines = {"current_liabilities": "330", "trade_payables": "120", "st_borrowings": "70", "current_lt_debt": "30",
             "current_lease_liabilities": "20", "customer_advances": "25", "deposit_schemes_current": "30",
             "gold_on_lease": "15", "other_financial_liabilities_current": "10", "current_provisions": "5",
             "other_current_liabilities_other": "5", "lt_borrowings": "250", "total_assets": "1400"}
    assert c.post(f"/api/companies/{cid}/datasets", json=dataset(2025, lines)).status_code == 201
    a = c.get(f"/api/companies/{cid}/analysis").json()
    rec = a["disclosures"]["current_liabilities"][0]
    assert rec["state"] == "reconciled" and Decimal(rec["remainder"]) == 0
    assert Decimal(result(a, "D07", 2025)["value"]) == 350 * CRORE            # 70 + 250 + 30
    assert {s["key"] for s in a["statements"]} >= {"customer_advances", "gold_on_lease", "current_provisions"}
    # the CSV template and the import mapping know the new columns
    assert "customer_advances" in c.get("/api/import/template.csv").text
    assert "deposit_schemes_noncurrent" in {t["key"] for t in c.get("/api/import/targets").json()}


# ------------------------------------------------------------------ 1.1.6 classification
CLASSIFIED = dict(sub_industry="Jewellery and watches retail", exchange="NSE", listing_status="listed",
                  manufacturer_flag="non_manufacturer", ticker="FICT",
                  description="Fictional jewellery retailer",
                  segment_mix=[{"name": "Jewellery", "share_percent": "88"}, {"name": "Watches and eyecare", "share_percent": "9.5"}])


def test_classification_is_saved_returned_and_audited_on_change():
    c = client()
    cid = make_company(c, **CLASSIFIED)
    got = c.get(f"/api/companies/{cid}").json()
    for k, v in CLASSIFIED.items():
        assert got[k] == v
    assert got["sub_industry_unlisted"] is False
    c.put(f"/api/companies/{cid}", json=company_body(**{**CLASSIFIED, "exchange": "BSE"}))
    rows = client("admin").get("/api/audit", params={"action": "company_updated"}).json()
    assert any(ch["field"] == "exchange" and ch["old"] == "NSE" and ch["new"] == "BSE"
               for r in rows for ch in (r["changes"] or []))


def test_classification_is_optional_and_defaults_to_not_stated():
    c = client()
    got = c.get(f"/api/companies/{make_company(c)}").json()
    assert (got["sub_industry"], got["exchange"], got["listing_status"], got["manufacturer_flag"], got["segment_mix"],
            got["sector_notes"]) == ("", "", "", "", [], "")


@pytest.mark.parametrize("field,value,fragment", [
    ("sub_industry", "Underwater basket weaving", "from the list"),
    ("listing_status", "maybe", "Listing status"),
    ("manufacturer_flag", "both", "manufacturer or non-manufacturer"),
    ("segment_mix", [{"name": "A", "share_percent": "70"}, {"name": "B", "share_percent": "40"}], "more than 100%"),
    ("segment_mix", [{"name": "A", "share_percent": "x"}], "must be a number"),
    ("sector_notes", "n" * 3001, "at most 3000"),
])
def test_invalid_classification_is_rejected_and_nothing_is_saved(field, value, fragment):
    c = client()
    r = c.post("/api/companies", json=company_body(**{field: value}))
    assert r.status_code == 422 and fragment in str(r.json()), r.text
    assert c.get("/api/companies").json()["companies"] == []


def test_classification_is_searchable_and_filterable():
    c = client()
    a = make_company(c, name="Aurum Fictional", **CLASSIFIED)
    b = make_company(c, name="Bolt Fictional", sub_industry="Steel", exchange="BSE", listing_status="unlisted",
                     manufacturer_flag="manufacturer", ticker="", description="Makes bars",
                     segment_mix=[{"name": "Long products", "share_percent": "100"}])
    names = lambda **q: [x["name"] for x in c.get("/api/companies", params=q).json()["companies"]]
    assert names(q="jewellery") == ["Aurum Fictional"]            # sub-industry and description
    assert names(q="eyecare") == ["Aurum Fictional"]              # segment name
    assert names(q="long products") == ["Bolt Fictional"]
    assert names(q="NSE") == ["Aurum Fictional"]                  # exchange
    assert names(sub_industry="Steel") == ["Bolt Fictional"]
    assert names(listing_status="listed") == ["Aurum Fictional"]
    assert names(manufacturer_flag="manufacturer") == ["Bolt Fictional"]
    assert names(exchange="BSE") == ["Bolt Fictional"]
    assert names(q="zzz") == []
    assert a != b
    assert "Jewellery and watches retail" in str(c.get("/api/classification").json())


def test_classification_search_treats_wildcards_literally():
    c = client()
    make_company(c, name="Percent Co", description="grows 100% yearly")
    make_company(c, name="Plain Co", description="grows steadily")
    names = [x["name"] for x in c.get("/api/companies", params={"q": "%"}).json()["companies"]]
    assert names == ["Percent Co"]


# ------------------------------------------------------------------ 1.1.7 / 1.1.8 report privacy and notes
def pdf_for(c, cid, **q):
    r = c.get(f"/api/companies/{cid}/report.pdf", params=q)
    assert r.status_code == 200 and r.content.startswith(b"%PDF")
    return pdf_text(r.content)


def test_pdf_has_no_email_by_default_and_prepared_by_only_when_given():
    c = client()
    cid = make_company(c)
    c.post(f"/api/companies/{cid}/datasets", json=dataset())
    default = pdf_for(c, cid)
    assert "analyst@test.local" not in default and "Prepared by" not in default and " by analyst" not in default
    named = pdf_for(c, cid, prepared_by="A. Analyst")
    assert "Prepared by A. Analyst" in named and "analyst@test.local" not in named


def test_pdf_prints_the_email_only_when_the_option_is_on():
    c = client()
    cid = make_company(c)
    c.post(f"/api/companies/{cid}/datasets", json=dataset())
    both = pdf_for(c, cid, prepared_by="A. Analyst", include_email="true")
    assert "A. Analyst / analyst@test.local" in both
    only_email = pdf_for(c, cid, include_email="true")
    assert "Prepared by analyst@test.local" in only_email


def test_export_is_audited_without_putting_the_email_in_the_pdf_flag():
    c = client()
    cid = make_company(c)
    c.post(f"/api/companies/{cid}/datasets", json=dataset())
    pdf_for(c, cid, include_email="true")
    rows = client("admin").get("/api/audit", params={"action": "report_exported"}).json()
    assert rows and "email printed" in rows[0]["detail"]


def test_prepared_by_is_cleaned_and_markup_is_escaped():
    c = client()
    cid = make_company(c)
    c.post(f"/api/companies/{cid}/datasets", json=dataset())
    text = pdf_for(c, cid, prepared_by="  <b>Evil</b>\n   & Co  ")
    assert "<b>Evil</b> & Co" in text.replace("\n", " ")


def test_sector_notes_and_classification_are_printed_in_the_report():
    c = client()
    cid = make_company(c, **CLASSIFIED, sector_notes="Gold funding is through gold-on-lease.\nDeposit schemes are customer funded.")
    c.post(f"/api/companies/{cid}/datasets", json=dataset())
    text = pdf_for(c, cid)
    section15 = text[text.index("15. Methodology limitations"):]
    assert "Sector caveat notes" in section15
    assert "Gold funding is through gold-on-lease." in section15 and "Deposit schemes are customer funded." in section15
    profile = text[text.index("1. Company profile"):text.index("2. Reporting basis")]
    for expected in ("Jewellery and watches retail", "Listed", "NSE", "FICT", "Non-manufacturer",
                     "Jewellery 88%", "Watches and eyecare 9.5%", "Fictional jewellery retailer"):
        assert expected in profile.replace("\n", " ")


def test_no_sector_notes_means_no_notes_heading():
    c = client()
    cid = make_company(c)
    c.post(f"/api/companies/{cid}/datasets", json=dataset())
    assert "Sector caveat notes" not in pdf_for(c, cid)


def test_pdf_shows_disclosure_lines_and_the_unclassified_remainder():
    c = client()
    cid = make_company(c)
    c.post(f"/api/companies/{cid}/datasets", json=dataset(2025, {
        "current_liabilities": "330", "trade_payables": "120", "st_borrowings": "70", "customer_advances": "25",
        "gold_on_lease": "15", "total_assets": "1400"}))
    text = " ".join(pdf_for(c, cid).split())
    assert "Debt-like and customer-funded items (not part of Total Debt)" in text
    assert "Customer Advances" in text and "Gold on Lease (outside borrowings)" in text
    assert "Current liabilities reconciliation" in text and "Unclassified remainder" in text
    # 330 - (120 + 70 + 25 + 15) = 100 crores, no part of it hidden
    assert "100.00" in text


def test_pdf_lists_each_unevaluated_rule_once():
    c = client()
    cid = make_company(c)
    for year in (2024, 2025):
        c.post(f"/api/companies/{cid}/datasets", json=dataset(year))
    text = " ".join(pdf_for(c, cid).split())
    block = text[text.index("Rules that could not be evaluated"):]
    assert block.count("R04-R11") <= 1


# ------------------------------------------------------------------ migration
def test_upgrade_from_0002_keeps_companies_and_gives_the_new_columns_empty_values():
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    Base.metadata.drop_all(engine)
    with engine.begin() as cn:
        cn.exec_driver_sql("DROP TABLE IF EXISTS alembic_version")
    command.upgrade(cfg, "0002")
    with engine.begin() as cn:
        cn.exec_driver_sql("INSERT INTO companies (id,name,industry,sector,industry_class,country,currency,fye_month,fye_day,"
                           "ticker,description,reporting_basis,eps_basis,ni_ocf_years,is_sample,created_at,updated_at) VALUES "
                           "(1,'Old Co','I','S','non_financial','India','INR',3,31,'T','Old description','consolidated',"
                           "'diluted',2,0,'2026-01-01 10:00:00.000000','2026-01-01 10:00:00.000000')")
    command.upgrade(cfg, "head")
    with SessionLocal() as db:
        co = db.scalar(select(Company))
        assert co.name == "Old Co" and co.description == "Old description" and co.ticker == "T"
        assert (co.sub_industry, co.exchange, co.listing_status, co.manufacturer_flag, co.sector_notes) == ("",) * 5
        assert co.segment_mix == []
        assert db.scalar(select(FieldConfirmation)) is None
    command.downgrade(cfg, "0002")
    with engine.begin() as cn:
        cols = {r[1] for r in cn.exec_driver_sql("PRAGMA table_info(companies)")}
        tables = {r[0] for r in cn.exec_driver_sql("SELECT name FROM sqlite_master WHERE type='table'")}
    assert "sub_industry" not in cols and "field_confirmations" not in tables
    command.upgrade(cfg, "head")

