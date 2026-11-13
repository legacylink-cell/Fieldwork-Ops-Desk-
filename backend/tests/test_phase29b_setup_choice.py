# Phase 29b: free self-setup, optional done-for-you setup. Test-mode Stripe. One test per journey, run serially.
import asyncio
import os
import sys
import uuid
from datetime import datetime, timezone

import pytest
import requests
import stripe
from dotenv import load_dotenv
from pymongo import MongoClient

sys.path.insert(0, "/app/backend")
load_dotenv("/app/backend/.env")
load_dotenv("/app/frontend/.env")
B = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") + "/api"
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
stripe.api_key = os.environ["STRIPE_SECRET_KEY"]
PW = "Phase29b-Test-2026"
from auth import hash_password  # noqa: E402
from tool_catalog import BY_SLUG  # noqa: E402

assert stripe.api_key.startswith(("sk_test_", "rk_test_")), "tests must use test-mode Stripe"


@pytest.fixture
def client():
    made = []

    def mk(**extra):
        uid = f"user_p29b{uuid.uuid4().hex[:8]}"
        email = f"{uid}@phase29b.test"
        db.users.insert_one({"_id": uid, "email": email, "name": "P29b", "company": "P29b Co", "role": "client", "password_hash": hash_password(PW),
                             "providers": ["password"], "email_verified": True, "created_at": datetime.now(timezone.utc).isoformat(), "tools": {},
                             "free_access": {}, **extra})
        made.append(uid)
        s = requests.Session()
        s.headers["Authorization"] = "Bearer " + s.post(f"{B}/auth/login", json={"email": email, "password": PW}).json()["access_token"]
        return uid, s
    yield mk
    db.setup_requests.delete_many({"client_id": {"$in": made}})
    db.payment_transactions.delete_many({"user_id": {"$in": made}})
    db.users.delete_many({"_id": {"$in": made}})


def line_prices(session_id):
    items = stripe.checkout.Session.list_line_items(session_id)
    return sorted(i["price"]["lookup_key"] or "" for i in items["data"])


def test_jrn_self_setup_checkout_has_no_setup_line(client):
    uid, s = client()
    r = s.post(f"{B}/billing/checkout", json={"tool": "invoice-chaser"})
    assert r.status_code == 200, r.text
    sid = r.json()["session_id"]
    keys = line_prices(sid)
    assert len(keys) == 1 and "setup" not in keys[0]
    tx = db.payment_transactions.find_one({"session_id": sid})
    assert tx["setup"] == "self" and tx["amount"] == BY_SLUG["invoice-chaser"]["monthly"]


def test_jrn_dfy_checkout_adds_setup_line_and_metadata(client):
    uid, s = client()
    r = s.post(f"{B}/billing/checkout", json={"tool": "invoice-chaser", "setup": "dfy"})
    assert r.status_code == 200, r.text
    sid = r.json()["session_id"]
    assert len(line_prices(sid)) == 2
    sess = stripe.checkout.Session.retrieve(sid)
    assert sess["metadata"]["setup"] == "dfy"
    t = BY_SLUG["invoice-chaser"]
    assert db.payment_transactions.find_one({"session_id": sid})["amount"] == t["setup"] + t["monthly"]


def test_jrn_paid_dfy_session_creates_request_once_and_shows_to_client(client):
    import billing
    uid, s = client(tools={"invoice-chaser": {"status": "active", "source": "stripe"}})
    sess = {"id": f"cs_test_fake_{uuid.uuid4().hex}", "status": "complete", "payment_status": "paid", "mode": "subscription", "subscription": None,
            "metadata": {"user_id": uid, "tool": "invoice-chaser", "setup": "dfy"}, "client_reference_id": uid, "amount_total": 15900}

    async def run():
        from setup_requests import create_request
        return await create_request(uid, "invoice-chaser", sess["id"], 150000), await create_request(uid, "invoice-chaser", sess["id"], 150000)
    first, second = asyncio.run(run())
    assert first and second is None
    assert db.setup_requests.count_documents({"client_id": uid}) == 1
    mine = s.get(f"{B}/billing/setup-requests").json()
    assert mine[0]["status"] == "Not started" and mine[0]["booking_link"].endswith("/contact#book") and "notes" not in mine[0]
    assert hasattr(billing, "setup_checkout")


