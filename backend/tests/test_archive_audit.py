"""Archiving instead of deleting, administrator-only destructive actions, tamper-evident hashes
and the audit log. Runs against a freshly migrated temporary database (see test_api.py)."""
import json
import threading

from test_api import PASSWORD, client, company_body, dataset, database, make_company  # noqa: F401,E402  (sets the test environment; database = fixture)

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import select, text

from app import security
from app.config import BACKEND_DIR
from app.db import Base, SessionLocal, engine
from app.models import AnalysisSnapshot, AuditLog, Company, DatasetVersion, FinancialPeriod, LineValue, User
from app.services.integrity_check import verify

CONFIRM = {"confirm_name": "Test Co (Fictional)"}


def setup_company(c):
    cid = make_company(c)
    assert c.post(f"/api/companies/{cid}/datasets", json=dataset(2024)).status_code == 201
    assert c.post(f"/api/companies/{cid}/datasets", json=dataset(2025)).status_code == 201
    periods = {p["fiscal_year"]: p["id"] for p in c.get(f"/api/companies/{cid}/periods").json()}
    return cid, periods


def counts():
    with SessionLocal() as db:
        return {m.__name__: len(list(db.scalars(select(m)))) for m in
                (Company, FinancialPeriod, DatasetVersion, LineValue, AnalysisSnapshot)}


def audit_rows(action=None):
    with SessionLocal() as db:
        q = select(AuditLog).order_by(AuditLog.id)
        if action:
            q = q.where(AuditLog.action == action)
        return [(a.user_email, a.actor_role, a.action, a.detail, a.changes) for a in db.scalars(q)]


# ------------------------------------------------------------------ authorization
@pytest.mark.parametrize("role,expected", [("viewer", 403), ("analyst", 403), ("admin", 200)])
def test_only_admin_can_archive_company(role, expected):
    cid, _ = setup_company(client("analyst"))
    r = client(role).request("DELETE", f"/api/companies/{cid}", json=CONFIRM)
    assert r.status_code == expected


@pytest.mark.parametrize("role,expected", [("viewer", 403), ("analyst", 403), ("admin", 200)])
def test_only_admin_can_archive_period(role, expected):
    cid, periods = setup_company(client("analyst"))
    r = client(role).request("DELETE", f"/api/periods/{periods[2024]}", json={"confirm": "FY2024"})
    assert r.status_code == expected


def test_only_admin_can_restore_and_view_archived():
    a, boss = client("analyst"), client("admin")
    cid, periods = setup_company(a)
    boss.request("DELETE", f"/api/periods/{periods[2024]}", json={"confirm": "FY2024"})
    boss.request("DELETE", f"/api/companies/{cid}", json=CONFIRM)
    assert a.post(f"/api/companies/{cid}/restore").status_code == 403
    assert a.post(f"/api/periods/{periods[2024]}/restore").status_code == 403
    assert a.get("/api/companies", params={"archived": True}).status_code == 403
    assert a.get(f"/api/companies/{cid}/periods", params={"include_archived": True}).status_code == 403
    assert a.get("/api/integrity").status_code == 403 and a.get("/api/audit").status_code == 403


# ------------------------------------------------------------------ archive keeps everything
def test_archiving_a_company_keeps_every_record_and_hides_it():
    a, boss = client("analyst"), client("admin")
    cid, _ = setup_company(a)
    before = counts()
    assert boss.request("DELETE", f"/api/companies/{cid}", json=CONFIRM).status_code == 200
    assert counts() == before                                            # nothing removed
    assert a.get(f"/api/companies/{cid}").status_code == 404
    assert a.get(f"/api/companies/{cid}/analysis").status_code == 404
    assert a.get("/api/companies").json()["companies"] == []
    assert a.get("/api/dashboard").json()["company_count"] == 0
    assert a.put(f"/api/companies/{cid}", json=company_body()).status_code == 404       # no edits while archived
    assert a.post(f"/api/companies/{cid}/datasets", json=dataset(2026)).status_code == 404
    listed = boss.get("/api/companies", params={"archived": True}).json()["companies"]
    assert [x["id"] for x in listed] == [cid] and listed[0]["archived_by"] == "admin@test.local"
    assert boss.get(f"/api/companies/{cid}").status_code == 200                  # admin can audit it
    assert len(boss.get(f"/api/companies/{cid}/history").json()) >= 2           # snapshots still readable
    assert boss.get(f"/api/companies/{cid}/periods", params={"include_archived": True}).status_code == 200


