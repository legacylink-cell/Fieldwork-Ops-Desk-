# Phase 19: CRM CSV import. Scratch database; CRM pushes are mocked.
import asyncio
import os
import sys

sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv  # noqa: E402

load_dotenv("/app/backend/.env")
import pytest  # noqa: E402
from fastapi import HTTPException  # noqa: E402
from motor.motor_asyncio import AsyncIOMotorClient  # noqa: E402

import billing  # noqa: E402
import crm_import as ci  # noqa: E402
from crm import FIELDS  # noqa: E402

LOOP = asyncio.new_event_loop()
DBN = os.environ["DB_NAME"] + "_crmimport"
DOC = {"_id": "tscheck-crmi", "email": "o@x.test", "name": "Sam", "company": "Brightline", "tools": {}, "trial": {"started_at": "2026-01-01T00:00:00+00:00"}}
OTHER = {**DOC, "_id": "tscheck-crmi-other"}


def run(c):
    return LOOP.run_until_complete(c)


@pytest.fixture(autouse=True)
def db(monkeypatch):
    asyncio.set_event_loop(LOOP)
    d = AsyncIOMotorClient(os.environ["MONGO_URL"])[DBN]
    ci.db = billing.db = d
    monkeypatch.setattr(ci, "in_trial", lambda doc, slug: False)
    yield d
    run(d.client.drop_database(DBN))


def body(csv, **kw):
    return ci.ImportIn(csv=csv, **kw)


def test_template_matches_fields_and_example_is_skipped():
    r = run(ci.template(DOC))
    text = r.body.decode().lstrip("\ufeff")
    head, example = text.splitlines()[:2]
    assert head.split(",") == FIELDS and "EXAMPLE ROW" in example
    a = run(ci.analyze(DOC, body(text)))
    assert a["rows"][0]["status"] == "Skipped" and a["rows"][0]["reason"] == "Template example row"


def test_parsing_bom_semicolon_quotes_blank_rows_and_aliases():
    csv = '\ufeffFull Name;E-mail;Company;Amount;Stage;Due date\n"Lopez, Maya";MAYA@x.test;"Northside; Dental";"$1,200";qualified;12/01/2026\n;;;;;\nBo Li;bo@x.test;;abc;;\n'
    a = run(ci.analyze(DOC, body(csv)))
    m = a["mapping"]
    assert m == {"Full Name": "full_name", "E-mail": "email", "Company": "company", "Amount": "deal_value", "Stage": "deal_stage", "Due date": "next_step_due"}
    ok, bad = a["rows"]
    assert ok["status"] == "Ready" and ok["fields"]["email"] == "maya@x.test" and ok["fields"]["company"] == "Northside; Dental"
    assert ok["fields"]["deal_value"] == 1200 and ok["fields"]["deal_stage"] == "Qualified" and ok["fields"]["next_step_due"] == "2026-12-01"
    assert bad["status"] == "Invalid" and "Deal value" in bad["reason"]


def test_validation_and_file_limits():
    a = run(ci.analyze(DOC, body("name,email,phone\nNo Contact,,\nBad,not-an-email,\n")))
    assert [r["reason"] for r in a["rows"]] == ["Needs an email or a phone number", "Email address isn't valid: not-an-email"]
    with pytest.raises(HTTPException) as e:
        run(ci.analyze(DOC, body("email\n" + "a@x.test\n" * 1001)))
    assert e.value.status_code == 422 and "1,000" in e.value.detail
    with pytest.raises(HTTPException) as e:
        ci.parse("email\n" + "x" * (2 * 1024 * 1024 + 10))
    assert e.value.status_code == 413
    with pytest.raises(HTTPException):
        ci.parse("PK\x03\x04binary")


