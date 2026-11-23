# Phase 30 (iteration 42, testing agent): guided replies, rules, bulk/trash/restore, No reply needed, isolation, tidy GET, openapi. Cleans up.
import os
import re
import time
import uuid

import pytest
import requests
from dotenv import load_dotenv
from pymongo import MongoClient

BASE = os.environ.get("REACT_APP_BACKEND_URL") or [ln.split("=", 1)[1].strip() for ln in open("/app/frontend/.env") if ln.startswith("REACT_APP_BACKEND_URL=")][0]
BASE = BASE.rstrip("/") + "/api"
ADDR = "support+northside-7k2p@fieldworkopsdesk.com"
DASH = re.compile("[\u2014\u2013]")
load_dotenv("/app/backend/.env")
DB = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
MADE = []


def login(e, p):
    s = requests.Session()
    r = s.post(f"{BASE}/auth/login", json={"email": e, "password": p})
    assert r.status_code == 200, r.text
    return s


def raw(subject, body, frm="Tess Check <delivered+tscheck-p30@resend.dev>", extra=""):
    mid = f"tscheck-p30-{uuid.uuid4().hex[:10]}@example.com"
    return (f"Message-ID: <{mid}>\r\nFrom: {frm}\r\nTo: hello@northsidedental.example\r\nDelivered-To: {ADDR}\r\n{extra}"
            f"Subject: {subject}\r\nDate: Fri, 13 Nov 2026 09:00:00 -0500\r\nContent-Type: text/plain; charset=utf-8\r\n\r\n{body}\r\n")


@pytest.fixture(scope="module")
def adm():
    return login("admin@fieldwork.co", "Fieldwork-Admin-2026")


@pytest.fixture(scope="module")
def ns():
    st_before = DB.triage_settings.find_one({"tag": "northside-7k2p"})
    s = login("maya@northsidedental.co", "Northside-Demo-2026")
    yield s
    if MADE:
        DB.trash.delete_many({"coll": "triage_msgs", "doc._id": {"$in": MADE}})
        DB.triage_msgs.delete_many({"_id": {"$in": MADE}})
    DB.triage_msgs.delete_many({"message_id": {"$regex": "tscheck-p30"}})
    DB.trash.delete_many({"coll": "triage_msgs", "doc.message_id": {"$regex": "tscheck-p30"}})
    if "rules" not in (st_before or {}):
        DB.triage_settings.update_one({"tag": "northside-7k2p"}, {"$unset": {"rules": "", "rules_updated_at": ""}})


@pytest.fixture(scope="module")
def jun():
    return login("delivered+juniper@resend.dev", "Juniper-Demo-2026")


def inject(adm, r):
    for _ in range(3):
        res = adm.post(f"{BASE}/admin/triage/inject", json={"raw": r}, timeout=180)
        if res.status_code != 429:
            break
        time.sleep(20)
    assert res.status_code == 200, res.text
    j = res.json()
    if j.get("id"):
        MADE.append(j["id"])
    return j


@pytest.fixture(scope="module")
def lead(adm, ns):
    j = inject(adm, raw("Leads sample for your practice", "Hi, I run a lead gen agency. Attached is a sample of 10 leads. Want more? What area and what volume?"))
    assert j["action"] == "triaged", j
    return j["id"]


# --- rewrite with notes (JRN-366)
def test_rewrite_with_notes(ns, lead):
    notes = "Thanks, the sample is close. Send 50 more leads in the Dallas area and we will review by Friday."
    r = ns.post(f"{BASE}/portal/triage/messages/{lead}/rewrite", json={"notes": notes}, timeout=60)
    assert r.status_code == 200, r.text
    d = r.json()["draft"]
    assert "50" in d and "Dallas" in d and "Friday" in d, d
    assert not DASH.search(d)
    assert "[To confirm" not in d
    assert ns.get(f"{BASE}/portal/triage/messages/{lead}").json()["draft"] == d


def test_rewrite_empty_notes(ns, lead):
    before = ns.get(f"{BASE}/portal/triage/messages/{lead}").json()["draft"]
    r = ns.post(f"{BASE}/portal/triage/messages/{lead}/rewrite", json={"notes": "   "})
    assert r.status_code == 422
    assert ns.get(f"{BASE}/portal/triage/messages/{lead}").json()["draft"] == before


