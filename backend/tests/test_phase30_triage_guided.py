# Phase 30: Support Triage guided replies, reply rules, list actions, trash, No reply needed, tidy up. Uses Northside (preview) and cleans up.
import time
import uuid

import pytest
import requests

BASE = [ln.split("=", 1)[1].strip() for ln in open("/app/frontend/.env") if ln.startswith("REACT_APP_BACKEND_URL=")][0].rstrip("/") + "/api"
ADDR = "support+northside-7k2p@fieldworkopsdesk.com"
DASHES = ("\u2014", "\u2013")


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
def ns(adm):
    s = login("maya@northsidedental.co", "Northside-Demo-2026")
    before = s.get(f"{BASE}/portal/triage/rules").json()["rules"]
    made = []
    s.made = made
    yield s
    for c in ("Sales lead",):
        s.put(f"{BASE}/portal/triage/rules", json={"category": c, "text": before.get(c, "")})
    import os
    from dotenv import load_dotenv
    from pymongo import MongoClient
    load_dotenv("/app/backend/.env")
    db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
    if not before:
        db.triage_settings.update_one({"tag": "northside-7k2p"}, {"$unset": {"rules": "", "rules_updated_at": ""}})
    if made:
        s.post(f"{BASE}/portal/triage/messages/bulk", json={"ids": made, "action": "delete"})
        db.trash.delete_many({"coll": "triage_msgs", "doc._id": {"$in": made}})
        db.triage_msgs.delete_many({"_id": {"$in": made}})


def inject(adm, ns, r):
    for _ in range(3):
        res = adm.post(f"{BASE}/admin/triage/inject", json={"raw": r}, timeout=180)
        if res.status_code != 429:
            break
        time.sleep(20)
    assert res.status_code == 200, res.text
    j = res.json()
    if j.get("id"):
        ns.made.append(j["id"])
    return j


def msg(ns, mid):
    return ns.get(f"{BASE}/portal/triage/messages/{mid}").json()


def test_automated_mail_filed_no_reply_and_people_stay_open(adm, ns):
    autos = [
        raw("Report domain: northsidedental.example Submitter: google.com Report-ID: 123", "DMARC aggregate report attached.",
            frm="noreply-dmarc-support@google.com", extra="Auto-Submitted: auto-generated\r\n"),
        raw("October offers on whitening kits", "Big savings this month.\r\nClick here to unsubscribe.", frm="Smile Co <no-reply@smileco.example>",
            extra="List-Unsubscribe: <mailto:u@smileco.example>\r\n"),
        raw("Renewal desk: 3 renewals due this week", "Your renewal desk digest.", frm="Fieldwork Desk <desk@ops.example>"),
    ]
    ids = []
    for r in autos:
        j = inject(adm, ns, r)
        assert j["action"] == "triaged" and j.get("status") == "No reply needed", j
        ids.append(j["id"])
    for i in ids:
        m = msg(ns, i)
        assert m["status"] == "No reply needed" and m["draft"] == "" and m["auto_reason"]
    default = {m["id"] for m in ns.get(f"{BASE}/portal/triage/messages").json()}
    assert not default & set(ids)
    nr = {m["id"] for m in ns.get(f"{BASE}/portal/triage/messages", params={"status": "No reply needed"}).json()}
    assert set(ids) <= nr
    j = inject(adm, ns, raw("norway", "", frm="Bill Farr <delivered+billfarr@resend.dev>"))
    m = msg(ns, j["id"])
    assert m["status"] == "Open" and m["draft"]
    ns.norway = j["id"]
    ns.autos = ids


def test_needs_reply_reopens_with_draft(ns):
    for i in (ns.autos[0], ns.autos[1], ns.autos[2]):
        r = ns.post(f"{BASE}/portal/triage/messages/{i}/needs-reply", timeout=90)
        if r.status_code == 503:
            assert msg(ns, i)["status"] == "No reply needed"
            continue
        m = r.json()
        assert m["status"] == "Open" and len(m["draft"]) > 20 and not m["draft"].lower().startswith("no reply"), m["draft"]


def test_rules_save_limit_and_apply(adm, ns):
    r = ns.put(f"{BASE}/portal/triage/rules", json={"category": "Sales lead", "text": "x" * 1001})
    assert r.status_code == 422
    rule = "Politely decline vendor pitches and say we are not taking new suppliers right now."
    r = ns.put(f"{BASE}/portal/triage/rules", json={"category": "Sales lead", "text": rule})
    assert r.status_code == 200 and r.json()["rules"]["Sales lead"] == rule
    j = inject(adm, ns, raw("Partnership: bulk gloves for your practice", "Hi, I sell nitrile gloves at wholesale. Can I send a price list and book a call to become your supplier?",
                            frm="Vic Sales <delivered+vic@resend.dev>"))
    m = msg(ns, j["id"])
    assert m["category"] == "Sales lead", m["category"]
    assert m["rule_used"] and m["rule_used"]["category"] == "Sales lead"
    low = m["draft"].lower()
    assert "supplier" in low or "not taking" in low or "decline" in low, m["draft"]
    m2 = ns.post(f"{BASE}/portal/triage/messages/{j['id']}/redraft", timeout=90).json()
    assert m2["rule_used"]["category"] == "Sales lead" and not any(d in m2["draft"] for d in DASHES)


