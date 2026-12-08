"""End-to-end API tests against a freshly migrated temporary database."""
import csv
import io
import os
import tempfile

import pytest

_tmp = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp}/test.db"
os.environ["ALLOWED_HOSTS"] = "testserver"
os.environ["COOKIE_SECURE"] = "false"

from fastapi.testclient import TestClient  # noqa: E402
from openpyxl import Workbook  # noqa: E402
from sqlalchemy import select  # noqa: E402

from app import security  # noqa: E402
from app.cli import init_db  # noqa: E402
from app.db import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import AuditLog, User  # noqa: E402
from app.seed import seed  # noqa: E402

PASSWORD = "correct-horse-battery"
H = {"X-FinLens-Request": "1"}


@pytest.fixture(autouse=True)
def database():
    Base.metadata.drop_all(engine)
    with engine.begin() as c:
        c.exec_driver_sql("DROP TABLE IF EXISTS alembic_version")
    init_db()
    security._failures.clear()
    with SessionLocal() as db:
        for role in security.ROLES:
            db.add(User(email=f"{role}@test.local", name=role, role=role,
                        password_hash=security.hash_password(PASSWORD)))
        db.commit()


def client(role="analyst"):
    c = TestClient(app, headers=H)
    if role:
        assert c.post("/api/auth/login", json={"email": f"{role}@test.local", "password": PASSWORD}).status_code == 200
    return c


def company_body(**kw):
    return {"name": "Test Co (Fictional)", "industry": "Widgets", "sector": "Industrials",
            "industry_class": "non_financial", "country": "India", "currency": "INR", "fye_month": 3,
            "fye_day": 31, "reporting_basis": "consolidated", **kw}


def make_company(c, **kw):
    r = c.post("/api/companies", json=company_body(**kw))
    assert r.status_code == 201, r.text
    return r.json()["id"]


def dataset(year=2024, values=None, base=None, **meta):
    figures = {"revenue": "100", "cogs": "60", "net_income": "10", "current_assets": "50",
               "current_liabilities": "25", **(values or {})}
    return {"meta": {"fiscal_year": year, "basis": "consolidated", "currency": "INR", "unit": "crores",
                     "share_unit": "crores", "data_nature": "reported", "source_ref": "Fictional AR", **meta},
            "values": {k: {"status": "value", "amount": v} for k, v in figures.items() if v is not None},
            "base_version_id": base}


def result(analysis, fid, year):
    return next(m for m in analysis["metrics"] if m["id"] == fid)["results"][str(year)]


# ------------------------------------------------------------------ security
def test_every_api_route_requires_authentication():
    anonymous = client(None)
    checked = 0
    spec = app.openapi()
    for path, methods in spec["paths"].items():
        if not path.startswith("/api") or path in ("/api/auth/login", "/api/auth/logout"):
            continue
        concrete = path
        for name in ("company_id", "period_id", "entry_id", "batch_id", "user_id", "snapshot_id"):
            concrete = concrete.replace("{" + name + "}", "1")
        for method in methods:
            r = anonymous.request(method.upper(), concrete, json={} if method != "get" else None)
            assert r.status_code in (401, 422), f"{method} {path} -> {r.status_code}"
            if r.status_code == 422:        # body validation may run first; it must reveal no data
                assert "errors" in r.json()["detail"]
            checked += 1
    assert checked >= 28


def test_csrf_header_required():
    c = client()
    r = c.post("/api/companies", json=company_body(), headers={"X-FinLens-Request": ""})
    assert r.status_code == 403


def test_viewer_is_read_only_and_analyst_cannot_manage_users():
    a, v = client("analyst"), client("viewer")
    cid = make_company(a)
    assert v.get(f"/api/companies/{cid}").status_code == 200
    assert v.post("/api/companies", json=company_body(name="Other")).status_code == 403
    assert v.put(f"/api/companies/{cid}", json=company_body()).status_code == 403
    assert v.request("DELETE", f"/api/companies/{cid}", json={"confirm_name": "Test Co (Fictional)"}).status_code == 403
    assert v.post(f"/api/companies/{cid}/datasets", json=dataset()).status_code == 403
    assert a.get("/api/users").status_code == 403
    assert client("admin").get("/api/users").status_code == 200


