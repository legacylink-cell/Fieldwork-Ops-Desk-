# Phase 31: Support Triage threads, sent copies, BCC, Reply-To, bounces, customer answers. Uses the preview-only mail capture
# (every recipient on capture.fieldwork.test is stored in db.mail_capture, never sent) and a temporary test client. Cleans up after itself.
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
TAG = f"tscheckp31-{SFX}"
ADDR = f"support+{TAG}@fieldworkopsdesk.com"
CLIENT = f"tscheck-p31-client-{SFX}@{CAP}"
CUST = f"tscheck-p31-cust-{SFX}@{CAP}"


def login(e, p):
    s = requests.Session()
    r = s.post(f"{BASE}/auth/login", json={"email": e, "password": p})
    assert r.status_code == 200, r.text
    return s


def raw(subject, body, frm=f"Casey Cust <{CUST}>", extra="", mid=None):
    mid = mid or f"tscheck-p31-{uuid.uuid4().hex[:10]}@{CAP}"
    return mid, (f"Message-ID: <{mid}>\r\nFrom: {frm}\r\nTo: {ADDR}\r\nDelivered-To: {ADDR}\r\n{extra}"
                 f"Subject: {subject}\r\nDate: Mon, 16 Nov 2026 09:00:00 -0500\r\nContent-Type: text/plain; charset=utf-8\r\n\r\n{body}\r\n")


def dsn(orig_mid, rcpt):
    b = "XXBOUNDARY"
    return (f"Message-ID: <tscheck-p31-dsn-{uuid.uuid4().hex[:8]}@mx.example>\r\nFrom: Mail Delivery Subsystem <mailer-daemon@googlemail.com>\r\n"
            f"To: hello@fieldworkopsdesk.com\r\nSubject: Delivery Status Notification (Failure)\r\nMIME-Version: 1.0\r\n"
            f"Content-Type: multipart/report; report-type=delivery-status; boundary=\"{b}\"\r\n\r\n--{b}\r\nContent-Type: text/plain\r\n\r\n"
            f"Address not found\r\n--{b}\r\nContent-Type: message/delivery-status\r\n\r\nReporting-MTA: dns; googlemail.com\r\n\r\n"
            f"Final-Recipient: rfc822; {rcpt}\r\nAction: failed\r\nStatus: 5.1.1\r\nDiagnostic-Code: smtp; 550 5.1.1 The email account that you tried to reach does not exist\r\n"
            f"\r\n--{b}\r\nContent-Type: text/rfc822-headers\r\n\r\nMessage-ID: <{orig_mid}>\r\nSubject: Re: x\r\n\r\n--{b}--\r\n")


@pytest.fixture(scope="module")
def env():
    adm = login("admin@fieldwork.co", "Fieldwork-Admin-2026")
    uid, pw = f"user_tscheckp31{SFX}", "Tscheck-P31-pass!"
    now = datetime.now(timezone.utc).isoformat()
    db.users.insert_one({"_id": uid, "email": CLIENT, "name": "Pat", "company": "Tscheck Dental", "role": "client", "password_hash": hash_password(pw),
                         "is_test": True, "created_env": "preview", "created_at": now, "email_verified": True, "business": {"business_name": "Tscheck Dental", "timezone": "America/New_York"},
                         "tools": {"support-triage": {"status": "active", "source": "comp", "updated_at": now}}})
    db.triage_settings.insert_one({"_id": uid, "tag": TAG, "alerts_on": False, "created_at": now})
    c = login(CLIENT, pw)
    yield {"adm": adm, "c": c, "uid": uid}
    ids = [m["_id"] for m in db.triage_msgs.find({"client_id": uid}, {"_id": 1})]
    db.triage_msgs.delete_many({"client_id": uid})
    db.trash.delete_many({"client_id": uid})
    db.triage_answers.delete_many({"_id": {"$regex": f"^{uid}:"}})
    db.triage_settings.delete_one({"_id": uid})
    db.notifications.delete_many({"client_id": uid})
    db.users.delete_one({"_id": uid})
    db.mail_capture.delete_many({"$or": [{"to": {"$regex": f"{SFX}@{CAP}$"}}, {"bcc": {"$regex": f"{SFX}@{CAP}$"}}]})
    db.bounces.delete_many({"recipient": {"$regex": f"{SFX}@{CAP}$"}})
    db.mailer_state.update_one({"_id": "send"}, {"$unset": {"last_error_to": ""}})
    assert ids is not None