def test_archived_company_name_cannot_be_reused_until_restored():
    a, boss = client("analyst"), client("admin")
    cid, _ = setup_company(a)
    boss.request("DELETE", f"/api/companies/{cid}", json=CONFIRM)
    r = a.post("/api/companies", json=company_body())
    assert r.status_code == 409 and "archived" in r.json()["detail"]
    assert boss.post(f"/api/companies/{cid}/restore").status_code == 200
    assert a.get(f"/api/companies/{cid}").status_code == 200
    assert a.get(f"/api/companies/{cid}").json()["years"]["consolidated"] == [2024, 2025]


def test_archiving_a_year_removes_it_from_analysis_but_keeps_all_versions():
    a, boss = client("analyst"), client("admin")
    cid, periods = setup_company(a)
    a.post(f"/api/companies/{cid}/datasets", json=dataset(
        2024, base=a.get(f"/api/companies/{cid}/periods").json()[0]["versions"][0]["id"],
        change_note="restated", data_nature="restated", values={"revenue": "110"}))
    before = counts()
    snapshots_before = len(a.get(f"/api/companies/{cid}/history").json())
    assert boss.request("DELETE", f"/api/periods/{periods[2024]}", json={"confirm": "FY2024"}).status_code == 200
    assert counts()["DatasetVersion"] == before["DatasetVersion"] == 3           # both FY2024 versions + FY2025
    assert counts()["LineValue"] == before["LineValue"]
    assert a.get(f"/api/companies/{cid}").json()["years"]["consolidated"] == [2025]
    assert [p["fiscal_year"] for p in a.get(f"/api/companies/{cid}/periods").json()] == [2025]
    assert a.get(f"/api/companies/{cid}/analysis").json()["available_years"] == [2025]
    history = a.get(f"/api/companies/{cid}/history").json()
    assert len(history) == snapshots_before + 1 and "Archived" in history[0]["trigger"]
    assert any(c["item"] == "Financial year removed" for c in history[0]["input_changes"])
    archived = boss.get(f"/api/companies/{cid}/periods", params={"include_archived": True}).json()
    row = next(p for p in archived if p["fiscal_year"] == 2024)
    assert row["archived_by"] == "admin@test.local" and len(row["versions"]) == 2


def test_archived_year_cannot_be_overwritten_and_restores_with_history():
    a, boss = client("analyst"), client("admin")
    cid, periods = setup_company(a)
    boss.request("DELETE", f"/api/periods/{periods[2024]}", json={"confirm": "FY2024"})
    r = a.post(f"/api/companies/{cid}/datasets", json=dataset(2024, change_note="re-entry"))
    assert r.status_code == 422 and "archived" in json.dumps(r.json())
    assert a.get(f"/api/companies/{cid}/periods").json() and boss.post(f"/api/periods/{periods[2024]}/restore").status_code == 200
    assert a.get(f"/api/companies/{cid}").json()["years"]["consolidated"] == [2024, 2025]
    assert verify(SessionLocal())["ok"]
    assert boss.post(f"/api/periods/{periods[2024]}/restore").status_code == 404      # not archived any more


# ------------------------------------------------------------------ hashes
def test_new_versions_and_snapshots_carry_hashes_and_verify():
    cid, _ = setup_company(client("analyst"))
    with SessionLocal() as db:
        assert all(len(v.content_hash) == 64 for v in db.scalars(select(DatasetVersion)))
        assert all(len(s.content_hash) == 64 for s in db.scalars(select(AnalysisSnapshot)))
        r = verify(db)
    assert r["ok"], r["problems"]
    assert r["versions"] == 2 and r["audit_entries"] >= 3 and len(r["audit_head_hash"]) == 64