def test_session_cookie_headers_and_logout():
    c = client(None)
    r = c.post("/api/auth/login", json={"email": "analyst@test.local", "password": PASSWORD})
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie and "password" not in r.text
    token = c.cookies.get("finlens_session")
    assert r.headers["content-security-policy"] and r.headers["cache-control"] == "no-store"
    c.post("/api/auth/logout")
    c.cookies.set("finlens_session", token)
    assert c.get("/api/auth/me").status_code == 401


def test_passwords_hashed_and_never_echoed():
    with SessionLocal() as db:
        assert all(u.password_hash.startswith("$argon2") for u in db.scalars(select(User)))
    r = client("admin").post("/api/users", json={"email": "x@y.zz", "name": "x", "role": "viewer", "password": "short"})
    assert r.status_code == 422 and "short" not in r.text.replace("too short", "")


def test_login_throttled():
    c = client(None)
    body = {"email": "analyst@test.local", "password": "wrong"}
    codes = [c.post("/api/auth/login", json=body).status_code for _ in range(6)]
    assert codes == [401] * 5 + [429]


def test_deactivated_user_loses_access_and_last_admin_protected():
    admin, a = client("admin"), client("analyst")
    users = {u["role"]: u["id"] for u in admin.get("/api/users").json()}
    assert admin.patch(f"/api/users/{users['analyst']}", json={"is_active": False}).status_code == 200
    assert a.get("/api/auth/me").status_code == 401
    assert admin.patch(f"/api/users/{users['admin']}", json={"role": "viewer"}).status_code == 409


def test_unknown_host_rejected():
    assert client(None).get("/api/auth/me", headers={"host": "evil.example"}).status_code == 400


# ------------------------------------------------------------------ companies
def test_company_crud_search_filter_delete():
    c = client()
    cid = make_company(c)
    make_company(c, name="Another 100%", sector="Materials", industry="Chemicals")
    assert c.post("/api/companies", json=company_body(name="test co (fictional)")).status_code == 409
    assert [x["name"] for x in c.get("/api/companies", params={"q": "test"}).json()["companies"]] == ["Test Co (Fictional)"]
    assert len(c.get("/api/companies", params={"q": "%"}).json()["companies"]) == 1
    assert len(c.get("/api/companies", params={"sector": "Materials"}).json()["companies"]) == 1
    assert c.put(f"/api/companies/{cid}", json=company_body(ticker="ZZ")).json()["ticker"] == "ZZ"
    assert c.post("/api/companies", json=company_body(name="Bad", fye_month=2, fye_day=31)).status_code == 422
    c.post(f"/api/companies/{cid}/datasets", json=dataset())
    boss = client("admin")
    assert boss.request("DELETE", f"/api/companies/{cid}", json={"confirm_name": "wrong"}).status_code == 400
    assert boss.request("DELETE", f"/api/companies/{cid}", json={"confirm_name": "Test Co (Fictional)"}).status_code == 200
    assert c.get(f"/api/companies/{cid}").status_code == 404          # hidden from ordinary users ...
    with engine.connect() as conn:                                      # ... but nothing was deleted
        for t in ("financial_periods", "dataset_versions", "line_values", "analysis_snapshots"):
            assert conn.exec_driver_sql(f"select count(*) from {t}").scalar() > 0
    with SessionLocal() as db:
        assert db.scalar(select(AuditLog).where(AuditLog.action == "company_archived"))


def test_viewing_analysis_does_not_mark_profile_edited():
    c = client()
    cid = make_company(c)
    before = c.get(f"/api/companies/{cid}").json()["updated_at"]
    import time
    time.sleep(1.1)
    c.get(f"/api/companies/{cid}/analysis")
    after = c.get(f"/api/companies/{cid}").json()
    assert after["updated_at"] == before and after["last_analysed_at"]


# ------------------------------------------------------------------ statements
def test_save_analyse_and_exact_decimal_storage():
    c = client()
    cid = make_company(c)
    assert c.post(f"/api/companies/{cid}/datasets", json=dataset(values={"cash": "0.100001"})).status_code == 201
    a = c.get(f"/api/companies/{cid}/analysis").json()
    assert result(a, "F3", 2024)["display"] == "2.00x" and result(a, "F11", 2024)["display"] == "40.00%"
    assert float(result(a, "D01", 2024)["value"]) == 100 * 10**7
    version = c.get(f"/api/companies/{cid}/periods").json()[0]["versions"][0]
    assert version["values"]["cash"]["amount"] == "0.100001" and version["period_end"] == "2024-03-31"
    assert version["entered_by"] == "analyst@test.local" and version["entered_at"]


