"""Inbound poller admin API (GET /api/admin/mailer inbound block, POST /api/admin/inbound/check) + owner-forward inject path into drafts/reviews."""
import os
import secrets

import pytest
import requests
from pymongo import MongoClient

import core  # noqa: F401  (loads .env)
from auth import hash_password

API = open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].split()[0].strip('"') + "/api"
PW = "Tscheck-P19-" + secrets.token_hex(4)
COMP = {"status": "active", "source": "comp"}
OWNER = "Fieldwork Owner <hello@fieldworkopsdesk.com>"


@pytest.fixture(scope="module")
def ctx():
    db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
    uid = "user_p19" + secrets.token_hex(4)
    em = f"tscheck-p19-{uid[-6:]}@example.com"
    db.users.insert_one({"_id": uid, "email": em, "name": "Tess P19", "company": "P19 Co", "role": "client", "providers": ["password"],
                         "email_verified": True, "password_hash": hash_password(PW),
                         "tools": {"lead-follow-up": COMP, "email-reply-drafter": COMP, "review-replies": COMP}, "created_at": "2026-10-30T00:00:00+00:00"})
    cl = requests.Session()
    assert cl.post(f"{API}/auth/login", json={"email": em, "password": PW}, timeout=20).ok
    adm = requests.Session()
    assert adm.post(f"{API}/auth/login", json={"email": "admin@fieldwork.co", "password": "Fieldwork-Admin-2026"}, timeout=20).ok
    yield db, uid, cl, adm
    for c in ("inbound_leads", "connect_inbox", "seq_leads", "seq_sends", "tool_history", "trial_usage", "email_log"):
        db[c].delete_many({"client_id": uid})
    db.connect_settings.delete_many({"_id": uid})
    db.users.delete_many({"_id": uid})
    db.triage_unmatched.delete_many({"message_id": {"$regex": "@p19\\.test$"}})


def inject(adm, to, subject, body, frm=OWNER):
    mid = secrets.token_hex(8) + "@p19.test"
    raw = (f"From: {frm}\r\nTo: {to}\r\nSubject: {subject}\r\nMessage-ID: <{mid}>\r\n"
           f"Date: Fri, 30 Oct 2026 10:00:00 -0500\r\nContent-Type: text/plain; charset=utf-8\r\n\r\n{body}\r\n")
    r = adm.post(f"{API}/admin/triage/inject", json={"raw": raw}, timeout=120)
    assert r.ok, r.text
    return r.json(), mid


# Admin mailer status includes the inbound block
def test_mailer_inbound_block(ctx):
    _, _, _, adm = ctx
    r = adm.get(f"{API}/admin/mailer", timeout=20)
    assert r.status_code == 200
    inb = r.json()["inbound"]
    for k in ("configured", "user", "last_poll", "last_error", "last_error_at", "poll_seconds", "scan_days", "counts_24h"):
        assert k in inb
    assert inb["configured"] is False
    assert inb["scan_days"] == 14 and inb["poll_seconds"] == 120
    assert set(inb["counts_24h"]) >= {"support", "leads", "drafts", "reviews", "unmatched", "ignored"}
    assert "_id" not in inb


# Check inbox now: 409 in preview, auth gates
def test_inbound_check_409(ctx):
    _, _, _, adm = ctx
    r = adm.post(f"{API}/admin/inbound/check?reprocess=true", timeout=20)
    assert r.status_code == 409
    d = r.json()["detail"]
    assert "IMAP_USER" in d and "Traceback" not in d


def test_inbound_check_anon_401():
    assert requests.post(f"{API}/admin/inbound/check?reprocess=true", timeout=20).status_code == 401
    assert requests.get(f"{API}/admin/mailer", timeout=20).status_code == 401


def test_inbound_check_client_403(ctx):
    _, _, cl, _ = ctx
    assert cl.post(f"{API}/admin/inbound/check?reprocess=true", timeout=20).status_code == 403
    assert cl.get(f"{API}/admin/mailer", timeout=20).status_code == 403


# Owner (hello@) forwards into drafts+ -> Drafter inbox item
def test_owner_forward_drafts(ctx):
    db, uid, cl, adm = ctx
    c = cl.get(f"{API}/portal/connect", timeout=20).json()
    res, mid = inject(adm, c["drafts_email"], "Fwd: Can you quote a boiler service?",
                      "---------- Forwarded message ---------\nFrom: Jane Doe <jane.doe@gmail.com>\nSubject: boiler\n\nHi, can you quote a boiler service next week? Thanks, Jane")
    assert res["action"] == "drafted", res
    assert res.get("route") == "drafts"
    items = cl.get(f"{API}/portal/connect/inbox/drafts", timeout=20).json()
    assert any(i.get("id", i.get("_id")) == res["item_id"] for i in items), items[:1]


# Owner forwards into reviews+ -> Review inbox item
def test_owner_forward_reviews(ctx):
    db, uid, cl, adm = ctx
    c = cl.get(f"{API}/portal/connect", timeout=20).json()
    res, mid = inject(adm, c["reviews_email"], "Fwd: New 5-star review on Google",
                      "Jane Doe left a 5-star review:\n\n\"Fantastic service, arrived on time and fixed the leak quickly. Highly recommend!\"")
    assert res["action"] == "review", res
    items = cl.get(f"{API}/portal/connect/inbox/reviews", timeout=20).json()
    assert any(i.get("id", i.get("_id")) == res["item_id"] for i in items), items[:1]


# Owner address is still ignored for support triage (loop guard)
def test_owner_support_ignored(ctx):
    _, _, _, adm = ctx
    res, _ = inject(adm, "support+northside-7k2p@fieldworkopsdesk.com", "loop test", "hello")
    assert res["action"] == "ignored" and res.get("reason") == "own address"
