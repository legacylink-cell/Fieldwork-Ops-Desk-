# Phase 32 edge probes: recipient cap, empty subject/body, public unsubscribe, personalization fallbacks, concurrency. Capture-domain temp client, cleaned up.
import concurrent.futures as cf
import os
import sys
import time
import uuid
from datetime import datetime, timezone

import pytest
import requests
from dotenv import load_dotenv
from pymongo import MongoClient

sys.path.insert(0, "/app/backend")
load_dotenv("/app/backend/.env")
from auth import hash_password  # noqa: E402

BASE = [ln.split("=", 1)[1].strip() for ln in open("/app/frontend/.env") if ln.startswith("REACT_APP_BACKEND_URL=")][0].rstrip("/") + "/api"
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
CAP = "capture.fieldwork.test"
SFX = uuid.uuid4().hex[:6]
C = "/portal/triage/compose"


def addr(n):
    return f"tscheck-p32e-{n}-{SFX}@{CAP}"


@pytest.fixture(scope="module")
def a():
    uid, pw, now = f"user_tscheckp32e{SFX}", "Tscheck-P32e-pass!", datetime.now(timezone.utc).isoformat()
    db.users.insert_one({"_id": uid, "email": addr("owner"), "name": "Pat", "company": "TEST_Edge Co", "role": "client", "password_hash": hash_password(pw),
                         "is_test": True, "created_env": "preview", "created_at": now, "email_verified": True,
                         "business": {"business_name": "TEST_Edge Co", "timezone": "America/New_York"},
                         "tools": {t: {"status": "active", "source": "comp", "updated_at": now} for t in ("support-triage",)}})
    db.triage_settings.insert_one({"_id": uid, "tag": f"tscheckp32e-{SFX}", "alerts_on": False, "created_at": now})
    s = requests.Session()
    assert s.post(f"{BASE}/auth/login", json={"email": addr("owner"), "password": pw}).status_code == 200
    s.uid = uid
    yield s
    db.users.delete_one({"_id": uid})
    db.triage_settings.delete_one({"_id": uid})
    for coll in ("triage_msgs", "triage_drafts", "triage_unsubs", "triage_unsub_links", "triage_send_log", "crm_records", "trash", "notifications", "trial_usage", "triage_test_log"):
        db[coll].delete_many({"client_id": uid})
    db.mail_capture.delete_many({"$or": [{"to": {"$regex": f"{SFX}@{CAP}"}}, {"bcc": {"$regex": f"{SFX}@{CAP}"}}]})


def wait(s, did):
    for _ in range(60):
        j = s.get(f"{BASE}{C}/drafts/{did}/send").json()
        if j["state"] == "finished":
            return j
        time.sleep(0.5)
    raise AssertionError("send never finished")


def test_51_recipients_rejected(a):
    rs = [{"email": addr(f"r{i}")} for i in range(51)]
    assert a.post(f"{BASE}{C}/drafts", json={"subject": "x", "body": "y", "recipients": rs}).status_code == 422
    assert a.post(f"{BASE}{C}/preview", json={"subject": "x", "body": "y", "recipients": rs}).status_code == 422
    assert a.post(f"{BASE}{C}/drafts", json={"subject": "x", "body": "y", "recipients": rs[:50]}).status_code == 200


def test_send_without_subject_or_body_422(a):
    for subj, body in (("", "Hi"), ("Hello", ""), ("   ", "  ")):
        d = a.post(f"{BASE}{C}/drafts", json={"subject": subj, "body": body, "recipients": [{"email": addr("x")}]}).json()
        r = a.post(f"{BASE}{C}/drafts/{d['id']}/send", json={"confirm": True})
        assert r.status_code == 422 and r.json()["detail"] == "Add a subject and a body first."
        assert a.post(f"{BASE}{C}/drafts/{d['id']}/test").status_code == 422


def test_only_invalid_recipients_422(a):
    d = a.post(f"{BASE}{C}/drafts", json={"subject": "S", "body": "B", "recipients": [{"email": "not-an-email"}]}).json()
    r = a.post(f"{BASE}{C}/drafts/{d['id']}/send", json={"confirm": True})
    assert r.status_code == 422 and r.json()["detail"] == "Add at least one valid recipient."


def test_personalization_fallbacks(a):
    body = "Dear {first_name},\nHello {first_name}! From {company}. {full_name}. {unknown_field} {last_name}."
    rs = [{"email": addr("p1"), "first_name": "Brian", "last_name": "Ko", "company": "Acme"}, {"email": addr("p2")}, {"email": addr("P1").upper()}]
    j = a.post(f"{BASE}{C}/preview", json={"subject": "For {first_name}", "body": body, "recipients": rs}).json()
    assert j["duplicates_removed"] == 1 and j["sending"] == 2
    b0, b1 = j["recipients"][0]["body"], j["recipients"][1]["body"]
    assert b0.startswith("Dear Brian,") and "Acme" in b0 and "Brian Ko" in b0
    assert b1.startswith("Hi there,") and "Hello there!" in b1
    for x in (b0, b1, j["recipients"][1]["subject"]):
        assert "{" not in x and "}" not in x
    assert j["from_name"] == "TEST_Edge Co" and j["reply_to"].startswith("support+")
    assert j["crm_access"] is False


def test_contacts_403_without_crm(a):
    r = a.get(f"{BASE}{C}/contacts")
    assert r.status_code == 403 and r.json()["detail"] == "Turn on CRM Data Entry to pick from your contacts."


def test_concurrent_send_single_delivery_and_public_unsubscribe(a):
    rs = [{"email": addr("c1"), "first_name": "Brian"}, {"email": addr("c2"), "first_name": "Sam"}]
    d = a.post(f"{BASE}{C}/drafts", json={"subject": "Hi {first_name}", "body": "Hi {first_name},\n\nNews.", "recipients": rs}).json()
    with cf.ThreadPoolExecutor(4) as ex:
        codes = list(ex.map(lambda _: a.post(f"{BASE}{C}/drafts/{d['id']}/send", json={"confirm": True}).status_code, range(4)))
    assert all(c == 200 for c in codes), codes
    j = wait(a, d["id"])
    assert j["message"] == "Sent to 2 of 2 people"
    time.sleep(1)
    for e in (addr("c1"), addr("c2")):
        assert db.mail_capture.count_documents({"to": {"$regex": e}}) == 1, e
    # editing after send is refused
    assert a.put(f"{BASE}{C}/drafts/{d['id']}", json={"subject": "z", "body": "z", "recipients": rs}).status_code == 409
    tok = db.triage_unsub_links.find_one({"client_id": a.uid, "email": addr("c1")})["_id"]
    assert tok.startswith("tu_")
    r = requests.post(f"{BASE}/unsubscribe/{tok}")  # no login
    assert r.status_code == 200 and r.json()["message"] == "You're unsubscribed." and r.json()["business"] == "TEST_Edge Co"
    assert requests.post(f"{BASE}/unsubscribe/{tok}").status_code == 200  # idempotent
    assert requests.post(f"{BASE}/unsubscribe/tu_bogus").status_code == 404
    p = a.post(f"{BASE}{C}/preview", json={"subject": "s", "body": "b", "recipients": rs}).json()
    assert [x["status"] for x in p["recipients"]] == ["unsubscribed", "ok"] and p["sending"] == 1