def test_invalid_data_rejected_and_nothing_saved():
    c = client()
    cid = make_company(c)
    r = c.post(f"/api/companies/{cid}/datasets", json=dataset(values={"cogs": "-5"}))
    assert r.status_code == 422 and r.json()["detail"]["errors"][0]["field"] == "cogs"
    assert c.get(f"/api/companies/{cid}/periods").json() == []


def test_versions_restatement_original_view_and_change_report():
    c = client()
    cid = make_company(c)
    first = c.post(f"/api/companies/{cid}/datasets", json=dataset()).json()["version_id"]
    assert c.post(f"/api/companies/{cid}/datasets", json=dataset(change_note="x")).status_code == 409   # stale
    r = c.post(f"/api/companies/{cid}/datasets", json=dataset(base=first, data_nature="restated"))
    assert r.status_code == 422                                          # change note required
    r = c.post(f"/api/companies/{cid}/datasets", json=dataset(
        values={"revenue": "80"}, base=first, data_nature="restated", change_note="Restated in FY2025 filing",
        source_ref="FY2025 AR", filing_date="2025-05-30", filing_vintage=2025))
    assert r.status_code == 201, r.text
    versions = c.get(f"/api/companies/{cid}/periods").json()[0]["versions"]
    assert [v["values"]["revenue"]["amount"] for v in versions] == ["100", "80"]
    latest = c.get(f"/api/companies/{cid}/analysis").json()
    original = c.get(f"/api/companies/{cid}/analysis", params={"view": "original"}).json()
    assert result(latest, "F11", 2024)["display"] == "25.00%"
    assert result(original, "F11", 2024)["display"] == "40.00%"
    history = c.get(f"/api/companies/{cid}/history").json()
    change = next(x for x in history[0]["output_changes"] if x["key"] == "F11|2024")
    assert (change["before"], change["after"]) == ("40.00%", "25.00%")
    cause = next(x for x in history[0]["input_changes"] if x["item"] == "Revenue")
    assert (cause["before"], cause["after"]) == ("1000000000", "800000000") and cause["source_ref"] == "FY2025 AR"
    old = c.get(f"/api/companies/{cid}/history/{history[-1]['id']}").json()
    assert next(o for o in old["outputs"] if o["formula_id"] == "F11")["display"] == "40.00%"


def test_original_view_excludes_restated_only_year_with_notice():
    c = client()
    cid = make_company(c)
    c.post(f"/api/companies/{cid}/datasets", json=dataset(data_nature="restated"))
    a = c.get(f"/api/companies/{cid}/analysis", params={"view": "original"}).json()
    assert a["years"] == [] and a["notices"]


def test_basis_separation():
    c = client()
    cid = make_company(c)
    c.post(f"/api/companies/{cid}/datasets", json=dataset(2023))
    c.post(f"/api/companies/{cid}/datasets", json=dataset(2024, basis="standalone"))
    cons = c.get(f"/api/companies/{cid}/analysis", params={"basis": "consolidated"}).json()
    solo = c.get(f"/api/companies/{cid}/analysis", params={"basis": "standalone"}).json()
    assert cons["years"] == [2023] and solo["years"] == [2024]
    assert c.get(f"/api/companies/{cid}/compare", params={"a": 2023, "b": 2024}).status_code == 404


def test_archive_period_needs_confirmation():
    c = client()
    cid = make_company(c)
    c.post(f"/api/companies/{cid}/datasets", json=dataset())
    pid = c.get(f"/api/companies/{cid}/periods").json()[0]["id"]
    boss = client("admin")
    assert boss.request("DELETE", f"/api/periods/{pid}", json={"confirm": "no"}).status_code == 400
    assert boss.request("DELETE", f"/api/periods/{pid}", json={"confirm": "FY2024"}).status_code == 200
    assert "Archived" in c.get(f"/api/companies/{cid}/history").json()[0]["trigger"]


def test_market_data_and_valuation():
    c = client()
    cid = make_company(c)
    c.post(f"/api/companies/{cid}/datasets", json=dataset(values={"net_income_parent": "10"}))
    body = {"as_of": "2024-06-30", "currency": "INR", "market_cap": "200", "market_cap_unit": "crores",
            "source": "Fictional"}
    assert c.post(f"/api/companies/{cid}/market", json={**body, "expected_eps": "2"}).status_code == 422  # unlabelled
    assert c.post(f"/api/companies/{cid}/market", json=body).status_code == 201
    a = c.get(f"/api/companies/{cid}/analysis").json()
    assert next(v for v in a["valuation"] if v["formula_id"] == "F47")["display"] == "20.00x"