# --- fill answers + send guard
def test_fill_answers_and_send_guard(ns, lead):
    draft = "Hi,\n\nThanks for reaching out. We can see you on [To confirm: appointment day]. The cost is [To confirm: price].\n\nMaya"
    assert ns.patch(f"{BASE}/portal/triage/messages/{lead}", json={"draft": draft}).status_code == 200
    r = ns.post(f"{BASE}/portal/triage/messages/{lead}/reply", json={"draft": draft})
    assert r.status_code == 422, r.text
    r = ns.post(f"{BASE}/portal/triage/messages/{lead}/fill", json={"draft": draft, "answers": [{"n": 1, "answer": "Saturday at 10am"}]}, timeout=60)
    assert r.status_code == 200, r.text
    d = r.json()["draft"]
    assert "Saturday" in d, d
    assert len(re.findall(r"\[to confirm", d, re.I)) == 1, d
    assert not DASH.search(d)
    r = ns.post(f"{BASE}/portal/triage/messages/{lead}/fill", json={"draft": d, "answers": [{"n": 1, "answer": "  "}]})
    assert r.status_code == 422


# --- rules
def test_rules_save_and_apply(adm, ns):
    r = ns.put(f"{BASE}/portal/triage/rules", json={"category": "Sales lead", "text": "Always say we are not taking new vendors until March. Keep it to two sentences."})
    assert r.status_code == 200
    assert "March" in ns.get(f"{BASE}/portal/triage/rules").json()["rules"]["Sales lead"]
    assert ns.put(f"{BASE}/portal/triage/rules", json={"category": "Sales lead", "text": "x" * 1001}).status_code == 422
    assert ns.put(f"{BASE}/portal/triage/rules", json={"category": "Bogus", "text": "x"}).status_code == 422
    j = inject(adm, raw("Partnership: SEO leads for dentists", "Hello, we sell SEO services and patient leads for dental offices. Can we book a call to show you our pricing?"))
    m = ns.get(f"{BASE}/portal/triage/messages/{j['id']}").json()
    print("category", m["category"], "rule_used", m.get("rule_used"), "draft", m["draft"][:300])
    if m["category"] == "Sales lead":
        assert m.get("rule_used") and m["rule_used"]["category"] == "Sales lead"
        assert "March" in m["draft"]
        r = ns.post(f"{BASE}/portal/triage/messages/{j['id']}/redraft", timeout=60)
        assert r.status_code == 200 and r.json().get("rule_used")


# --- bulk close/undo/reopen/delete + trash/restore
def test_bulk_trash_restore(adm, ns):
    a = inject(adm, raw("Question about whitening", "Do you offer teeth whitening? How much is it?"))["id"]
    b = inject(adm, raw("Can I move my cleaning", "Hi, can I move my cleaning from Tuesday to Thursday?"))["id"]
    r = ns.post(f"{BASE}/portal/triage/messages/bulk", json={"ids": [a, b], "action": "close"}).json()
    assert sorted(r["done"]) == sorted([a, b]) and r["message"] == "2 closed"
    assert ns.get(f"{BASE}/portal/triage/messages/{a}").json()["status"] == "Done"
    ns.post(f"{BASE}/portal/triage/messages/bulk", json={"ids": [a], "action": "undo_close"})
    assert ns.get(f"{BASE}/portal/triage/messages/{a}").json()["status"] == "Open"
    ns.post(f"{BASE}/portal/triage/messages/bulk", json={"ids": [b], "action": "reopen"})
    assert ns.get(f"{BASE}/portal/triage/messages/{b}").json()["status"] == "Open"
    ns.post(f"{BASE}/portal/triage/messages/bulk", json={"ids": [b], "action": "close"})
    r = ns.post(f"{BASE}/portal/triage/messages/bulk", json={"ids": [a, b], "action": "delete"}).json()
    assert sorted(r["done"]) == sorted([a, b])
    assert ns.get(f"{BASE}/portal/triage/messages/{a}").status_code == 404
    ids = [ln["id"] for ln in ns.get(f"{BASE}/portal/triage/messages").json()]
    assert a not in ids and b not in ids
    t = {x["id"]: x for x in ns.get(f"{BASE}/portal/triage/trash").json()}
    assert a in t and b in t and t[b]["status"] == "Done"
    r = ns.post(f"{BASE}/portal/triage/trash/restore", json={"ids": [a, b]}).json()
    assert sorted(r["done"]) == sorted([a, b])
    assert ns.get(f"{BASE}/portal/triage/messages/{b}").json()["status"] == "Done"
    assert ns.get(f"{BASE}/portal/triage/messages/{a}").json()["status"] == "Open"
    assert a not in {x["id"] for x in ns.get(f"{BASE}/portal/triage/trash").json()}


