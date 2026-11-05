# Phase 25: Lead Follow-up stop-on-reply and confirmation, Appointment Reminders pause-on-reply and confirmation. Run serially.
import asyncio
import os
import re
import sys
import uuid
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage

import pytest
import requests
from dotenv import load_dotenv
from pymongo import MongoClient

sys.path.insert(0, "/app/backend")
load_dotenv("/app/backend/.env")
load_dotenv("/app/frontend/.env")
SITE = os.environ["REACT_APP_BACKEND_URL"].rstrip("/")
B = SITE + "/api"
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
EMAIL, PW = "maya@northsidedental.co", "Northside-Demo-2026"
TAG = f"p25{uuid.uuid4().hex[:6]}"
LOOP = asyncio.new_event_loop()


def run(coro):
    return LOOP.run_until_complete(coro)


@pytest.fixture(scope="module")
def s():
    u = db.users.find_one({"email": EMAIL})
    seq = db.sequences.find_one({"client_id": u["_id"]})
    was_on = bool(seq and seq.get("on"))
    sess = requests.Session()
    assert sess.post(f"{B}/auth/login", json={"email": EMAIL, "password": PW}).status_code == 200
    sess.cid = u["_id"]
    sess.sid = sess.get(f"{B}/portal/sequences").json()[0]["id"]
    yield sess
    lids = [x["_id"] for x in db.seq_leads.find({"client_id": u["_id"], "email": {"$regex": f"^{TAG}"}})]
    db.seq_sends.delete_many({"lead_id": {"$in": lids}})
    db.seq_replies.delete_many({"lead_id": {"$in": lids}})
    db.seq_leads.delete_many({"_id": {"$in": lids}})
    aids = [x["_id"] for x in db.appointments.find({"client_id": u["_id"], "customer_name": {"$regex": f"^{TAG}"}})]
    db.appt_sends.delete_many({"appt_id": {"$in": aids}})
    db.appt_replies.delete_many({"appt_id": {"$in": aids}})
    db.appointments.delete_many({"_id": {"$in": aids}})
    db.sequences.update_one({"client_id": u["_id"]}, {"$set": {"on": was_on}})


def seq_on(s, on=True):
    assert s.post(f"{B}/portal/sequences/{s.sid}/state", json={"on": on}).status_code == 200


def mail(to, body="Yes, Tuesday works for us.", auto=False):
    m = EmailMessage()
    m["From"], m["To"], m["Subject"] = f"Pat Rivera <{TAG}-from@example.com>", to, "Re: your email"
    m["Message-ID"] = f"<{uuid.uuid4().hex}@example.com>"
    if auto:
        m["Auto-Submitted"] = "auto-replied"
    m.set_content(body)
    return m.as_bytes()