# ------------------------------------------------------------------ import
def upload(c, cid, rows, name="data.csv"):
    if name.endswith(".csv"):
        out = io.StringIO()
        csv.writer(out).writerows(rows)
        data = out.getvalue().encode()
    else:
        book = Workbook()
        for row in rows:
            book.active.append(row)
        buf = io.BytesIO()
        book.save(buf)
        data = buf.getvalue()
    return c.post(f"/api/companies/{cid}/imports", files={"file": (name, data)})


HEADER = ["fiscal_year", "basis", "currency", "unit", "share_unit", "data_nature", "source_ref", "revenue", "cogs"]
ROW = ["2023", "consolidated", "INR", "lakhs", "lakhs", "reported", "Fictional AR", "1,00,000", "NA"]


@pytest.mark.parametrize("name", ["data.csv", "data.xlsx"])
def test_import_preview_then_commit(name):
    c = client()
    cid = make_company(c)
    batch = upload(c, cid, [HEADER, ROW], name).json()
    preview = c.post(f"/api/imports/{batch['id']}/preview", json={"mapping": batch["mapping"]}).json()
    assert preview["can_commit"], preview
    assert c.get(f"/api/companies/{cid}/periods").json() == []          # preview saves nothing
    done = c.post(f"/api/imports/{batch['id']}/commit", json={"mapping": batch["mapping"], "token": preview["token"]})
    assert done.status_code == 200, done.text
    v = c.get(f"/api/companies/{cid}/periods").json()[0]["versions"][0]
    assert v["values"]["revenue"]["amount"] == "100000" and v["values"]["cogs"]["status"] == "not_applicable"
    assert v["entry_method"] == "import"
    again = c.post(f"/api/imports/{batch['id']}/commit", json={"mapping": batch["mapping"], "token": preview["token"]})
    assert again.status_code == 409


def test_unknown_column_is_never_silently_mapped():
    c = client()
    cid = make_company(c)
    batch = upload(c, cid, [HEADER + ["Turnover"], ROW + ["5"]]).json()
    assert batch["mapping"]["Turnover"] is None
    p = c.post(f"/api/imports/{batch['id']}/preview", json={"mapping": batch["mapping"]}).json()
    assert not p["can_commit"] and "Turnover" in p["mapping_errors"][0]
    ok = c.post(f"/api/imports/{batch['id']}/preview",
                json={"mapping": {**batch["mapping"], "Turnover": "__ignore__"}}).json()
    assert ok["can_commit"]
    dup = c.post(f"/api/imports/{batch['id']}/preview",
                 json={"mapping": {**batch["mapping"], "Turnover": "revenue"}}).json()
    assert dup["mapping_errors"]


def test_import_errors_are_per_row_and_atomic():
    c = client()
    cid = make_company(c)
    bad = ["2024", "consolidated", "INR", "lakhs", "lakhs", "reported", "AR", "abc", "-3"]
    batch = upload(c, cid, [HEADER, ROW, bad, ROW]).json()
    p = c.post(f"/api/imports/{batch['id']}/preview", json={"mapping": batch["mapping"]}).json()
    assert not p["can_commit"] and p["rows"][0]["errors"] == []
    assert {e["field"] for e in p["rows"][1]["errors"]} == {"revenue", "cogs"}
    assert "Duplicates row 2" in p["rows"][2]["errors"][0]["message"]
    r = c.post(f"/api/imports/{batch['id']}/commit", json={"mapping": batch["mapping"], "token": "x"})
    assert r.status_code == 422 and c.get(f"/api/companies/{cid}/periods").json() == []


def test_import_missing_unit_is_not_inferred():
    c = client()
    cid = make_company(c)
    row = list(ROW)
    row[3] = ""
    batch = upload(c, cid, [HEADER, row]).json()
    p = c.post(f"/api/imports/{batch['id']}/preview", json={"mapping": batch["mapping"]}).json()
    assert any(e["field"] == "unit" for e in p["rows"][0]["errors"])