def inject(adm, r):
    for _ in range(3):
        res = adm.post(f"{BASE}/admin/triage/inject", json={"raw": r}, timeout=180)
        if res.status_code != 429:
            break
        time.sleep(20)
    assert res.status_code == 200, res.text
    return res.json()


def get(c, mid):
    return c.get(f"{BASE}/portal/triage/messages/{mid}").json()


def captured(mid):
    return db.mail_capture.find_one({"message_id": mid})


def test_send_reply_stores_thread_bcc_reply_to_and_headers(env):
    orig, r = raw("Do you open on Saturdays?", "Hi, are you open this Saturday morning?")
    j = inject(env["adm"], r)
    assert j["action"] == "triaged"
    mid = j["id"]
    text = "Hi Casey,\n\nYes, we are open Saturday 9 to 1.\n\nPat"
    m = env["c"].post(f"{BASE}/portal/triage/messages/{mid}/reply", json={"draft": text}).json()
    sent = [e for e in m["thread"] if e["kind"] == "sent"]
    assert len(sent) == 1 and sent[0]["status"] == "Sent" and sent[0]["to"] == CUST and sent[0]["bcc"] == CLIENT and m["marker"] == "Sent"
    cap = captured(sent[0]["message_id"])
    assert cap and cap["text"] == text == sent[0]["text"] and cap["bcc"] == CLIENT and cap["subject"] == sent[0]["subject"] == "Re: Do you open on Saturdays?"
    assert cap["headers"]["Reply-To"] == ADDR and cap["headers"]["In-Reply-To"] == f"<{orig}>"
    env["mid"], env["orig"], env["sent1"] = mid, orig, sent[0]["message_id"]


def test_send_failure_adds_no_entry(env):
    _, r = raw("Need a new appointment", "Can I book for next week?", frm=f"Fay Fail <fail-{SFX}@{CAP}>")
    mid = inject(env["adm"], r)["id"]
    res = env["c"].post(f"{BASE}/portal/triage/messages/{mid}/reply", json={"draft": "Hi Fay, yes."})
    assert res.status_code >= 400
    m = get(env["c"], mid)
    assert m["status"] == "Open" and m["thread"] == [] and m["marker"] is None


def test_answer_by_in_reply_to_attaches_reopens_drafts_and_forwards(env):
    amid, r = raw("Re: Do you open on Saturdays?", "Great, can I bring my daughter too?", extra=f"In-Reply-To: <{env['sent1']}>\r\nReferences: <{env['orig']}> <{env['sent1']}>\r\n")
    j = inject(env["adm"], r)
    assert j["action"] == "thread_reply" and j["id"] == env["mid"], j
    m = get(env["c"], env["mid"])
    assert m["status"] == "Open" and m["marker"] == "New reply" and m["draft"] and m["thread"][-1]["kind"] == "answer"
    fwd = db.mail_capture.find_one({"to": CLIENT, "subject": {"$regex": "^Reply from"}})
    assert fwd and fwd["headers"]["Reply-To"] == CUST
    assert inject(env["adm"], r)["action"] == "duplicate"
    assert sum(e["kind"] == "answer" for e in get(env["c"], env["mid"])["thread"]) == 1
    env["answer1"] = amid


def test_follow_up_threads_to_latest_customer_message(env):
    m = env["c"].post(f"{BASE}/portal/triage/messages/{env['mid']}/reply", json={"draft": "Hi Casey,\n\nOf course, bring her along.\n\nPat"}).json()
    sent = [e for e in m["thread"] if e["kind"] == "sent"]
    assert len(sent) == 2 and m["marker"] == "Sent"
    cap = captured(sent[1]["message_id"])
    assert cap["headers"]["In-Reply-To"] == f"<{env['answer1']}>" and env["orig"] in cap["headers"]["References"]
    env["sent2"] = sent[1]["message_id"]


