# Phase 32: Support Triage New email. All mail goes to the preview capture (@capture.fieldwork.test). Temporary clients, cleaned up.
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
from core import current_month  # noqa: E402

BASE = [ln.split("=", 1)[1].strip() for ln in open("/app/frontend/.env") if ln.startswith("REACT_APP_BACKEND_URL=")][0].rstrip("/") + "/api"
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
CAP = "capture.fieldwork.test"
SFX = uuid.uuid4().hex[:6]
C = "/portal/triage/compose"
DASH = ("\u2014", "\u2013")


def addr(n):
    return f"tscheck-p32-{n}-{SFX}@{CAP}"


def mk_client(n, tools):
    uid, pw, now = f"user_tscheckp32{n}{SFX}", "Tscheck-P32-pass!", datetime.now(timezone.utc).isoformat()
    db.users.insert_one({"_id": uid, "email": addr(n), "name": "Pat", "company": f"Tscheck {n.title()} Co", "role": "client", "password_hash": hash_password(pw),
                         "is_test": True, "created_env": "preview", "created_at": now, "email_verified": True,
                         "business": {"business_name": f"Tscheck {n.title()} Co", "timezone": "America/New_York"},
                         "tools": {t: {"status": "active", "source": "comp", "updated_at": now} for t in tools}})
    db.triage_settings.insert_one({"_id": uid, "tag": f"tscheckp32{n}-{SFX}", "alerts_on": False, "created_at": now})
    s = requests.Session()
    assert s.post(f"{BASE}/auth/login", json={"email": addr(n), "password": pw}).status_code == 200
    s.uid = uid
    return s


@pytest.fixture(scope="module")
def env():
    a = mk_client("a", ["support-triage", "crm-data-entry"])
    b = mk_client("b", ["support-triage"])
    now = datetime.now(timezone.utc).isoformat()
    db.crm_records.insert_many([{"_id": f"tscheckp32-{i}-{SFX}", "client_id": a.uid, "first_name": fn, "last_name": "Lee", "email": addr(f"crm{i}"), "company": "Acme",
                                 "created_at": now, "sync": {"status": "Synced", "provider": "HubSpot"} if i == 0 else {"status": "Not connected"}}
                                for i, fn in enumerate(["Dana", "Eli", "Fay"])])
    yield {"a": a, "b": b}
    for s in (a, b):
        db.users.delete_one({"_id": s.uid})
        for coll in ("triage_settings",):
            db[coll].delete_one({"_id": s.uid})
        for coll in ("triage_msgs", "triage_drafts", "triage_unsubs", "triage_unsub_links", "triage_send_log", "crm_records", "trash", "notifications", "trial_usage", "triage_test_log"):
            db[coll].delete_many({"client_id": s.uid})
        db.triage_answers.delete_many({"_id": {"$regex": f"^{s.uid}:"}})
    db.mail_capture.delete_many({"$or": [{"to": {"$regex": f"{SFX}@{CAP}"}}, {"bcc": {"$regex": f"{SFX}@{CAP}"}}]})


def caps(**q):
    return list(db.mail_capture.find(q))


def draft(s, rcpts, subject="Holiday hours for {company}", body="Hi {first_name},\n\nWe are closed Thursday.\n\nPat"):
    return s.post(f"{BASE}{C}/drafts", json={"subject": subject, "notes": "", "body": body, "recipients": rcpts}).json()


def test_ai_draft_and_empty_notes(env):
    a = env["a"]
    r = a.post(f"{BASE}{C}/ai", json={"subject": "", "notes": "   "})
    assert r.status_code == 422 and r.json()["detail"] == "Tell us what the email should say first."
    j = a.post(f"{BASE}{C}/ai", json={"subject": "", "notes": "Let customers know we are closed Thanksgiving Day and reopen Friday at 9 AM"}, timeout=60).json()
    b = j["body"]
    assert j["subject"] and "{first_name}" in b and "Thanksgiving" in b and "Friday" in b and "9" in b and not any(x in b + j["subject"] for x in DASH), j


def test_preview_personalizes_and_flags(env):
    a = env["a"]
    rs = [{"email": addr("brian"), "first_name": "Brian"}, {"email": addr("sam"), "first_name": "Sam", "company": "Sam Co"}, {"email": addr("noname")},
          {"email": addr("brian").upper()}, {"email": "not-an-email"}]
    pv = a.post(f"{BASE}{C}/preview", json={"subject": "Hours for {company}", "body": "Hi {first_name},\n\nSee you, {full_name}.", "recipients": rs}).json()
    by = {r["email"]: r for r in pv["recipients"]}
    assert pv["duplicates_removed"] == 1 and pv["sending"] == 3 and by["not-an-email"]["status"] == "invalid"
    assert by[addr("brian")]["body"].startswith("Hi Brian,") and by[addr("sam")]["body"].startswith("Hi Sam,") and by[addr("sam")]["subject"] == "Hours for Sam Co"
    nb = by[addr("noname")]["body"]
    assert nb.startswith("Hi there,") and "{" not in nb and "}" not in nb and "{" not in by[addr("noname")]["subject"]
    assert pv["from_name"] == "Tscheck A Co" and pv["reply_to"] == f"support+tscheckp32a-{SFX}@fieldworkopsdesk.com" and pv["crm_access"] is True