def test_import_over_existing_needs_acknowledgement_and_fresh_preview():
    c = client()
    cid = make_company(c)
    c.post(f"/api/companies/{cid}/datasets", json=dataset(2023))
    batch = upload(c, cid, [HEADER, ROW]).json()
    m = batch["mapping"]
    p = c.post(f"/api/imports/{batch['id']}/preview", json={"mapping": m}).json()
    assert p["needs_acknowledgement"] and "net_income" in p["rows"][0]["lost_fields"]
    assert not p["can_commit"] and p["rows"][0]["errors"][0]["field"] == "change_note"
    note = {"mapping": m, "change_note": "Restated"}
    p = c.post(f"/api/imports/{batch['id']}/preview", json=note).json()
    assert p["needs_acknowledgement"] and p["can_commit"]
    assert c.post(f"/api/imports/{batch['id']}/commit", json={**note, "token": p["token"]}).status_code == 400
    latest = c.get(f"/api/companies/{cid}/periods").json()[0]["versions"][-1]["version_id"]
    c.post(f"/api/companies/{cid}/datasets", json=dataset(2023, base=latest, change_note="meanwhile"))
    r = c.post(f"/api/imports/{batch['id']}/commit",
               json={**note, "token": p["token"], "acknowledge_replacements": True})
    assert r.status_code == 409


@pytest.mark.parametrize("name,data,code", [
    ("a.exe", b"x", 415), ("a.xlsx", b"not a zip", 422), ("a.csv", b"\xff\xfe\x00", 422), ("a.csv", b"", 422),
    ("a.csv", b"a,a\n1,2\n", 422), ("a.csv", b"x" * (2 * 1024 * 1024 + 10), 413)])
def test_unsafe_uploads_rejected(name, data, code):
    c = client()
    cid = make_company(c)
    assert c.post(f"/api/companies/{cid}/imports", files={"file": (name, data)}).status_code == code


def test_xlsx_formulas_rejected():
    c = client()
    cid = make_company(c)
    r = upload(c, cid, [HEADER, ROW[:-1] + ["=1+1"]], "f.xlsx")
    assert r.status_code == 422 and "formula" in r.json()["detail"]


def test_template_and_example_file():
    c = client()
    cid = make_company(c)
    template = c.get("/api/import/template.csv")
    assert template.text.startswith("fiscal_year,")
    from app.config import BACKEND_DIR
    data = (BACKEND_DIR.parent / "sample_data" / "fictional_import_example.csv").read_bytes()
    batch = c.post(f"/api/companies/{cid}/imports", files={"file": ("e.csv", data)}).json()
    assert all(batch["mapping"].values())
    p = c.post(f"/api/imports/{batch['id']}/preview", json={"mapping": batch["mapping"]}).json()
    assert p["can_commit"] and len(p["rows"]) == 5, p


# ------------------------------------------------------------------ the eight synthetic companies
def test_sample_companies_behave_as_designed():
    with SessionLocal() as db:
        assert len(seed(db)) == 8 and seed(db) == []
    c = client()
    ids = {x["name"].split()[0]: x["id"] for x in c.get("/api/companies").json()["companies"]}
    a = {k: c.get(f"/api/companies/{v}/analysis").json() for k, v in ids.items()}
    rules = lambda k: {w["rule_id"] for w in a[k]["risks"]}
    # profitable: (245+176+150+58) / (35+25+140+12+80) = 629 / 292
    assert result(a["Aranya"], "F3", 2026)["display"] == "2.15x" and not rules("Aranya") & {"R01", "R02", "R03"}
    # loss-making: 720 - 575 - 195 - 40 = -90 EBIT
    assert float(result(a["Boreal"], "D03", 2026)["value"]) == -90 * 10**5
    assert next(g for g in a["Boreal"]["growth"] if g["formula_id"] == "F41")["display"] == "N/M"
    assert a["Boreal"]["valuation"][0]["display"] == "N/A"
    # leveraged: debt (650+1900+260)=2810
    assert float(result(a["Citadel"], "D07", 2026)["value"]) == 2810 * 10**7 and "R05" in rules("Citadel")
    assert "R01" in rules("Deltaway") and result(a["Deltaway"], "F63", 2026)["display"] == "-9.57%"   # -110/1150
    assert "R03" in rules("Emberline") and result(a["Emberline"], "F16", 2025)["display"] == "N/M"
    assert result(a["Emberline"], "F22", 2025)["display"] == "N/M"
    f = a["Fathom"]
    assert result(f, "F31", 2022)["status"] == "na" and result(f, "F25", 2025)["status"] == "na"
    assert result(f, "D09", 2026)["status"] == "na" and result(f, "F69", 2025)["estimated"]
    assert any("cash flow" in x for x in result(f, "F13", 2023)["assumptions"])
    g = a["Gingko"]
    assert g["years"] == [2026] and result(g, "F15", 2026)["status"] == "na"
    assert all(x["status"] == "na" for x in g["growth"])
    h = c.get(f"/api/companies/{ids['Harbor']}/analysis", params={"view": "original"}).json()
    assert float(result(h, "D01", 2025)["value"]) == 770 * 10**7
    assert float(result(a["Harbor"], "D01", 2025)["value"]) == 748 * 10**7
    for k, cid in ids.items():
        pdf = c.get(f"/api/companies/{cid}/report.pdf")
        assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF"), k
    dash = c.get("/api/dashboard").json()
    assert dash["company_count"] == 8 and dash["recently_analysed"] and dash["recently_updated"] and dash["activity"]