def test_changed_amount_is_detected():
    setup_company(client("analyst"))
    with engine.begin() as conn:
        conn.execute(text("UPDATE line_values SET amount = '1' WHERE id = (SELECT min(id) FROM line_values)"))
    with SessionLocal() as db:
        problems = verify(db)["problems"]
    assert [p["kind"] for p in problems] == ["version"] and "no longer matches" in problems[0]["message"]


def test_version_and_its_hash_rewritten_together_is_caught_by_the_audit_log():
    setup_company(client("analyst"))
    with SessionLocal() as db:
        v = db.scalar(select(DatasetVersion).order_by(DatasetVersion.id))
        from app.integrity import version_hash
        db.execute(text("UPDATE line_values SET amount = '1' WHERE id = (SELECT min(id) FROM line_values)"))
        db.commit()
        db.expire_all()
        v = db.scalar(select(DatasetVersion).order_by(DatasetVersion.id))
        v.content_hash = version_hash(v.period.fiscal_year, v.period.basis, v, v.values)
        db.commit()
        problems = verify(db)["problems"]
    assert len(problems) == 1 and "audit log" in problems[0]["message"]


def test_changed_removed_and_reordered_audit_entries_are_detected():
    setup_company(client("analyst"))
    with SessionLocal() as db:
        ids = [a.id for a in db.scalars(select(AuditLog).order_by(AuditLog.id))]
    assert len(ids) >= 3
    with engine.begin() as conn:                                 # edit one entry
        conn.execute(text("UPDATE audit_log SET detail = 'nothing happened' WHERE id = :i"), {"i": ids[1]})
    with SessionLocal() as db:
        assert any(p["id"] == ids[1] and "no longer matches" in p["message"] for p in verify(db)["problems"])
    with engine.begin() as conn:                                 # remove an entry
        conn.execute(text("DELETE FROM audit_log WHERE id = :i"), {"i": ids[1]})
    with SessionLocal() as db:
        messages = " ".join(p["message"] for p in verify(db)["problems"])
    assert "missing" in messages and "Chain broken" in messages


def test_changed_snapshot_is_detected():
    setup_company(client("analyst"))
    with engine.begin() as conn:
        conn.execute(text("UPDATE analysis_snapshots SET trigger = 'edited' WHERE id = (SELECT min(id) FROM analysis_snapshots)"))
    with SessionLocal() as db:
        assert [p["kind"] for p in verify(db)["problems"]] == ["snapshot"]


def test_integrity_endpoint_reports_and_logs():
    setup_company(client("analyst"))
    r = client("admin").get("/api/integrity").json()
    assert r["ok"] and r["problems"] == []
    assert audit_rows("integrity_checked")[0][3] == "passed"