def test_test_send_goes_only_to_client_and_is_free(env):
    a = env["a"]
    d = draft(a, [{"email": addr("brian"), "first_name": "Brian"}, {"email": addr("sam"), "first_name": "Sam"}])
    left = a.post(f"{BASE}{C}/preview", json={"recipients": []}).json()["emails_left"]
    r = a.post(f"{BASE}{C}/drafts/{d['id']}/test").json()
    assert r["message"] == f"Test sent to {addr('a')}"
    t = caps(to=addr("a"), subject={"$regex": r"^\[Test\] "})
    assert len(t) == 1 and t[0]["bcc"] is None and "Hi Brian," in t[0]["text"]
    assert a.post(f"{BASE}{C}/preview", json={"recipients": []}).json()["emails_left"] == left
    env["d1"], env["left"] = d["id"], left


def wait(s, did):
    for _ in range(60):
        j = s.get(f"{BASE}{C}/drafts/{did}/send").json()
        if j["state"] == "finished":
            return j
        time.sleep(1)
    raise AssertionError("send did not finish")


def test_send_personalized_separate_copies_one_client_copy(env):
    a, did = env["a"], env["d1"]
    a.put(f"{BASE}{C}/drafts/{did}", json={"subject": "Holiday hours for {company}", "notes": "", "body": "Hi {first_name},\n\nWe are closed Thursday.\n\nPat",
                                          "recipients": [{"email": addr("brian"), "first_name": "Brian"}, {"email": addr("sam"), "first_name": "Sam", "company": "Sam Co"},
                                                         {"email": addr("noname")}]})
    t0 = time.time()
    r1 = a.post(f"{BASE}{C}/drafts/{did}/send", json={"confirm": True})
    r2 = a.post(f"{BASE}{C}/drafts/{did}/send", json={"confirm": True})
    assert r1.status_code == 200 and r2.status_code == 200
    j = wait(a, did)
    assert j["message"] == "Sent to 3 of 3 people" and time.time() - t0 < 30, j["results"]
    for who, greet in (("brian", "Hi Brian,"), ("sam", "Hi Sam,"), ("noname", "Hi there,")):
        got = caps(to={"$regex": addr(who)})
        assert len(got) == 1, who
        h = got[0]["headers"]
        assert addr(who) in h["To"] and h["To"].count("@") == 1 and "Cc" not in h and got[0]["bcc"] is None
        assert got[0]["text"].startswith(greet) and "{" not in got[0]["text"] and h["Reply-To"] == f"support+tscheckp32a-{SFX}@fieldworkopsdesk.com"
        assert h["From"].startswith('"Tscheck A Co"') or h["From"].startswith("Tscheck A Co") and "List-Unsubscribe" in h
        assert "List-Unsubscribe" in h and "/unsubscribe/tu_" in got[0]["text"]
    assert caps(to={"$regex": addr("sam")})[0]["subject"] == "Holiday hours for Sam Co"
    assert len(caps(to=addr("a"), subject={"$regex": "^Copy: "})) == 1
    assert a.post(f"{BASE}{C}/preview", json={"recipients": []}).json()["emails_left"] == env["left"] - 3
    msgs = list(db.triage_msgs.find({"client_id": a.uid, "outbound": True}))
    assert len(msgs) == 3 and all(m["thread"][0]["status"] == "Sent" for m in msgs)
    lst = a.get(f"{BASE}/portal/triage/messages").json()
    assert sum(1 for m in lst if m["outbound"] and m["marker"] == "Sent") == 3
    a.post(f"{BASE}{C}/drafts/{did}/send", json={"confirm": True})
    assert len(caps(to={"$regex": addr("brian")})) == 1
    env["brian_msg"] = next(m for m in msgs if m["from_email"] == addr("brian"))


def test_one_to_one_send_bccs_client(env):
    a = env["a"]
    d = draft(a, [{"email": addr("solo"), "first_name": "Solo"}])
    a.post(f"{BASE}{C}/drafts/{d['id']}/send", json={"confirm": True})
    assert wait(a, d["id"])["message"] == "Sent to 1 of 1 people"
    got = caps(to={"$regex": addr("solo")})
    assert len(got) == 1 and got[0]["bcc"] == addr("a") and "List-Unsubscribe" not in got[0]["headers"]