def test_pdf_escapes_markup_in_user_text():
    c = client()
    cid = make_company(c, name="<b>Odd & Co", description="</para><img src='/etc/passwd'/>")
    c.post(f"/api/companies/{cid}/datasets", json=dataset(source_ref="<font size=99>"))
    assert c.get(f"/api/companies/{cid}/report.pdf").status_code == 200


def test_analysis_parameter_validation():
    c = client()
    cid = make_company(c)
    assert c.get(f"/api/companies/{cid}/analysis", params={"basis": "mixed"}).status_code == 422
    assert c.get(f"/api/companies/{cid}/analysis").json()["years"] == []
    assert c.get(f"/api/companies/{cid}/report.pdf").status_code == 200


def test_formula_version_change_creates_new_snapshot_and_keeps_old():
    from finlens_engine.formulas import REGISTRY
    c = client()
    cid = make_company(c)
    c.post(f"/api/companies/{cid}/datasets", json=dataset())
    original = REGISTRY["F3"]
    try:
        import dataclasses
        REGISTRY["F3"] = dataclasses.replace(original, version="9.9")
        c.get(f"/api/companies/{cid}/analysis")
        history = c.get(f"/api/companies/{cid}/history").json()
        assert history[0]["trigger"] == "Formula definitions changed" and len(history) == 2
        changed = next(x for x in history[0]["output_changes"] if x["key"] == "F3|2024")
        assert (changed["formula_version_before"], changed["formula_version_after"]) == ("1.0", "9.9")
    finally:
        REGISTRY["F3"] = original


# ------------------------------------------------------------------ regressions found in independent review
def preview_of(c, batch, **kw):
    return c.post(f"/api/imports/{batch['id']}/preview", json={"mapping": batch["mapping"], **kw}).json()


def test_update_never_silently_resets_declarations():
    c = client()
    cid = make_company(c)
    c.post(f"/api/companies/{cid}/datasets", json=dataset(2023, debt_presentation="current_in_long_term"))
    batch = upload(c, cid, [HEADER, ROW]).json()
    p = preview_of(c, batch, change_note="x")
    assert not p["can_commit"] and any(e["field"] == "debt_presentation" for e in p["rows"][0]["errors"])


@pytest.mark.parametrize("row", [ROW[:-2] + ["1", "500", ""], ROW[:-1]])
def test_misaligned_csv_row_rejected(row):
    c = client()
    cid = make_company(c)
    p = preview_of(c, upload(c, cid, [HEADER, row]).json())
    assert not p["can_commit"] and any(e["field"] == "row" for e in p["rows"][0]["errors"])


@pytest.mark.parametrize("amount", [0.0000004, 100.12345678])
def test_xlsx_precision_is_never_silently_rounded(amount):
    c = client()
    cid = make_company(c)
    p = preview_of(c, upload(c, cid, [HEADER, ROW[:-2] + [amount, 1]], "p.xlsx").json())
    assert not p["can_commit"]


def test_xlsx_float_noise_is_tolerated():
    c = client()
    cid = make_company(c)
    p = preview_of(c, upload(c, cid, [HEADER, ROW[:-2] + [0.1 + 0.2, 1]], "p.xlsx").json())
    assert p["can_commit"] and p["rows"][0]["values"]["revenue"]["amount"] == "0.3"