def test_duplicates_skip_by_default_and_fill_empty_only(db):
    run(db.crm_records.insert_one({"_id": "r1", "client_id": DOC["_id"], "email": "ann@x.test", "first_name": "Ann", "company": "", "phone": "111"}))
    csv = "first_name,email,company,phone\nAnnie,ann@x.test,Acme,999\nAnn Again,ANN@x.test,Other,\nBo,bo@x.test,Bo Co,\n"
    out = run(ci.run_import(body(csv), DOC))
    assert out["summary"]["imported"] == 1 and out["summary"]["updated"] == 0 and out["summary"]["skipped"] == 2
    assert run(db.crm_records.find_one({"_id": "r1"}))["company"] == ""
    out = run(ci.run_import(body(csv, update_existing=True), DOC))
    r1 = run(db.crm_records.find_one({"_id": "r1"}))
    assert out["summary"]["updated"] == 1 and r1["company"] == "Acme" and r1["first_name"] == "Ann" and r1["phone"] == "111"
    assert run(db.crm_records.count_documents({"client_id": DOC["_id"]})) == 2


def test_client_isolation(db):
    run(db.crm_records.insert_one({"_id": "r2", "client_id": OTHER["_id"], "email": "ann@x.test", "first_name": "Ann", "company": ""}))
    out = run(ci.run_import(body("email,company\nann@x.test,Acme\n", update_existing=True), DOC))
    assert out["summary"]["imported"] == 1 and run(db.crm_records.find_one({"_id": "r2"}))["company"] == ""


def test_phone_match_ignores_formatting_and_pk_header_and_duplicate_columns(db):
    run(db.crm_records.insert_one({"_id": "r3", "client_id": DOC["_id"], "email": "", "first_name": "Cy", "phone": "(512) 555-0101"}))
    a = run(ci.analyze(DOC, body("PK id,name,phone,phone\n7,Cy,512-555-0101,999\n")))
    assert a["rows"][0]["status"] == "Already exists"
    assert a["mapping"]["phone"] == "phone" and not a["mapping"].get("phone (2)")
    a2 = run(ci.analyze(DOC, body("email,email\na@x.test,b@x.test\n", mapping={"email": "email", "email (2)": "email"})))
    assert a2["mapping"]["email (2)"] == "" and a2["rows"][0]["fields"]["email"] == "a@x.test"



def test_trial_cap_of_10(db, monkeypatch):
    monkeypatch.setattr(ci, "in_trial", lambda doc, slug: True)
    monkeypatch.setattr(billing, "in_trial", lambda doc, slug: True)
    run(db.crm_records.insert_many([{"client_id": DOC["_id"], "email": f"old{i}@x.test", "created_at": "2026-06-01T00:00:00+00:00"} for i in range(7)]))
    run(db.trial_usage.insert_many([{"client_id": DOC["_id"], "slug": "crm-data-entry", "at": "2026-06-01T00:00:00+00:00"} for _ in range(7)]))
    csv = "email\n" + "".join(f"n{i}@x.test\n" for i in range(5))
    out = run(ci.run_import(body(csv), DOC))
    assert out["summary"]["imported"] == 3 and out["summary"]["over_limit"] == 2
    assert [r["status"] for r in out["rows"]][-2:] == ["Over trial limit", "Over trial limit"]


def test_background_push_per_record_status(db, monkeypatch):
    run(db.crm_conn.insert_one({"_id": DOC["_id"], "provider": "hubspot"}))
    seen = []

    async def fake_push(conn, r):
        ok = r["email"] != "fail@x.test"
        s = {"status": "Synced" if ok else "Failed", "error": "" if ok else "HubSpot said no"}
        seen.append(r["email"])
        await db.crm_records.update_one({"_id": r["_id"]}, {"$set": {"sync": s}})
    monkeypatch.setattr(ci, "push", fake_push)
    monkeypatch.setattr(ci, "PUSH_GAP", 0)
    out = run(ci.run_import(body("email\nok@x.test\nfail@x.test\n", send_to_crm=True), DOC))
    assert out["summary"]["sending_to_crm"] == 2
    run(asyncio.sleep(0.3))
    st = {r["email"]: r["sync"]["status"] for r in run(db.crm_records.find({"client_id": DOC["_id"]}).to_list(10))}
    assert st == {"ok@x.test": "Synced", "fail@x.test": "Failed"} and seen == ["ok@x.test", "fail@x.test"]
    out = run(ci.run_import(body("email\nlater@x.test\n"), DOC))
    assert run(db.crm_records.find_one({"email": "later@x.test"}))["sync"]["status"] == "Not sent"
