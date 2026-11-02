# Phase 19: CRM CSV import, live API tests against the public URL (Northside, Juniper, fresh trial client).
import os
import subprocess
import uuid

import pytest
import requests
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv("/app/frontend/.env")
load_dotenv("/app/backend/.env")
BASE = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") + "/api"
MDB = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
TAG = uuid.uuid4().hex[:6]


def login(email, pw):
    s = requests.Session()
    r = s.post(f"{BASE}/auth/login", json={"email": email, "password": pw})
    assert r.status_code == 200, r.text
    s.uid = r.json()["user"]["id"]
    return s


@pytest.fixture(scope="module")
def maya():
    s = login("maya@northsidedental.co", "Northside-Demo-2026")
    yield s
    MDB.crm_records.delete_many({"client_id": s.uid, "email": {"$regex": f"^test_{TAG}"}})


@pytest.fixture(scope="module")
def juniper():
    s = login("delivered+juniper@resend.dev", "Juniper-Demo-2026")
    yield s
    MDB.crm_records.delete_many({"client_id": s.uid, "email": {"$regex": f"^test_{TAG}"}})


@pytest.fixture(scope="module")
def trial():
    email = f"tscheck-crmi{TAG}@resend.dev"
    s = requests.Session()
    r = s.post(f"{BASE}/auth/register", json={"name": "TEST Trial", "company": "TEST Co", "email": email, "password": "Trial-Test-2026!"})
    assert r.status_code in (200, 201), r.text
    uid = r.json()["user"]["id"]
    tok = subprocess.check_output(["python", "/app/scripts/verify_token.py", email], cwd="/app/backend").decode().strip()
    v = s.post(f"{BASE}/auth/verify", json={"token": tok})
    assert v.status_code == 200, v.text
    s.uid = uid
    yield s
    for c in ("crm_records", "trial_usage", "tool_usage", "usage"):
        MDB[c].delete_many({"client_id": uid})
    MDB.users.delete_one({"_id": uid})
    MDB.trial_claims.delete_many({"user_id": uid})


def em(x):
    return f"test_{TAG}_{x}@x.test"


# JRN-270 template
def test_template(maya):
    r = maya.get(f"{BASE}/portal/crm/import/template.csv")
    assert r.status_code == 200 and "text/csv" in r.headers["content-type"]
    assert "attachment" in r.headers.get("content-disposition", "")
    lines = r.content.decode("utf-8-sig").strip().splitlines()
    assert lines[0].startswith("first_name,last_name,email") and "EXAMPLE ROW" in lines[1] and len(lines) == 2


def test_template_requires_auth():
    assert requests.get(f"{BASE}/portal/crm/import/template.csv").status_code in (401, 403)


# JRN-271 template + 3 rows + example
def test_import_filled_template(maya):
    t = maya.get(f"{BASE}/portal/crm/import/template.csv").content.decode("utf-8")
    t = t.rstrip("\r\n") + "\r\n" + "".join(f"A{i},B,{em('t'+str(i))},,,Co{i},,,,,,,\r\n" for i in range(3))
    p = maya.post(f"{BASE}/portal/crm/import/preview", json={"csv": t}).json()
    assert p["summary"]["ready"] == 3 and p["summary"]["skipped"] == 1 and p["rows"][0]["status"] == "Skipped"
    assert MDB.crm_records.count_documents({"client_id": maya.uid, "email": {"$regex": f"^test_{TAG}_t"}}) == 0
    r = maya.post(f"{BASE}/portal/crm/import", json={"csv": t}).json()
    assert r["summary"]["imported"] == 3
    recs = maya.get(f"{BASE}/portal/crm/records", params={"q": f"test_{TAG}_t"}).json()
    items = recs if isinstance(recs, list) else recs.get("records", recs.get("items", []))
    assert len([x for x in items if x["email"].startswith(f"test_{TAG}_t")]) == 3
    assert all(x.get("source") == "CSV import" for x in MDB.crm_records.find({"client_id": maya.uid, "email": {"$regex": f"^test_{TAG}_t"}}))


# JRN-272 custom mapping
def test_custom_mapping(maya):
    csv = f"Who,Contact mail,Org\nZed Q,{em('map')},MapCo\n"
    p = maya.post(f"{BASE}/portal/crm/import/preview", json={"csv": csv}).json()
    assert "Contact mail" not in p["mapping"] and p["rows"][0]["status"] == "Invalid"
    m = {"Who": "full_name", "Contact mail": "email", "Org": "company"}
    p = maya.post(f"{BASE}/portal/crm/import/preview", json={"csv": csv, "mapping": m}).json()
    assert p["rows"][0]["status"] == "Ready" and p["rows"][0]["name"] == "Zed Q"