def test_xlsx_with_stale_dimension_tag_keeps_all_rows():
    import re
    import zipfile
    c = client()
    cid = make_company(c)
    book = Workbook()
    for row in (HEADER, ROW, ["2024"] + ROW[1:]):
        book.active.append(row)
    source, target = io.BytesIO(), io.BytesIO()
    book.save(source)
    with zipfile.ZipFile(source) as a, zipfile.ZipFile(target, "w") as b:
        for item in a.infolist():
            data = a.read(item)
            if item.filename.endswith("sheet1.xml"):
                data = re.sub(rb'<dimension ref="[^"]*"', b'<dimension ref="A1:I2"', data)
            b.writestr(item, data)
    r = c.post(f"/api/companies/{cid}/imports", files={"file": ("d.xlsx", target.getvalue())})
    assert r.json()["row_count"] == 2


def test_latest_currency_follows_year_not_alphabet():
    c = client()
    cid = make_company(c)
    c.post(f"/api/companies/{cid}/datasets", json=dataset(2023, currency="USD"))
    c.post(f"/api/companies/{cid}/datasets", json=dataset(2024, currency="INR"))
    assert c.get(f"/api/companies/{cid}/analysis").json()["currencies"] == ["USD", "INR"]


def test_deleted_market_data_stays_explainable():
    c = client()
    cid = make_company(c)
    c.post(f"/api/companies/{cid}/datasets", json=dataset(values={"parent_equity": "10"}))
    ids = [c.post(f"/api/companies/{cid}/market", json={"as_of": d, "currency": "INR", "market_cap": v,
                  "market_cap_unit": "crores", "source": "S" + v}).json()["id"]
           for d, v in (("2024-06-30", "100"), ("2025-06-30", "180"))]
    assert c.delete(f"/api/market/{ids[1]}").status_code == 200
    assert len(c.get(f"/api/companies/{cid}/market").json()) == 1
    assert c.get(f"/api/companies/{cid}/analysis", params={"market_id": ids[1]}).status_code == 404
    change = c.get(f"/api/companies/{cid}/history").json()[0]["input_changes"][0]
    assert "2025-06-30" in change["before"] and "180" in change["before"] and "since deleted" in change["before"]


@pytest.mark.parametrize("path", ["/api/auth/login", "/api/companies/1/imports"])
def test_chunked_oversize_body_rejected(path):
    def chunks():
        yield b'--b\r\nContent-Disposition: form-data; name="file"; filename="a.csv"\r\n\r\n'
        for _ in range(40):
            yield b"x" * 100_000
    kind = "application/json" if path.endswith("login") else "multipart/form-data; boundary=b"
    r = client(None).post(path, content=chunks(), headers={"content-type": kind})
    assert r.status_code == 413, r.text


def test_concurrent_demotion_keeps_an_admin():
    from concurrent.futures import ThreadPoolExecutor
    first = client("admin")
    other = first.post("/api/users", json={"email": "a2@test.local", "name": "a2", "role": "admin", "password": PASSWORD}).json()["id"]
    second = client(None)
    second.post("/api/auth/login", json={"email": "a2@test.local", "password": PASSWORD})
    mine = first.get("/api/auth/me").json()["id"]
    for _ in range(5):
        with ThreadPoolExecutor(2) as pool:
            list(pool.map(lambda x: x[0].patch(f"/api/users/{x[1]}", json={"role": "viewer"}),
                          [(first, other), (second, mine)]))
        with SessionLocal() as db:
            assert [u for u in db.scalars(select(User)) if u.role == "admin" and u.is_active]
            for u in db.scalars(select(User).where(User.id.in_([mine, other]))):
                u.role = "admin"
            db.commit()


def test_very_large_amounts_do_not_crash():
    c = client()
    cid = make_company(c)
    big = "900000000000000000"
    body = dataset(values={"st_borrowings": big, "lt_borrowings": big, "current_lt_debt": big, "ebit": big, "da": big,
                           "current_assets": big, "current_liabilities": "0.000001"}, unit="absolute")
    assert c.post(f"/api/companies/{cid}/datasets", json=body).status_code == 201
    assert c.get(f"/api/companies/{cid}/analysis").status_code == 200


def test_password_is_not_stripped():
    admin = client("admin")
    secret = "  padded password  "
    admin.post("/api/users", json={"email": "p@test.local", "name": "p", "role": "viewer", "password": secret})
    assert client(None).post("/api/auth/login", json={"email": "p@test.local", "password": secret}).status_code == 200