def test_rewrite_with_notes_and_empty(ns):
    mid = ns.norway
    before = msg(ns, mid)["draft"]
    r = ns.post(f"{BASE}/portal/triage/messages/{mid}/rewrite", json={"notes": "   "})
    assert r.status_code == 422 and msg(ns, mid)["draft"] == before
    t = time.time()
    notes = "Thanks, the sample is close. Send 50 more leads in the Dallas area and we will review by Friday."
    m = ns.post(f"{BASE}/portal/triage/messages/{mid}/rewrite", json={"notes": notes}, timeout=60).json()
    assert time.time() - t < 30
    d = m["draft"]
    assert "50" in d and "Dallas" in d and "Friday" in d and not any(x in d for x in DASHES), d
    assert msg(ns, mid)["draft"] == d and msg(ns, mid)["notes"] == notes


def test_fill_answers_and_send_gate(ns):
    mid = ns.norway
    draft = "Hi Bill,\n\nThanks for reaching out. Our cleaning costs [To confirm: amount] and we are open [To confirm: opening hours].\n\nMaya"
    assert ns.patch(f"{BASE}/portal/triage/messages/{mid}", json={"draft": draft}).status_code == 200
    r = ns.post(f"{BASE}/portal/triage/messages/{mid}/reply", json={"draft": draft})
    assert r.status_code == 422
    m = ns.post(f"{BASE}/portal/triage/messages/{mid}/fill", json={"draft": draft, "answers": [{"n": 1, "answer": "$85"}, {"n": 2, "answer": "Saturday 9 to 1"}]},
                timeout=60).json()
    assert "[to confirm" not in m["draft"].lower() and "$85" in m["draft"] and "9" in m["draft"], m["draft"]
    m = ns.post(f"{BASE}/portal/triage/messages/{mid}/fill", json={"draft": draft, "answers": [{"n": 1, "answer": "$85"}]}, timeout=60).json()
    assert m["draft"].lower().count("[to confirm") == 1, m["draft"]


def test_bulk_close_undo_reopen_delete_restore(ns):
    ids = ns.made[:3]
    for i in ids:
        ns.post(f"{BASE}/portal/triage/messages/bulk", json={"ids": [i], "action": "reopen"})
    r = ns.post(f"{BASE}/portal/triage/messages/bulk", json={"ids": ids, "action": "close"}).json()
    assert r["message"] == "3 closed" and set(r["done"]) == set(ids)
    assert all(msg(ns, i)["status"] == "Done" for i in ids)
    ns.post(f"{BASE}/portal/triage/messages/bulk", json={"ids": ids, "action": "undo_close"})
    assert all(msg(ns, i)["status"] == "Open" for i in ids)
    two = ids[:2]
    ns.post(f"{BASE}/portal/triage/messages/bulk", json={"ids": [two[0]], "action": "close"})
    r = ns.post(f"{BASE}/portal/triage/messages/bulk", json={"ids": two, "action": "delete"}).json()
    assert set(r["done"]) == set(two)
    assert ns.get(f"{BASE}/portal/triage/messages/{two[0]}").status_code == 404
    tr = {t["id"]: t for t in ns.get(f"{BASE}/portal/triage/trash").json()}
    assert set(two) <= set(tr) and tr[two[0]]["status"] == "Done"
    r = ns.post(f"{BASE}/portal/triage/trash/restore", json={"ids": [two[0]]}).json()
    assert r["done"] == [two[0]] and msg(ns, two[0])["status"] == "Done"
    ns.post(f"{BASE}/portal/triage/trash/restore", json={"ids": [two[1]]})


def test_isolation_other_client_refused(ns):
    import os
    import sys
    from datetime import datetime, timezone
    from dotenv import load_dotenv
    from pymongo import MongoClient
    sys.path.insert(0, "/app/backend")
    load_dotenv("/app/backend/.env")
    from auth import hash_password
    db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
    uid, email, pw = f"user_tscheckp30{uuid.uuid4().hex[:6]}", f"tscheck-p30-{uuid.uuid4().hex[:6]}@example.com", "Tscheck-P30-pass!"
    now = datetime.now(timezone.utc).isoformat()
    db.users.insert_one({"_id": uid, "email": email, "name": "T", "company": "Tscheck P30", "role": "client", "password_hash": hash_password(pw),
                         "is_test": True, "created_env": "preview", "created_at": now, "email_verified": True,
                         "tools": {"support-triage": {"status": "active", "source": "comp", "updated_at": now}}})
    try:
        other = login(email, pw)
        mid = ns.made[0]
        before = msg(ns, mid)["status"]
        for path, body in (("messages/bulk", {"ids": [mid], "action": "close"}), ("messages/bulk", {"ids": [mid], "action": "delete"}),
                           ("trash/restore", {"ids": [mid]})):
            r = other.post(f"{BASE}/portal/triage/{path}", json=body)
            assert r.status_code in (403, 404), (path, r.status_code, r.text)
        assert other.get(f"{BASE}/portal/triage/messages/{mid}").status_code == 404
        assert mid not in {t["id"] for t in other.get(f"{BASE}/portal/triage/trash").json()}
        assert msg(ns, mid)["status"] == before
    finally:
        db.users.delete_one({"_id": uid})
        db.triage_settings.delete_one({"_id": uid})
        db.sessions.delete_many({"user_id": uid})


def test_tidy_counts_existing_only_on_click(ns):
    t = ns.get(f"{BASE}/portal/triage/tidy").json()
    assert "count" in t


def test_openapi_lists_new_routes():
    paths = requests.get(f"{BASE}/openapi.json").json()["paths"]
    for p in ("/api/portal/triage/rules", "/api/portal/triage/messages/bulk", "/api/portal/triage/trash", "/api/portal/triage/trash/restore",
              "/api/portal/triage/tidy", "/api/portal/triage/messages/{mid}/rewrite", "/api/portal/triage/messages/{mid}/fill",
              "/api/portal/triage/messages/{mid}/needs-reply"):
        assert p in paths, p
