# Phase 24: Invoice Chaser safety and control, one test group per journey.
import asyncio
import os
import sys
import uuid
from datetime import date, datetime, timedelta, timezone
from email.message import EmailMessage
from zoneinfo import ZoneInfo

import pytest
import requests
from dotenv import load_dotenv
from pymongo import MongoClient

sys.path.insert(0, "/app/backend")
load_dotenv("/app/backend/.env")
load_dotenv("/app/frontend/.env")
B = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") + "/api"
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
EMAIL, PW = "maya@northsidedental.co", "Northside-Demo-2026"
TAG = f"p24-{uuid.uuid4().hex[:6]}"


LOOP = asyncio.new_event_loop()


def run(coro):
    return LOOP.run_until_complete(coro)


@pytest.fixture(scope="module")
def s():
    u = db.users.find_one({"email": EMAIL})
    saved_timing = u.get("test_timing")
    saved_settings = db.inv_settings.find_one({"_id": u["_id"]})
    db.users.update_one({"_id": u["_id"]}, {"$unset": {"test_timing": ""}})
    db.inv_settings.update_one({"_id": u["_id"]}, {"$set": {"paused_all": False}}, upsert=True)
    sess = requests.Session()
    r = sess.post(f"{B}/auth/login", json={"email": EMAIL, "password": PW})
    assert r.status_code == 200, r.text
    tok = r.json().get("token")
    if tok:
        sess.headers["Authorization"] = f"Bearer {tok}"
    sess.cid = u["_id"]
    yield sess
    ids = [i["_id"] for i in db.chase_invoices.find({"client_id": u["_id"], "invoice_number": {"$regex": f"^{TAG}"}})]
    db.inv_sends.delete_many({"invoice_id": {"$in": ids}})
    db.inv_replies.delete_many({"invoice_id": {"$in": ids}})
    db.chase_invoices.delete_many({"_id": {"$in": ids}})
    db.inv_unsubs.delete_many({"client_id": u["_id"], "email": {"$regex": "^p24-"}})
    db.inv_tests.delete_many({"client_id": u["_id"]})
    if saved_timing is not None:
        db.users.update_one({"_id": u["_id"]}, {"$set": {"test_timing": saved_timing}})
    if saved_settings:
        db.inv_settings.replace_one({"_id": u["_id"]}, saved_settings)
    else:
        db.inv_settings.delete_one({"_id": u["_id"]})


def inv_body(n, due, email=None, **kw):
    return {"customer_name": "Pat Rivera", "customer_email": email or f"p24-{n}@example.com", "invoice_number": f"{TAG}-{n}", "amount": 420,
            "currency": "USD", "issue_date": (due - timedelta(days=30)).isoformat(), "due_date": due.isoformat(), **kw}


def sends(iid, status=None):
    q = {"invoice_id": iid}
    if status:
        q["status"] = {"$in": status}
    return list(db.inv_sends.find(q))


# J1: confirmation before chasing starts
def test_j1_plan_preview_writes_nothing(s):
    before = db.chase_invoices.count_documents({"client_id": s.cid})
    r = s.post(f"{B}/portal/chaser/plan", json={"customer_email": "p24-a@example.com", "due_date": (date.today() - timedelta(days=10)).isoformat()})
    assert r.status_code == 200, r.text
    p = r.json()
    assert p["right_away"] is True and "right away" in p["message"] and "p24-a@example.com" in p["message"]
    assert db.chase_invoices.count_documents({"client_id": s.cid}) == before
    r = s.post(f"{B}/portal/chaser/plan", json={"customer_email": "p24-b@example.com", "due_date": (date.today() + timedelta(days=20)).isoformat()})
    assert r.json()["right_away"] is False and r.json()["message"].startswith("First reminder goes to p24-b@example.com on ")


def test_j1_save_without_chasing_sends_nothing(s):
    r = s.post(f"{B}/portal/chaser", json=inv_body("j1a", date.today() - timedelta(days=10), chase=False))
    assert r.status_code == 201, r.text
    inv = r.json()
    assert inv["status"] == "Paused" and inv["pause_reason"] == "Saved without chasing"
    assert sends(inv["id"], ["Scheduled", "Waiting", "Sending", "Sent"]) == []