def test_references_only_and_subject_fallback_and_unrelated(env):
    _, r = raw("Re: Do you open on Saturdays?", "One more thing, is parking free?", extra=f"References: <{env['sent2']}>\r\n")
    assert inject(env["adm"], r)["id"] == env["mid"]
    _, r = raw("RE: Do you open on Saturdays?", "Also, do you take new patients?")
    assert inject(env["adm"], r)["id"] == env["mid"]
    _, r = raw("Re: Do you open on Saturdays?", "Who are you?", frm=f"Other Person <other-{SFX}@{CAP}>")
    j = inject(env["adm"], r)
    assert j["action"] == "triaged" and j["id"] != env["mid"]
    _, r = raw("Billing question", "Why was I charged twice?")
    j = inject(env["adm"], r)
    assert j["action"] == "triaged" and j["id"] != env["mid"]


def test_out_of_office_joins_thread_without_reopening(env):
    env["c"].patch(f"{BASE}/portal/triage/messages/{env['mid']}", json={"status": "Done"})
    n = len(get(env["c"], env["mid"])["thread"])
    _, r = raw("Automatic reply: Re: Do you open on Saturdays?", "I am out until Monday.", extra=f"Auto-Submitted: auto-replied\r\nIn-Reply-To: <{env['sent2']}>\r\n")
    j = inject(env["adm"], r)
    assert j["action"] == "thread_reply"
    m = get(env["c"], env["mid"])
    assert m["status"] == "Done" and len(m["thread"]) == n + 1 and m["thread"][-1]["auto"] is True
    _, r = raw("Out of office: Re: Do you open on Saturdays?", "Back next week.")
    j = inject(env["adm"], r)
    m = get(env["c"], env["mid"])
    assert j["action"] == "thread_reply" and m["status"] == "Done" and len(m["thread"]) == n + 2


def test_sent_draft_is_cleared(env):
    assert get(env["c"], env["mid"])["draft"] != "Hi Casey,\n\nOf course, bring her along.\n\nPat"
    inject(env["adm"], dsn(env["sent2"], CLIENT))


def test_bounce_marks_not_delivered_reopens_and_tells_client(env):
    m = get(env["c"], env["mid"])
    assert m["status"] == "Done", "a bounced BCC copy must not reopen"
    j = inject(env["adm"], dsn(env["sent2"], CUST))
    assert j["action"] == "bounce" and "triage" in j["matched"]
    m = get(env["c"], env["mid"])
    s2 = [e for e in m["thread"] if e.get("message_id") == env["sent2"]][0]
    assert s2["status"] == "Not delivered" and s2["reason"] == "The email address doesn't exist." and m["status"] == "Open" and m["marker"] == "Not delivered"
    note = db.mail_capture.find_one({"to": CLIENT, "subject": {"$regex": "^Your reply to .* was not delivered$"}})
    assert note and "/portal/triage?open=" in note["text"]


def test_legacy_reply_shows_saved_copy(env):
    lid = uuid.uuid4().hex
    db.triage_msgs.insert_one({"_id": lid, "client_id": env["uid"], "message_id": f"tscheck-p31-legacy-{SFX}", "from_name": "Old", "from_email": CUST,
                               "subject": "Old question", "body": "Old body", "received_at": "2026-10-01T10:00:00+00:00", "category": "Question",
                               "priority": "Normal", "summary": "Old", "draft": "Old reply text", "status": "Done", "replied_at": "2026-10-01T11:00:00+00:00",
                               "reply_message_id": f"tscheck-p31-legacy-sent-{SFX}", "reply_count": 1, "processed": True})
    m = get(env["c"], lid)
    assert m["status"] == "Done" and m["thread"][0]["legacy"] and m["thread"][0]["text"] == "Old reply text" and m["marker"] == "Sent"
    assert db.triage_msgs.find_one({"_id": lid}).get("thread") is None


def test_isolation_other_client_cannot_read_thread(env):
    ns = login("maya@northsidedental.co", "Northside-Demo-2026")
    assert ns.get(f"{BASE}/portal/triage/messages/{env['mid']}").status_code == 404
    assert env["mid"] not in {m["id"] for m in ns.get(f"{BASE}/portal/triage/messages").json()}


def test_openapi_has_thread_fields():
    spec = requests.get(f"{BASE}/openapi.json").json()
    props = spec["components"]["schemas"]["MsgOut"]["properties"]
    assert "thread" in props and "marker" in props