# JRN-273 invalid rows
def test_invalid_reasons(maya):
    csv = "name,email,phone,deal_stage,next_step_due\nA,,,,\nB,bad@,,,\nC,,555,Nope,\nD,,555,,31/31/2026\n"
    p = maya.post(f"{BASE}/portal/crm/import/preview", json={"csv": csv}).json()
    reasons = [r["reason"] for r in p["rows"]]
    assert p["summary"]["invalid"] == 4
    assert "email or a phone" in reasons[0] and "isn't valid" in reasons[1] and "Deal stage" in reasons[2] and "date" in reasons[3]


# JRN-274 duplicates
def test_duplicates_and_update_existing(maya):
    e = em("dup")
    maya.post(f"{BASE}/portal/crm/import", json={"csv": f"first_name,email,company\nDup,{e},\n"})
    csv = f"first_name,email,company,phone\nChanged,{e.upper()},FillCo,123\n"
    p = maya.post(f"{BASE}/portal/crm/import/preview", json={"csv": csv}).json()
    assert p["rows"][0]["status"] == "Already exists"
    r = maya.post(f"{BASE}/portal/crm/import", json={"csv": csv}).json()
    assert r["summary"]["imported"] == 0 and r["summary"]["skipped"] == 1
    assert MDB.crm_records.find_one({"client_id": maya.uid, "email": e})["company"] == ""
    r = maya.post(f"{BASE}/portal/crm/import", json={"csv": csv, "update_existing": True}).json()
    assert r["summary"]["updated"] == 1
    d = MDB.crm_records.find_one({"client_id": maya.uid, "email": e})
    assert d["company"] == "FillCo" and d["first_name"] == "Dup" and d["phone"] == "123"
    assert MDB.crm_records.count_documents({"client_id": maya.uid, "email": e}) == 1


# JRN-277 file limits + parsing quirks
def test_limits(maya):
    r = maya.post(f"{BASE}/portal/crm/import/preview", json={"csv": "email\n" + "".join(f"a{i}@x.test\n" for i in range(1200))})
    assert r.status_code == 422 and "1,200" in r.json()["detail"]
    r = maya.post(f"{BASE}/portal/crm/import/preview", json={"csv": "PK\x03\x04xx"})
    assert r.status_code == 422 and "CSV" in r.json()["detail"]
    r = maya.post(f"{BASE}/portal/crm/import/preview", json={"csv": "email,notes\na@x.test," + "x" * (2 * 1024 * 1024)})
    assert r.status_code == 413 and "2 MB" in r.json()["detail"]


def test_large_payload_over_3m_chars(maya):
    r = maya.post(f"{BASE}/portal/crm/import/preview", json={"csv": "email,notes\na@x.test," + "x" * 3_100_000})
    print("over-3M status", r.status_code, r.text[:200])
    assert r.status_code in (413, 422)


def test_bom_semicolon_quotes_blank(maya):
    csv = f'\ufeffName;Email;Company\r\n"Lo, Ann";{em("semi")};"A; B"\r\n;;\r\n\r\n'
    p = maya.post(f"{BASE}/portal/crm/import/preview", json={"csv": csv}).json()
    assert len(p["rows"]) == 1 and p["rows"][0]["status"] == "Ready" and p["columns"][0] == "Name"


# JRN-278 isolation
def test_isolation(maya, trial):
    e = em("iso")
    maya.post(f"{BASE}/portal/crm/import", json={"csv": f"email,company\n{e},IsoCo\n"})
    p = trial.post(f"{BASE}/portal/crm/import/preview", json={"csv": f"email\n{e}\n"}).json()
    assert p["rows"][0]["status"] == "Ready"
    recs = trial.get(f"{BASE}/portal/crm/records", params={"q": e}).text
    assert e not in recs


# JRN-276 trial cap
def test_trial_cap(trial):
    csv = "email\n" + "".join(f"{em('tr'+str(i))}\n" for i in range(12))
    p = trial.post(f"{BASE}/portal/crm/import/preview", json={"csv": csv})
    assert p.status_code == 200, p.text
    p = p.json()
    assert p["summary"]["ready"] == 10 and p["summary"]["over_limit"] == 2 and p["trial_left"] is not None
    r = trial.post(f"{BASE}/portal/crm/import", json={"csv": csv}).json()
    assert r["summary"]["imported"] == 10 and r["summary"]["over_limit"] == 2
    p2 = trial.post(f"{BASE}/portal/crm/import/preview", json={"csv": f"email\n{em('trx')}\n"}).json()
    assert p2["rows"][0]["status"] == "Over trial limit"