def test_j1_start_chasing_schedules(s):
    r = s.post(f"{B}/portal/chaser", json=inv_body("j1b", date.today() + timedelta(days=20), chase=True))
    inv = r.json()
    assert db.chase_invoices.find_one({"_id": inv["id"]})["status"] == "Open"
    assert len(sends(inv["id"], ["Scheduled", "Waiting"])) >= 1


def test_j1_resume_shows_plan_first(s):
    inv = s.post(f"{B}/portal/chaser", json=inv_body("j1c", date.today() - timedelta(days=5), chase=False)).json()
    p = s.get(f"{B}/portal/chaser/{inv['id']}/plan").json()
    assert p["right_away"] is True and p["count"] >= 1
    assert sends(inv["id"], ["Scheduled", "Waiting"]) == []
    r = s.post(f"{B}/portal/chaser/{inv['id']}/status", json={"action": "resume"})
    assert db.chase_invoices.find_one({"_id": inv["id"]})["status"] == "Open" and r.json()["pause_reason"] is None


# J2: CSV import batch summary
def test_j2_import_preview_and_without_chasing(s):
    old, new = (date.today() - timedelta(days=12)).isoformat(), (date.today() + timedelta(days=25)).isoformat()
    csv = ("customer name,email,invoice number,amount,issue date,due date\n"
           f"Ann,p24-c1@example.com,{TAG}-c1,100,{old},{old}\nBen,p24-c2@example.com,{TAG}-c2,200,{new},{new}\nBad,not-an-email,{TAG}-c3,5,{old},{old}\n")
    before = db.chase_invoices.count_documents({"client_id": s.cid})
    p = s.post(f"{B}/portal/chaser/import/preview", json={"csv": csv}).json()
    assert (p["ready"], p["right_away"], p["later"], p["skipped"]) == (2, 1, 1, 1), p
    assert "1 would get a reminder right away" in p["summary"]
    assert db.chase_invoices.count_documents({"client_id": s.cid}) == before
    r = s.post(f"{B}/portal/chaser/import", json={"csv": csv, "chase": False}).json()
    assert r["imported"] == 2
    for n in ("c1", "c2"):
        inv = db.chase_invoices.find_one({"invoice_number": f"{TAG}-{n}"})
        assert inv["status"] == "Paused" and inv["pause_reason"] == "Saved without chasing"
        assert sends(inv["_id"], ["Scheduled", "Waiting"]) == []


# J3: reminder times in the client's timezone
def test_j3_local_send_hour(s):
    st = s.get(f"{B}/portal/chaser/settings").json()
    assert "send_hour" in st and st["timezone"]
    r = s.put(f"{B}/portal/chaser/settings", json={"schedule": st["schedule"], "steps": st["steps"], "send_hour": 9})
    assert r.status_code == 200 and r.json()["send_hour"] == 9
    due = date.today() + timedelta(days=30)
    inv = s.post(f"{B}/portal/chaser", json=inv_body("j3", due)).json()
    first = sorted(sends(inv["id"], ["Scheduled", "Waiting"]), key=lambda x: x["step_index"])[0]
    local = first["planned_at"].replace(tzinfo=timezone.utc).astimezone(ZoneInfo(st["timezone"]))
    assert (local.hour, local.minute) == (9, 0)
    assert first.get("local") is True


def test_j3_legacy_queue_never_moves_earlier(s):
    inv = s.post(f"{B}/portal/chaser", json=inv_body("j3b", date.today() + timedelta(days=30))).json()
    first = sorted(sends(inv["id"], ["Scheduled"]), key=lambda x: x["step_index"])[0]
    late = first["planned_at"] + timedelta(hours=7)
    db.inv_sends.update_one({"_id": first["_id"]}, {"$set": {"planned_at": late, "due_at": late}, "$unset": {"local": ""}})
    st = s.get(f"{B}/portal/chaser/settings").json()
    s.put(f"{B}/portal/chaser/settings", json={"schedule": st["schedule"], "steps": st["steps"], "send_hour": 6})
    again = [x for x in sends(inv["id"], ["Scheduled"]) if x["step_index"] == first["step_index"]][0]
    assert again["planned_at"] >= late