def test_concurrent_requests_keep_one_unbroken_chain():
    def write(n):
        with SessionLocal() as db:
            for i in range(5):
                security.audit(db, db.scalar(select(User)), "probe", detail=f"thread {n} entry {i}")
                db.commit()
    threads = [threading.Thread(target=write, args=(n,)) for n in range(8)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    with SessionLocal() as db:
        r = verify(db)
    assert r["audit_entries"] == 40 and r["ok"], r["problems"]


# ------------------------------------------------------------------ audit log content
def test_who_what_when_and_old_new_values_for_company_edit_and_archive():
    a, boss = client("analyst"), client("admin")
    cid = make_company(a)
    a.put(f"/api/companies/{cid}", json=company_body(ticker="ZZ", country="Elsewhere"))
    boss.request("DELETE", f"/api/companies/{cid}", json=CONFIRM)
    edit = audit_rows("company_updated")[0]
    assert edit[:3] == ("analyst@test.local", "analyst", "company_updated")
    assert {"field": "ticker", "old": "", "new": "ZZ"} in edit[4]
    assert {"field": "country", "old": "India", "new": "Elsewhere"} in edit[4]
    archived = audit_rows("company_archived")[0]
    assert archived[:3] == ("admin@test.local", "admin", "company_archived")
    with SessionLocal() as db:
        assert all(a.at for a in db.scalars(select(AuditLog)))


def test_authentication_events_are_logged_without_secrets():
    c = client(None)
    c.post("/api/auth/login", json={"email": "analyst@test.local", "password": "wrong-password-1"})
    c.post("/api/auth/login", json={"email": "nobody@test.local", "password": "wrong-password-2"})
    c.post("/api/auth/login", json={"email": "a-secret-typed-into-the-email-box", "password": "x" * 12})
    assert c.post("/api/auth/login", json={"email": "analyst@test.local", "password": PASSWORD}).status_code == 200
    c.post("/api/auth/logout")
    rows = audit_rows()
    assert [r[2] for r in rows] == ["login_failed", "login_failed", "login_failed", "login_succeeded", "logout"]
    assert rows[0][0] == "analyst@test.local" and "wrong password" in rows[0][3]
    assert rows[1][0] == "unknown" and rows[1][3] == "unknown account"             # typed email not stored
    assert "secret" not in json.dumps(rows)


def test_lockout_is_logged_once():
    c = client(None)
    for _ in range(7):
        c.post("/api/auth/login", json={"email": "analyst@test.local", "password": "wrong-password-1"})
    assert len(audit_rows("login_locked")) == 1 and len(audit_rows("login_failed")) == 5


def test_password_change_is_logged_and_no_password_is_ever_recorded():
    c = client("analyst")
    assert c.post("/api/auth/password", json={"current_password": "nope-nope-nope", "new_password": "brand-new-password-9"}).status_code == 400
    assert c.post("/api/auth/password", json={"current_password": PASSWORD, "new_password": "brand-new-password-9"}).status_code == 200
    assert [r[2] for r in audit_rows() if r[2].startswith("password")] == ["password_change_failed", "password_changed"]
    everything = json.dumps(audit_rows())
    for secret in (PASSWORD, "brand-new-password-9", "nope-nope-nope"):
        assert secret not in everything


def test_role_change_and_deactivation_record_old_and_new_values():
    boss = client("admin")
    users = {u["email"]: u["id"] for u in boss.get("/api/users").json()}
    boss.patch(f"/api/users/{users['viewer@test.local']}", json={"role": "analyst"})
    boss.patch(f"/api/users/{users['analyst@test.local']}", json={"is_active": False})
    boss.patch(f"/api/users/{users['analyst@test.local']}", json={"password": "a-brand-new-password"})
    changed = audit_rows("user_role_changed")[0]
    assert changed[:2] == ("admin@test.local", "admin") and changed[3] == "viewer@test.local"
    assert changed[4] == [{"field": "role", "old": "viewer", "new": "analyst"}]
    assert audit_rows("user_deactivated")[0][4] == [{"field": "is_active", "old": "True", "new": "False"}]
    assert audit_rows("user_password_reset")
    assert "a-brand-new-password" not in json.dumps(audit_rows())
    assert boss.post("/api/users", json={"email": "n@test.local", "name": "N", "role": "viewer",
                                         "password": "created-password-1"}).status_code == 201
    assert audit_rows("user_created")[0][4] == [{"field": "email", "old": None, "new": "n@test.local"},
                                                {"field": "role", "old": None, "new": "viewer"}]
    assert "created-password-1" not in json.dumps(audit_rows())


def test_security_helper_never_records_secret_looking_fields():
    assert security.diff({"password": "a", "role": "x"}, {"password": "b", "role": "y"}, ("password", "role")) == \
        [{"field": "role", "old": "x", "new": "y"}]
    with SessionLocal() as db:
        security.audit(db, None, "probe", changes=[{"field": "password_hash", "old": "a", "new": "b"},
                                                   {"field": "name", "old": "a", "new": "b"}])
        db.commit()
    assert audit_rows("probe")[0][4] == [{"field": "name", "old": "a", "new": "b"}]


def test_audit_viewer_endpoint_filters_and_hides_internal_hash_rows():
    a, boss = client("analyst"), client("admin")
    setup_company(a)
    rows = boss.get("/api/audit").json()
    assert rows[0]["id"] > rows[-1]["id"] and all("version " not in json.dumps(r["changes"]) for r in rows)
    only = boss.get("/api/audit", params={"action": "statements_saved"}).json()
    assert len(only) == 2 and all(r["user"] == "analyst@test.local" and r["role"] == "analyst" for r in only)
    # viewers and analysts do not see sign-in or admin events in the dashboard activity feed
    assert not any(x["action"].startswith(("login", "user_")) for x in a.get("/api/dashboard").json()["activity"])


# ------------------------------------------------------------------ migration
def test_upgrade_from_version_one_keeps_data_and_backfills_every_hash():
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    Base.metadata.drop_all(engine)
    with engine.begin() as c:
        c.exec_driver_sql("DROP TABLE IF EXISTS alembic_version")
    command.upgrade(cfg, "0001")
    with engine.begin() as c:                                    # a database written by the previous release
        c.exec_driver_sql("INSERT INTO companies (id,name,industry,sector,industry_class,country,currency,fye_month,fye_day,"
                          "ticker,description,reporting_basis,eps_basis,ni_ocf_years,is_sample,created_at,updated_at) VALUES "
                          "(1,'Old Co','I','S','non_financial','India','INR',3,31,'','','consolidated','diluted',2,0,"
                          "'2026-01-01 10:00:00.000000','2026-01-01 10:00:00.000000')")
        c.exec_driver_sql("INSERT INTO financial_periods (id,company_id,fiscal_year,basis) VALUES (1,1,2025,'consolidated')")
        c.exec_driver_sql("INSERT INTO dataset_versions (id,period_id,version_no,currency,unit,share_unit,period_end,data_nature,"
                          "source_ref,filing_date,filing_vintage,change_note,declarations,entry_method,entered_by,created_at) VALUES "
                          "(1,1,1,'INR','crores','crores','2025-03-31','reported','AR',NULL,NULL,'','{\"ebit_method\":\"entered\"}',"
                          "'manual','x@y.z','2026-01-01 10:00:00.000000')")
        c.exec_driver_sql("INSERT INTO line_values (version_id,field_key,status,amount,note) VALUES (1,'revenue','value','100.50','')")
        c.exec_driver_sql("INSERT INTO analysis_snapshots (id,company_id,basis,created_at,created_by,trigger,engine_version,"
                          "input_versions,outputs,output_changes,input_changes) VALUES "
                          "(1,1,'consolidated','2026-01-01 10:00:00.000000','x@y.z','Saved','1.0.0','{\"2025\":1}','{}','[]','[]')")
        for i, (who, action) in enumerate([("a@b.c", "company_created"), ("a@b.c", "statements_saved"),
                                           ("d@e.f", "company_updated")], start=1):
            c.exec_driver_sql("INSERT INTO audit_log (id,at,user_email,action,company_id,company_name,detail) VALUES "
                              f"({i},'2026-01-01 10:0{i}:00.123456','{who}','{action}',1,'Old Co','d{i}')")
    command.upgrade(cfg, "head")
    with SessionLocal() as db:
        assert db.scalar(select(Company)).name == "Old Co" and db.scalar(select(Company)).archived_at is None
        assert [a.detail for a in db.scalars(select(AuditLog).order_by(AuditLog.id))] == ["d1", "d2", "d3"]
        r = verify(db)
        assert r["ok"], r["problems"]
        assert r["audit_entries"] == 3 and r["versions"] == 1 and r["snapshots"] == 1
    # records that existed before the upgrade are now tamper-evident too
    with engine.begin() as c:
        c.exec_driver_sql("UPDATE line_values SET amount = '1.00'")
        c.exec_driver_sql("UPDATE audit_log SET detail = 'x' WHERE id = 2")
    with SessionLocal() as db:
        kinds = {p["kind"] for p in verify(db)["problems"]}
    assert kinds == {"version", "audit_log"}
