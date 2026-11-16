# Phase 31 extra edge cases (iteration 43): repeat bounce, legacy bounce + reply after legacy, BCC-copy bounce note, OOO by subject only,
# answer to an older sent id, cross-client reply/patch isolation, no long dashes in new copy. Uses the capture stub and a temporary client.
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
TAG = f"tscheckp31e-{SFX}"
ADDR = f"support+{TAG}@fieldworkopsdesk.com"
CLIENT = f"tscheck-p31e-client-{SFX}@{CAP}"
CUST = f"tscheck-p31e-cust-{SFX}@{CAP}"


def login(e, p):
    s = requests.Session()
    r = s.post(f"{BASE}/auth/login", json={"email": e, "password": p})
    assert r.status_code == 200, r.text
    return s


def raw(subject, body, frm=f"Casey Cust <{CUST}>", extra="", mid=None):
    mid = mid or f"tscheck-p31e-{uuid.uuid4().hex[:10]}@{CAP}"
    return mid, (f"Message-ID: <{mid}>\r\nFrom: {frm}\r\nTo: {ADDR}\r\nDelivered-To: {ADDR}\r\n{extra}"
                 f"Subject: {subject}\r\nDate: Mon, 16 Nov 2026 09:00:00 -0500\r\nContent-Type: text/plain; charset=utf-8\r\n\r\n{body}\r\n")


def dsn(orig_mid, rcpt):
    b = "XXBOUNDARY"
    return (f"Message-ID: <tscheck-p31e-dsn-{uuid.uuid4().hex[:8]}@mx.example>\r\nFrom: Mail Delivery Subsystem <mailer-daemon@googlemail.com>\r\n"
            f"To: hello@fieldworkopsdesk.com\r\nSubject: Delivery Status Notification (Failure)\r\nMIME-Version: 1.0\r\n"
            f"Content-Type: multipart/report; report-type=delivery-status; boundary=\"{b}\"\r\n\r\n--{b}\r\nContent-Type: text/plain\r\n\r\n"
            f"Address not found\r\n--{b}\r\nContent-Type: message/delivery-status\r\n\r\nReporting-MTA: dns; googlemail.com\r\n\r\n"
            f"Final-Recipient: rfc822; {rcpt}\r\nAction: failed\r\nStatus: 5.1.1\r\nDiagnostic-Code: smtp; 550 5.1.1 The email account that you tried to reach does not exist\r\n"
            f"\r\n--{b}\r\nContent-Type: text/rfc822-headers\r\n\r\nMessage-ID: <{orig_mid}>\r\nSubject: Re: x\r\n\r\n--{b}--\r\n")


@pytest.fixture(scope="module")
def env():
    adm = login("admin@fieldwork.co", "Fieldwork-Admin-2026")
    uid, pw = f"user_tscheckp31e{SFX}", "Tscheck-P31e-pass!"
    now = datetime.now(timezone.utc).isoformat()
    db.users.insert_one({"_id": uid, "email": CLIENT, "name": "Pat", "company": "Tscheck Dental", "role": "client", "password_hash": hash_password(pw),
                         "is_test": True, "created_env": "preview", "created_at": now, "email_verified": True,
                         "business": {"business_name": "Tscheck Dental", "timezone": "America/Chicago"},
                         "tools": {"support-triage": {"status": "active", "source": "comp", "updated_at": now}}})
    db.triage_settings.insert_one({"_id": uid, "tag": TAG, "alerts_on": False, "created_at": now})
    c = login(CLIENT, pw)
    yield {"adm": adm, "c": c, "uid": uid}
    db.triage_msgs.delete_many({"client_id": uid})
    db.trash.delete_many({"client_id": uid})
    db.triage_answers.delete_many({"_id": {"$regex": f"^{uid}:"}})
    db.triage_settings.delete_one({"_id": uid})
    db.notifications.delete_many({"client_id": uid})
    db.users.delete_one({"_id": uid})
    db.mail_capture.delete_many({"$or": [{"to": {"$regex": f"{SFX}@{CAP}$"}}, {"bcc": {"$regex": f"{SFX}@{CAP}$"}}]})
    db.bounces.delete_many({"recipient": {"$regex": f"{SFX}@{CAP}$"}})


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


def notes(subject_re):
    return list(db.mail_capture.find({"to": CLIENT, "subject": {"$regex": subject_re}}))