# J4: preview and send me a test
def test_j4_preview_and_test_send(s):
    pv = s.get(f"{B}/portal/chaser/settings/preview").json()
    assert len(pv) >= 1 and all("<html" in p["html"].lower() or "<table" in p["html"].lower() for p in pv)
    assert all("Stop these reminders" in p["html"] for p in pv) and "{" not in pv[0]["subject"]
    sent_before = db.inv_sends.count_documents({"client_id": s.cid, "status": "Sent"})
    tests_before = db.inv_tests.count_documents({"client_id": s.cid})
    r = s.post(f"{B}/portal/chaser/settings/test/1")
    if r.status_code == 200:
        assert r.json()["sent_to"] == EMAIL
        assert db.inv_tests.count_documents({"client_id": s.cid}) == tests_before + 1
    else:
        # The demo account's address is not deliverable; the failure must be honest and nothing is recorded.
        assert r.status_code == 422 and f"couldn't deliver the test to your account email, {EMAIL}" in r.json()["detail"]
        assert db.inv_tests.count_documents({"client_id": s.cid}) == tests_before
    assert db.inv_sends.count_documents({"client_id": s.cid, "status": "Sent"}) == sent_before
    assert s.post(f"{B}/portal/chaser/settings/test/99").status_code == 404


# J5: customer reply pauses chasing
def test_j5_reply_pauses_and_forwards(s):
    from connect import address
    from inbound import ingest
    inv = s.post(f"{B}/portal/chaser", json=inv_body("j5", date.today() + timedelta(days=20))).json()
    tag = uuid.uuid4().hex[:16]
    db.chase_invoices.update_one({"_id": inv["id"]}, {"$set": {"reply_tag": tag}})
    m = EmailMessage()
    m["From"], m["To"], m["Subject"] = "Pat Rivera <p24-j5@example.com>", address("chaser", tag), "Re: Invoice reminder"
    m["Message-ID"] = f"<{uuid.uuid4().hex}@example.com>"
    m.set_content("We paid this by check last Friday.")
    res = run(ingest(m.as_bytes(), source="test"))
    assert res["action"] == "chaser_reply", res
    doc = db.chase_invoices.find_one({"_id": inv["id"]})
    assert doc["status"] == "Paused" and doc["pause_reason"] == "Customer replied"
    assert "paid this by check" in doc["last_reply"]["text"]
    assert sends(inv["id"], ["Scheduled", "Waiting"]) == []
    assert db.notifications.find_one({"client_id": s.cid, "kind": "invoice_reply", "link": {"$regex": inv["id"]}})
    assert run(ingest(m.as_bytes(), source="test"))["action"] in ("duplicate", "ignored")
    got = s.get(f"{B}/portal/chaser/{inv['id']}").json()
    assert got["last_reply"]["from"] == "p24-j5@example.com"


def test_j5_auto_reply_does_not_pause(s):
    from connect import address
    from inbound import ingest
    inv = s.post(f"{B}/portal/chaser", json=inv_body("j5b", date.today() + timedelta(days=20))).json()
    tag = uuid.uuid4().hex[:16]
    db.chase_invoices.update_one({"_id": inv["id"]}, {"$set": {"reply_tag": tag}})
    m = EmailMessage()
    m["From"], m["To"], m["Subject"] = "p24-j5b@example.com", address("chaser", tag), "Out of office"
    m["Message-ID"], m["Auto-Submitted"] = f"<{uuid.uuid4().hex}@example.com>", "auto-replied"
    m.set_content("I am away.")
    run(ingest(m.as_bytes(), source="test"))
    assert db.chase_invoices.find_one({"_id": inv["id"]})["status"] == "Open"