def test_jrn_admin_queue_lists_and_updates_status():
    a = requests.Session()
    a.headers["Authorization"] = "Bearer " + a.post(f"{B}/auth/login", json={"email": "admin@fieldwork.co", "password": "Fieldwork-Admin-2026"}).json()["access_token"]
    rid = uuid.uuid4().hex
    db.setup_requests.insert_one({"_id": rid, "client_id": "user_p29bqueue", "client_email": "q@phase29b.test", "company": "Q", "tool": "quote-generator",
                                  "session_id": f"cs_q_{rid}", "paid_at": datetime.now(timezone.utc).isoformat(), "amount": 2200, "status": "Not started",
                                  "notes": "", "created_at": "", "updated_at": ""})
    try:
        assert any(r["id"] == rid for r in a.get(f"{B}/admin/setup-requests").json())
        r = a.patch(f"{B}/admin/setup-requests/{rid}", json={"status": "Scheduled", "notes": "Call Tuesday"}).json()
        assert r["status"] == "Scheduled" and r["notes"] == "Call Tuesday"
        assert a.patch(f"{B}/admin/setup-requests/{rid}", json={"status": "Bogus"}).status_code == 422
    finally:
        db.setup_requests.delete_one({"_id": rid})


def test_jrn_buy_setup_later_payment_session(client):
    uid, s = client(tools={"quote-generator": {"status": "active", "source": "stripe"}})
    r = s.post(f"{B}/billing/tools/quote-generator/setup-checkout")
    assert r.status_code == 200, r.text
    sess = stripe.checkout.Session.retrieve(r.json()["session_id"])
    assert sess["mode"] == "payment" and sess["metadata"]["setup"] == "dfy" and sess["amount_total"] == BY_SLUG["quote-generator"]["setup"] * 100
    assert s.post(f"{B}/billing/tools/crm-data-entry/setup-checkout").status_code == 409


def test_jrn_client_cannot_see_admin_queue(client):
    _, s = client()
    assert s.get(f"{B}/admin/setup-requests").status_code == 403


def test_jrn_report_costs_default_self_and_dfy_option():
    from report_costs import costs_for
    c = costs_for([{"task_key": "invoices", "annual_usd": 6000}])
    assert c["self"]["setup"] == 0 and c["self"]["first_charge"] == c["monthly"]
    assert c["dfy"]["setup"] == BY_SLUG["invoice-chaser"]["setup"]
    assert c["self"]["payback_weeks"] <= c["dfy"]["payback_weeks"]
    sid = requests.get(f"{B}/reports/sample").json()["report_id"]
    assert db.reports.find_one({"_id": sid})["sample_version"] == 5
    assert requests.get(f"{B}/reports/{sid}").json()["costs"]["self"]["setup"] == 0


def test_jrn_deck_modes_and_comparison_slide():
    a = requests.Session()
    a.headers["Authorization"] = "Bearer " + a.post(f"{B}/auth/login", json={"email": "admin@fieldwork.co", "password": "Fieldwork-Admin-2026"}).json()["access_token"]
    meta = a.get(f"{B}/admin/decks/meta").json()
    pre = meta["presets"]["Home services"]
    body = {"company": "P29b Deck", "industry": "Home services", "team_size": 6, "hourly_cost": 38,
            "tools": [{"slug": s, **pre[s]} for s in ("invoice-chaser", "appointment-reminders", "lead-follow-up")]}
    client_ = a.post(f"{B}/admin/decks/preview", json={**body, "setup_mode": "client"}).json()
    fw = a.post(f"{B}/admin/decks/preview", json={**body, "setup_mode": "fieldwork"}).json()
    both = a.post(f"{B}/admin/decks/preview", json={**body, "setup_mode": "both"}).json()
    assert client_["setup"] == 0 and client_["breakeven_month"] == 1
    assert fw["setup"] == fw["dfy_setup"] > 0 and fw["breakeven_month"] > 1
    assert both["alt"]["breakeven_month"] == fw["breakeven_month"] and both["breakeven_month"] == 1
    ex = a.post(f"{B}/admin/decks/examples").json()
    assert all(e["inputs"]["setup_mode"] == "both" for e in ex)
    import pymupdf
    text = "\n".join(p.get_text() for p in pymupdf.open(stream=a.get(f"{B}/admin/decks/{ex[0]['id']}/file/pdf").content, filetype="pdf"))
    assert "Who sets it up? Both options, side by side." in text and "Fieldwork sets it up" in text


def test_copy_has_no_mandatory_setup_fee_claims():
    import glob
    import re
    bad = re.compile(r"one setup fee|setup fee then monthly|setup plus monthly|one-time setup, then|setup fees are never", re.I)
    for f in glob.glob("/app/frontend/src/**/*.js*", recursive=True) + ["/app/frontend/src/content/faq.json", "/app/frontend/src/seo/routes.json",
                                                                         "/app/backend/trial.py", "/app/backend/chatbot.py"]:
        txt = open(f, encoding="utf-8").read()
        assert not bad.search(txt), (f, bad.search(txt))