def test_answer_threads_into_recipient_conversation(env):
    adm = requests.Session()
    adm.post(f"{BASE}/auth/login", json={"email": "admin@fieldwork.co", "password": "Fieldwork-Admin-2026"})
    m = env["brian_msg"]
    tag = f"tscheckp32a-{SFX}"
    raw = (f"Message-ID: <tscheck-p32-ans-{SFX}@{CAP}>\r\nFrom: Brian <{addr('brian')}>\r\nTo: support+{tag}@fieldworkopsdesk.com\r\n"
           f"Delivered-To: support+{tag}@fieldworkopsdesk.com\r\nIn-Reply-To: <{m['reply_message_id']}>\r\nSubject: Re: {m['subject']}\r\n"
           f"Date: Mon, 23 Nov 2026 10:00:00 -0500\r\nContent-Type: text/plain\r\n\r\nAre you open Friday afternoon too?\r\n")
    j = adm.post(f"{BASE}/admin/triage/inject", json={"raw": raw}, timeout=120).json()
    assert j["action"] == "thread_reply" and j["id"] == m["_id"], j
    got = env["a"].get(f"{BASE}/portal/triage/messages/{m['_id']}").json()
    assert got["marker"] == "New reply" and got["status"] == "Open" and got["draft"]


def test_unsubscribe_is_per_client(env):
    a, b = env["a"], env["b"]
    link = db.triage_unsub_links.find_one({"client_id": a.uid, "email": addr("sam")})
    r = requests.post(f"{BASE}/unsubscribe/{link['_id']}").json()
    assert r["message"] == "You're unsubscribed." and "Fieldwork" not in str(r)
    rs = [{"email": addr("sam"), "first_name": "Sam"}, {"email": addr("brian"), "first_name": "Brian"}]
    st = {x["email"]: x["status"] for x in a.post(f"{BASE}{C}/preview", json={"subject": "x", "body": "y", "recipients": rs}).json()["recipients"]}
    assert st[addr("sam")] == "unsubscribed" and st[addr("brian")] == "ok"
    st = {x["email"]: x["status"] for x in b.post(f"{BASE}{C}/preview", json={"subject": "x", "body": "y", "recipients": rs}).json()["recipients"]}
    assert st[addr("sam")] == "ok"


def test_over_limit_blocks_send(env):
    b = env["b"]
    left = b.post(f"{BASE}{C}/preview", json={"recipients": []}).json()["emails_left"]
    db.triage_msgs.insert_many([{"_id": f"tscheckp32-fill-{i}-{SFX}", "client_id": b.uid, "message_id": f"tscheckp32-fill-{i}-{SFX}", "processed": True,
                                 "month": current_month(), "status": "Done", "subject": "x", "from_email": "x@x.co", "received_at": "2026-11-01T00:00:00+00:00"}
                                for i in range(left - 1)])
    d = draft(b, [{"email": addr(f"o{i}"), "first_name": "O"} for i in range(3)])
    r = b.post(f"{BASE}{C}/drafts/{d['id']}/send", json={"confirm": True})
    assert r.status_code == 422 and r.json()["detail"] == "You have 1 email left this month. Remove some recipients or upgrade."
    assert not caps(to={"$regex": f"tscheck-p32-o0-{SFX}"})


def test_crm_contacts_and_isolation(env):
    a, b = env["a"], env["b"]
    cs = a.get(f"{BASE}{C}/contacts", params={"q": "lee"}).json()
    assert {c["first_name"] for c in cs} == {"Dana", "Eli", "Fay"} and any(c["synced_to"] == "HubSpot" for c in cs)
    r = b.get(f"{BASE}{C}/contacts")
    assert r.status_code == 403 and r.json()["detail"] == "Turn on CRM Data Entry to pick from your contacts."
    assert b.post(f"{BASE}{C}/preview", json={"recipients": []}).json()["crm_access"] is False
    d = draft(a, [{"email": addr("iso"), "first_name": "Iso"}])
    for method, path in (("get", f"{C}/drafts/{d['id']}"), ("post", f"{C}/drafts/{d['id']}/send"), ("post", f"{C}/drafts/{d['id']}/test"),
                         ("put", f"{C}/drafts/{d['id']}")):
        kw = {"json": {"confirm": True}} if path.endswith("send") else {"json": {"subject": "x"}} if method == "put" else {}
        assert getattr(b, method)(f"{BASE}{path}", **kw).status_code == 404, path
    assert not caps(to={"$regex": addr("iso")})
    assert d["id"] in {x["id"] for x in a.get(f"{BASE}{C}/drafts").json()} and d["id"] not in {x["id"] for x in b.get(f"{BASE}{C}/drafts").json()}


def test_openapi_has_compose_routes():
    paths = requests.get(f"{BASE}/openapi.json").json()["paths"]
    for p in ("/api/portal/triage/compose/drafts", "/api/portal/triage/compose/ai", "/api/portal/triage/compose/preview",
              "/api/portal/triage/compose/drafts/{did}/send", "/api/portal/triage/compose/drafts/{did}/test", "/api/portal/triage/compose/contacts"):
        assert p in paths, p


def test_render_no_name_outside_greeting():
    from triage_compose import render
    r = {"email": "x@y.co"}
    assert render("Holiday hours for {first_name}", r) == "Holiday hours"
    assert render("Thanks {first_name}, see you soon.", r) == "Thanks, see you soon."
    assert render("Hi {first_name},", r) == "Hi there,"
    assert "there" not in render("Holiday hours for {full_name}", r)