# J6: unsubscribe per customer address
def test_j6_unsubscribe(s):
    email = f"p24-unsub-{uuid.uuid4().hex[:5]}@example.com"
    a = s.post(f"{B}/portal/chaser", json=inv_body("j6a", date.today() + timedelta(days=20), email=email)).json()
    b = s.post(f"{B}/portal/chaser", json=inv_body("j6b", date.today() + timedelta(days=40), email=email)).json()
    token = db.chase_invoices.find_one({"_id": a["id"]})["claim_token"]
    r = requests.post(f"{B}/public/invoices/{token}/unsubscribe")
    assert r.status_code == 200 and "won't get any more payment reminders" in r.json()["message"]
    for iid in (a["id"], b["id"]):
        doc = db.chase_invoices.find_one({"_id": iid})
        assert doc["status"] == "Paused" and doc["pause_reason"] == "Customer unsubscribed"
        assert sends(iid, ["Scheduled", "Waiting"]) == []
    assert s.post(f"{B}/portal/chaser/{a['id']}/status", json={"action": "resume"}).status_code == 409
    c = s.post(f"{B}/portal/chaser", json=inv_body("j6c", date.today() + timedelta(days=20), email=email)).json()
    assert c["status"] == "Paused" and c["pause_reason"] == "Customer unsubscribed"
    assert requests.post(f"{B}/public/invoices/{token}/unsubscribe").status_code == 200


# J7: bounce pauses chasing
def test_j7_bounce_pauses(s):
    from inbound import handle_bounce
    inv = s.post(f"{B}/portal/chaser", json=inv_body("j7", date.today() + timedelta(days=20))).json()
    first = sorted(sends(inv["id"], ["Scheduled"]), key=lambda x: x["step_index"])[0]
    mid = f"<{uuid.uuid4().hex}@fieldwork>"
    db.inv_sends.update_one({"_id": first["_id"]}, {"$set": {"status": "Sent", "message_id": mid}})
    run(handle_bounce({"message_id": mid, "recipient": "p24-j7@example.com", "reason": "550 no such user"}))
    doc = db.chase_invoices.find_one({"_id": inv["id"]})
    assert doc["status"] == "Paused" and doc["pause_reason"] == "Email bounced, check the address"
    assert sends(inv["id"], ["Scheduled", "Waiting"]) == []


# J8: pause all and resume all
def test_j8_pause_all_resume_all(s):
    inv = s.post(f"{B}/portal/chaser", json=inv_body("j8", date.today() + timedelta(days=20))).json()
    mine = s.post(f"{B}/portal/chaser", json=inv_body("j8b", date.today() + timedelta(days=20), chase=False)).json()
    assert s.post(f"{B}/portal/chaser/pause-all").json()["paused"] >= 1
    assert s.get(f"{B}/portal/chaser/settings").json()["paused_all"] is True
    assert db.chase_invoices.count_documents({"client_id": s.cid, "status": "Open"}) == 0
    assert sends(inv["id"], ["Scheduled", "Waiting"]) == []
    new = s.post(f"{B}/portal/chaser", json=inv_body("j8c", date.today() + timedelta(days=20))).json()
    assert new["status"] == "Paused" and new["pause_reason"] == "All chasing is paused"
    assert s.post(f"{B}/portal/chaser/{inv['id']}/status", json={"action": "resume"}).status_code == 409
    held = s.get(f"{B}/portal/chaser/{inv['id']}/plan").json()
    assert held["held"] == "All chasing is paused" and held["count"] == 0 and "Resume all chasing first" in held["message"]
    p = s.get(f"{B}/portal/chaser/resume-all/plan").json()
    assert p["count"] >= 2 and "will start chasing again" in p["message"]
    assert s.post(f"{B}/portal/chaser/resume-all").json()["resumed"] >= 2
    assert db.chase_invoices.find_one({"_id": inv["id"]})["status"] == "Open"
    assert len(sends(inv["id"], ["Scheduled", "Waiting"])) >= 1
    assert db.chase_invoices.find_one({"_id": mine["id"]})["pause_reason"] == "Saved without chasing"


# J9: FAQ answer updated in the prerendered page
def test_j9_faq_answer():
    html = requests.get(B.rsplit("/api", 1)[0] + "/faq").text
    assert "save without chasing" in html.lower() and "pause all chasing" in html.lower() and "unsubscribe link" in html
    import re
    text = re.sub(r"<script.*?</script>", "", html, flags=re.S)
    assert "\u2014" not in text and "\u2013" not in text