# --- isolation
def test_isolation(ns, jun, lead):
    for act in ("close", "delete", "reopen"):
        r = jun.post(f"{BASE}/portal/triage/messages/bulk", json={"ids": [lead], "action": act})
        assert r.status_code in (402, 403, 404), (act, r.status_code)
    ns.post(f"{BASE}/portal/triage/messages/bulk", json={"ids": [lead], "action": "delete"})
    r = jun.post(f"{BASE}/portal/triage/trash/restore", json={"ids": [lead]})
    assert r.status_code in (402, 403, 404)
    assert lead not in {x["id"] for x in jun.get(f"{BASE}/portal/triage/trash").json()}
    assert ns.post(f"{BASE}/portal/triage/trash/restore", json={"ids": [lead]}).json()["done"] == [lead]
    for p in ("rewrite", "needs-reply", "redraft"):
        assert jun.post(f"{BASE}/portal/triage/messages/{lead}/{p}", json={"notes": "x"}).status_code in (403, 404)
    assert jun.get(f"{BASE}/portal/triage/messages/{lead}").status_code in (403, 404)


# --- automated mail
@pytest.mark.parametrize("frm,subject,body,extra", [
    ("noreply-dmarc-support@google.com", "Report domain: northsidedental.example Submitter: google.com Report-ID: 123", "This is an aggregate report.", "Auto-Submitted: auto-generated\r\n"),
    ("Smile Weekly <no-reply@smileweekly.example>", "Your November dental marketing tips", "Five tips to grow your practice. Read more on our site.", "List-Unsubscribe: <mailto:u@smileweekly.example>\r\n"),
    ("Fieldwork <delivered+tscheck-p30-fw@resend.dev>", "Renewal desk: 3 renewals due this week", "Here is your renewal summary.", ""),
    ("Promo Team <delivered+tscheck-p30-promo@resend.dev>", "Holiday sale", "Big savings. Click here to unsubscribe.", "Precedence: bulk\r\n"),
])
def test_no_reply_needed(adm, ns, frm, subject, body, extra):
    j = inject(adm, raw(subject, body, frm=frm, extra=extra))
    assert j.get("status") == "No reply needed", j
    m = ns.get(f"{BASE}/portal/triage/messages/{j['id']}").json()
    assert m["status"] == "No reply needed" and m["draft"] == ""
    assert j["id"] not in {x["id"] for x in ns.get(f"{BASE}/portal/triage/messages").json()}
    assert j["id"] in {x["id"] for x in ns.get(f"{BASE}/portal/triage/messages", params={"status": "No reply needed"}).json()}


def test_true_autoreply_ignored(adm):
    r = adm.post(f"{BASE}/admin/triage/inject", json={"raw": raw("Out of office", "I am away.", extra="Auto-Submitted: auto-replied\r\n")}).json()
    assert r["action"] == "ignored"


def test_needs_reply_and_norway(adm, ns):
    j = inject(adm, raw("Weekly news", "Our news.", frm="News <newsletter@clinicnews.example>"))
    assert j["status"] == "No reply needed"
    r = ns.post(f"{BASE}/portal/triage/messages/{j['id']}/needs-reply", timeout=60)
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "Open" and r.json()["draft"].strip()
    k = inject(adm, raw("norway", "", frm="Bill Farr <delivered+billfarr@resend.dev>"))
    assert k.get("status") != "No reply needed", k
    m = ns.get(f"{BASE}/portal/triage/messages/{k['id']}").json()
    assert m["status"] == "Open" and m["draft"].strip()
    assert not DASH.search(m["draft"])


def test_tidy_get_and_openapi(ns):
    t = ns.get(f"{BASE}/portal/triage/tidy")
    assert t.status_code == 200 and isinstance(t.json()["count"], int)
    o = requests.get(f"{BASE}/openapi.json").json()["paths"]
    for p in ("/api/portal/triage/messages/bulk", "/api/portal/triage/trash", "/api/portal/triage/trash/restore", "/api/portal/triage/tidy",
              "/api/portal/triage/rules", "/api/portal/triage/messages/{mid}/rewrite", "/api/portal/triage/messages/{mid}/fill",
              "/api/portal/triage/messages/{mid}/needs-reply", "/api/portal/triage/messages/{mid}/redraft"):
        assert p in o, p