def later(hours):
    return (datetime.now(timezone.utc) + timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%S+00:00")


# ---------- Lead Follow-up ----------
def test_lf_plan_off_is_held_and_writes_nothing(s):
    seq_on(s, False)
    before = db.seq_leads.count_documents({"client_id": s.cid})
    p = s.post(f"{B}/portal/sequences/plan", json={"email": f"{TAG}-a@example.com"}).json()
    assert p["held"] and "Off" in p["message"]
    assert db.seq_leads.count_documents({"client_id": s.cid}) == before


def test_lf_plan_on_says_when(s):
    seq_on(s, True)
    p = s.post(f"{B}/portal/sequences/plan", json={"email": f"{TAG}-a@example.com"}).json()
    assert p["held"] is None and p["message"].startswith(f"First email goes to {TAG}-a@example.com")
    assert p["steps"] and all(st["when"] == "Right away" or re.search(r"[AP]M [A-Z]{2,5}$", st["when"]) for st in p["steps"])


def test_lf_add_without_followups_then_start(s):
    seq_on(s, True)
    r = s.post(f"{B}/portal/sequences/{s.sid}/leads", json={"name": "Ann Lee", "email": f"{TAG}-b@example.com", "start": False})
    assert r.status_code == 201, r.text
    lead = r.json()
    assert lead["status"] == "Not started" and lead["steps"] == []
    assert db.seq_sends.count_documents({"lead_id": lead["id"]}) == 0
    started = s.post(f"{B}/portal/sequence-leads/{lead['id']}/start").json()
    assert started["status"] == "Active" and len(started["steps"]) >= 1
    assert s.post(f"{B}/portal/sequence-leads/{lead['id']}/start").status_code == 409


def test_lf_add_without_followups_allowed_while_off(s):
    seq_on(s, False)
    r = s.post(f"{B}/portal/sequences/{s.sid}/leads", json={"name": "Off Lead", "email": f"{TAG}-off@example.com", "start": False})
    assert r.status_code == 201 and r.json()["status"] == "Not started"
    assert s.post(f"{B}/portal/sequences/{s.sid}/leads", json={"name": "Off 2", "email": f"{TAG}-off2@example.com", "start": True}).status_code == 409
    seq_on(s, True)


def test_lf_reply_stops_sequence_and_forwards(s):
    from connect import address
    from inbound import ingest
    seq_on(s, True)
    lead = s.post(f"{B}/portal/sequences/{s.sid}/leads", json={"name": "Pat Rivera", "email": f"{TAG}-c@example.com"}).json()
    tag = uuid.uuid4().hex[:16]
    db.seq_leads.update_one({"_id": lead["id"]}, {"$set": {"reply_tag": tag}})
    raw = mail(address("followup", tag))
    res = run(ingest(raw, source="test"))
    assert res["action"] == "followup_reply", res
    doc = db.seq_leads.find_one({"_id": lead["id"]})
    assert doc["status"] == "Replied" and "Tuesday works" in doc["last_reply"]["text"]
    assert db.seq_sends.count_documents({"lead_id": lead["id"], "status": {"$in": ["Scheduled", "Waiting"]}}) == 0
    assert db.notifications.find_one({"client_id": s.cid, "kind": "lead_reply", "text": {"$regex": "Pat Rivera"}})
    assert run(ingest(raw, source="test"))["action"] in ("duplicate", "ignored")
    out = s.get(f"{B}/portal/sequence-leads/{lead['id']}").json()
    assert out["last_reply"]["from"] == f"{TAG}-from@example.com"


def test_lf_auto_reply_ignored(s):
    from connect import address
    from inbound import ingest
    lead = s.post(f"{B}/portal/sequences/{s.sid}/leads", json={"name": "Auto", "email": f"{TAG}-d@example.com"}).json()
    tag = uuid.uuid4().hex[:16]
    db.seq_leads.update_one({"_id": lead["id"]}, {"$set": {"reply_tag": tag}})
    run(ingest(mail(address("followup", tag), "I am out of the office.", auto=True), source="test"))
    assert db.seq_leads.find_one({"_id": lead["id"]})["status"] == "Active"


def test_lf_mark_replied_still_works(s):
    lead = s.post(f"{B}/portal/sequences/{s.sid}/leads", json={"name": "Manual", "email": f"{TAG}-e@example.com"}).json()
    r = s.post(f"{B}/portal/sequence-leads/{lead['id']}/status", json={"status": "Replied"}).json()
    assert r["status"] == "Replied"


def test_lf_preview_and_step_tests(s):
    pv = s.get(f"{B}/portal/sequences/{s.sid}/preview").json()
    assert len(pv) >= 1 and all("unsubscribe" in p["html"].lower() for p in pv) and "{first_name}" not in pv[0]["html"]
    assert s.post(f"{B}/portal/sequences/{s.sid}/test/99").status_code == 404
    r = s.post(f"{B}/portal/sequences/{s.sid}/test/{len(pv)}")
    assert r.status_code in (200, 402, 429), r.text
    if r.status_code == 200:
        assert r.json()["last_test"]["to"] == EMAIL


def test_lf_existing_enrollment_not_reprocessed(s):
    other = db.seq_sends.find_one({"client_id": s.cid, "status": "Waiting", "lead_id": {"$not": re.compile(TAG)}})
    s.post(f"{B}/portal/sequences/plan", json={"email": f"{TAG}-z@example.com"})
    s.post(f"{B}/portal/sequences/{s.sid}/leads", json={"name": "Zed", "email": f"{TAG}-z@example.com"})
    if other:
        again = db.seq_sends.find_one({"_id": other["_id"]})
        assert again["status"] == other["status"] and again.get("due_at") == other.get("due_at")


# ---------- Appointment Reminders ----------
def appt(s, n, hours=72, email=True, **kw):
    body = {"customer_name": f"{TAG} {n}", "customer_email": f"{TAG}-{n}@example.com" if email else "", "start": later(hours), **kw}
    r = s.post(f"{B}/portal/appointments", json=body)
    assert r.status_code == 201, r.text
    return r.json()


def test_ar_plan_writes_nothing_and_explains_skips(s):
    before = db.appointments.count_documents({"client_id": s.cid})
    p = s.post(f"{B}/portal/appointments/plan", json={"customer_email": f"{TAG}@example.com", "start": later(72)}).json()
    assert p["count"] >= 1 and p["message"].startswith(f"First reminder goes to {TAG}@example.com on ")
    near = s.post(f"{B}/portal/appointments/plan", json={"customer_email": f"{TAG}@example.com", "start": later(5)}).json()
    assert "already past and will be skipped" in near["message"] or near["count"] == len(near["steps"])
    none = s.post(f"{B}/portal/appointments/plan", json={"customer_email": "", "start": later(72)}).json()
    assert none["count"] == 0 and "no customer email" in none["message"]
    assert db.appointments.count_documents({"client_id": s.cid}) == before


def test_ar_save_without_reminders_then_schedule(s):
    a = appt(s, "a", remind=False)
    assert a["pause_reason"] == "Saved without reminders"
    assert db.appt_sends.count_documents({"appt_id": a["id"], "status": "Scheduled"}) == 0
    assert s.get(f"{B}/portal/appointments/{a['id']}/plan").json()["count"] >= 1
    r = s.post(f"{B}/portal/appointments/{a['id']}/resume").json()
    assert r["pause_reason"] is None
    assert db.appt_sends.count_documents({"appt_id": a["id"], "status": "Scheduled"}) >= 1


def test_ar_schedule_reminders_default(s):
    a = appt(s, "b")
    assert a["pause_reason"] is None and db.appt_sends.count_documents({"appt_id": a["id"], "status": "Scheduled"}) >= 1


def test_ar_csv_preview_then_import_without_reminders(s):
    day = (datetime.now(timezone.utc) + timedelta(days=4)).strftime("%Y-%m-%d")
    csv = (f"name,email,date,time\n{TAG} c1,{TAG}-c1@example.com,{day},10:00\n{TAG} c2,,{day},11:00\n{TAG} bad,x,2001-01-01,10:00\n")
    before = db.appointments.count_documents({"client_id": s.cid})
    p = s.post(f"{B}/portal/appointments/import/preview", json={"csv": csv}).json()
    assert (p["ready"], p["with_reminders"], p["no_email"], p["skipped"]) == (2, 1, 1, 1), p
    assert db.appointments.count_documents({"client_id": s.cid}) == before
    r = s.post(f"{B}/portal/appointments/import", json={"csv": csv, "remind": False}).json()
    assert r["imported"] == 2
    a = db.appointments.find_one({"customer_name": f"{TAG} c1"})
    assert a["pause_reason"] == "Saved without reminders" and db.appt_sends.count_documents({"appt_id": a["_id"], "status": "Scheduled"}) == 0


def test_ar_reply_pauses_and_forwards(s):
    from connect import address
    from inbound import ingest
    a = appt(s, "d")
    tag = uuid.uuid4().hex[:16]
    db.appointments.update_one({"_id": a["id"]}, {"$set": {"reply_tag": tag}})
    raw = mail(address("remind", tag), "Can we move to 3pm?")
    res = run(ingest(raw, source="test"))
    assert res["action"] == "appt_reply", res
    doc = db.appointments.find_one({"_id": a["id"]})
    assert doc["pause_reason"] == "Customer replied" and "3pm" in doc["last_reply"]["text"]
    assert db.appt_sends.count_documents({"appt_id": a["id"], "status": "Scheduled"}) == 0
    assert db.notifications.find_one({"client_id": s.cid, "kind": "appt_reply", "link": {"$regex": a["id"]}})
    assert run(ingest(raw, source="test"))["action"] in ("duplicate", "ignored")
    s.put(f"{B}/portal/appointments/settings", json={**{k: v for k, v in s.get(f"{B}/portal/appointments/settings").json().items()
                                                         if k in ("offsets", "subject", "body", "booking_link", "keyword")}})
    assert db.appt_sends.count_documents({"appt_id": a["id"], "status": "Scheduled"}) == 0


def test_ar_auto_reply_ignored(s):
    from connect import address
    from inbound import ingest
    a = appt(s, "e")
    tag = uuid.uuid4().hex[:16]
    db.appointments.update_one({"_id": a["id"]}, {"$set": {"reply_tag": tag}})
    run(ingest(mail(address("remind", tag), "Out of office", auto=True), source="test"))
    assert not db.appointments.find_one({"_id": a["id"]}).get("pause_reason")


def test_ar_bounce_still_stops(s):
    from inbound import handle_bounce
    a = appt(s, "f")
    send = db.appt_sends.find_one({"appt_id": a["id"], "status": "Scheduled"})
    mid = f"<{uuid.uuid4().hex}@fieldwork>"
    db.appt_sends.update_one({"_id": send["_id"]}, {"$set": {"status": "Sent", "message_id": mid}})
    run(handle_bounce({"message_id": mid, "recipient": f"{TAG}-f@example.com", "reason": "550 no such user"}))
    assert db.appt_sends.count_documents({"appt_id": a["id"], "status": "Scheduled"}) == 0


def test_ar_settings_report_feed_ack(s):
    assert "feed_ack" in s.get(f"{B}/portal/appointments/settings").json()


# ---------- claims ----------
def test_claims_faq_and_catalog():
    from tool_catalog import BY_SLUG
    assert any("lead replies" in p for p in BY_SLUG["lead-follow-up"]["points"])
    assert any("reply pauses" in p for p in BY_SLUG["appointment-reminders"]["points"])
    html = requests.get(f"{SITE}/faq").text
    text = re.sub(r"<script.*?</script>", "", html, flags=re.S)
    assert "Start follow-ups or Add without follow-ups" in text and "Schedule reminders or Save without reminders" in text
    assert "out-of-office" in text.lower() and "\u2014" not in text and "\u2013" not in text