def test_reply_and_repeat_bounce_sends_one_notice(env):
    orig, r = raw("Do you whiten teeth?", "Hello, do you offer whitening?")
    mid = inject(env["adm"], r)["id"]
    m = env["c"].post(f"{BASE}/portal/triage/messages/{mid}/reply", json={"draft": "Hi Casey,\n\nYes we do.\n\nPat"}).json()
    sent = m["thread"][-1]
    assert sent["bcc"] == CLIENT and "reply_to" not in sent and "bounce_detail" not in sent
    # BCC copy bounce: notes the copy, no reopen, no notice
    inject(env["adm"], dsn(sent["message_id"], CLIENT))
    m = get(env["c"], mid)
    assert m["status"] == "Done" and m["thread"][-1].get("copy_bounced") and m["marker"] == "Sent"
    assert notes("was not delivered$") == []
    inject(env["adm"], dsn(sent["message_id"], CUST))
    inject(env["adm"], dsn(sent["message_id"], CUST))
    m = get(env["c"], mid)
    assert m["status"] == "Open" and m["marker"] == "Not delivered" and m["thread"][-1]["status"] == "Not delivered"
    assert "bounce_detail" not in m["thread"][-1]
    n = notes("^Your reply to Casey Cust was not delivered$")
    assert len(n) == 1, f"expected one bounce notice, got {len(n)}"
    assert f"/portal/triage?open={mid}" in n[0]["text"]
    env["mid"], env["orig"], env["sent1"] = mid, orig, sent["message_id"]


def test_resend_after_bounce_and_answer_to_older_sent_id(env):
    m = env["c"].post(f"{BASE}/portal/triage/messages/{env['mid']}/reply", json={"draft": "Hi Casey,\n\nTrying again.\n\nPat"}).json()
    sent = [e for e in m["thread"] if e["kind"] == "sent"]
    assert len(sent) == 2 and m["marker"] == "Sent" and m["status"] == "Done"
    # customer answers the first (bounced) sent message id: still matches
    _, r = raw("Re: Do you whiten teeth?", "Thanks!", extra=f"In-Reply-To: <{env['sent1']}>\r\n")
    j = inject(env["adm"], r)
    assert j["action"] == "thread_reply" and j["id"] == env["mid"]
    m = get(env["c"], env["mid"])
    assert m["status"] == "Open" and m["marker"] == "New reply" and m["draft"]
    assert db.notifications.find_one({"client_id": env["uid"], "kind": "triage_reply", "link": f"/portal/triage?open={env['mid']}"})


def test_ooo_by_subject_only_joins_without_reopen(env):
    env["c"].patch(f"{BASE}/portal/triage/messages/{env['mid']}", json={"status": "Done"})
    before = get(env["c"], env["mid"])
    _, r = raw("Out of office: Re: Do you whiten teeth?", "Away until Monday.")
    j = inject(env["adm"], r)
    assert j["action"] == "thread_reply", j
    m = get(env["c"], env["mid"])
    assert m["status"] == "Done" and m["thread"][-1]["auto"] is True and m["draft"] == before["draft"] and m["marker"] != "New reply"


def test_legacy_bounce_then_reply_keeps_legacy_entry(env):
    lid = uuid.uuid4().hex
    lsent = f"tscheck-p31e-legacy-sent-{SFX}@{CAP}"
    db.triage_msgs.insert_one({"_id": lid, "client_id": env["uid"], "message_id": f"tscheck-p31e-legacy-{SFX}@{CAP}", "from_name": "Old", "from_email": CUST,
                               "subject": "Old question", "body": "Old body", "received_at": "2026-10-01T10:00:00+00:00", "category": "Question",
                               "priority": "Normal", "summary": "Old", "draft": "Old reply text", "status": "Done", "replied_at": "2026-10-01T11:00:00+00:00",
                               "reply_message_id": lsent, "reply_count": 1, "processed": True})
    m = get(env["c"], lid)
    assert m["thread"][0]["legacy"] and m["status"] == "Done" and m["marker"] == "Sent"
    j = inject(env["adm"], dsn(lsent, CUST))
    assert "triage" in j.get("matched", []), j
    m = get(env["c"], lid)
    assert m["status"] == "Open" and m["marker"] == "Not delivered" and m["thread"][0]["status"] == "Not delivered"
    # editing the draft must not change the legacy copy
    env["c"].patch(f"{BASE}/portal/triage/messages/{lid}", json={"draft": "New attempt text"})
    assert get(env["c"], lid)["thread"][0]["text"] == "Old reply text"
    m = env["c"].post(f"{BASE}/portal/triage/messages/{lid}/reply", json={"draft": "New attempt text"}).json()
    sent = [e for e in m["thread"] if e["kind"] == "sent"]
    assert len(sent) == 2 and sent[0]["legacy"] and sent[0]["text"] == "Old reply text" and sent[1]["text"] == "New attempt text"
    assert sent[0]["status"] == "Not delivered" and m["marker"] == "Sent"


def test_cross_client_reply_and_patch_404(env):
    ns = login("maya@northsidedental.co", "Northside-Demo-2026")
    assert ns.post(f"{BASE}/portal/triage/messages/{env['mid']}/reply", json={"draft": "x"}).status_code == 404
    assert ns.patch(f"{BASE}/portal/triage/messages/{env['mid']}", json={"status": "Done"}).status_code == 404


def test_new_copy_has_no_long_dashes(env):
    for d in db.mail_capture.find({"to": CLIENT}):
        assert "\u2014" not in (d.get("text") or "") + d["subject"] and "\u2013" not in (d.get("text") or "") + d["subject"], d["subject"]
