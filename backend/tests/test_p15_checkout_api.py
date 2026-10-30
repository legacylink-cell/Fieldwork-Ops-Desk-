# Phase 15: trial checkout + admin Stripe checkout-check (live API via public URL)
import os
import hashlib
import secrets
import uuid
from datetime import datetime, timezone, timedelta

import pytest
import requests
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv("/app/frontend/.env")
load_dotenv("/app/backend/.env")
BASE_URL = os.environ["REACT_APP_BACKEND_URL"].rstrip("/")
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
TOOLS = ["website-chatbot", "email-reply-drafter", "review-replies", "lead-follow-up", "quote-generator", "client-onboarding-docs",
         "invoice-chaser", "appointment-reminders", "crm-data-entry", "weekly-ops-report", "support-triage"]


def _login(email, pw):
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/login", json={"email": email, "password": pw})
    assert r.status_code == 200, r.text
    return s


@pytest.fixture(scope="module")
def admin():
    db.login_attempts.delete_many({})
    return _login("admin@fieldwork.co", "Fieldwork-Admin-2026")


@pytest.fixture(scope="module")
def trial_user():
    email = f"delivered+p15{uuid.uuid4().hex[:6]}@resend.dev"
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/register", json={"name": "TEST P15", "company": "TEST_P15 Co", "email": email, "password": "Test-P15-Pass-2026"})
    assert r.status_code == 201, r.text
    uid = db.users.find_one({"email": email})["_id"]
    t = secrets.token_urlsafe(16)
    now = datetime.now(timezone.utc)
    db.email_verifications.insert_one({"token_hash": hashlib.sha256(t.encode()).hexdigest(), "user_id": uid, "created_at": now,
                                       "expires_at": now + timedelta(hours=24), "used_at": None})
    r = s.post(f"{BASE_URL}/api/auth/verify", json={"token": t})
    assert r.status_code == 200, r.text
    yield s, uid, email
    for c in ("payment_transactions", "tool_history", "email_verifications"):
        db[c].delete_many({"user_id": uid})
    db.trial_claims.delete_many({"$or": [{"user_id": uid}, {"email": {"$regex": "p15"}}]})
    db.users.delete_one({"_id": uid})


def test_trial_running(trial_user):
    s, _, _ = trial_user
    me = s.get(f"{BASE_URL}/api/auth/me").json()
    assert (me.get("trial") or {}).get("status") == "running", me.get("trial")


def test_billing_shows_trial_status(trial_user):
    s, _, _ = trial_user
    b = s.get(f"{BASE_URL}/api/billing").json()
    st = {t["slug"]: t["status"] for t in b["tools"]}
    assert set(TOOLS) <= set(st), st
    assert all(st[x] == "trial" for x in TOOLS), st


@pytest.mark.parametrize("tool", ["website-chatbot", "quote-generator", "support-triage", "crm-data-entry"])
def test_trial_checkout_returns_stripe_url(trial_user, tool):
    s, uid, _ = trial_user
    r = s.post(f"{BASE_URL}/api/billing/checkout", json={"tool": tool})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["checkout_url"].startswith("https://checkout.stripe.com/")
    assert d["session_id"].startswith("cs_test_")
    assert db.payment_transactions.find_one({"session_id": d["session_id"], "user_id": uid, "tool": tool})


def test_checkout_unknown_tool_404(trial_user):
    s, _, _ = trial_user
    assert s.post(f"{BASE_URL}/api/billing/checkout", json={"tool": "nope"}).status_code == 404


def test_checkout_stale_customer_recreated(trial_user):
    s, uid, _ = trial_user
    db.users.update_one({"_id": uid}, {"$set": {"stripe_customer_id": "cus_doesnotexist123"}})
    r = s.post(f"{BASE_URL}/api/billing/checkout", json={"tool": "review-replies"})
    assert r.status_code == 200, r.text
    cid = db.users.find_one({"_id": uid})["stripe_customer_id"]
    assert cid != "cus_doesnotexist123" and cid.startswith("cus_")


def test_admin_checkout_check(admin):
    r = admin.post(f"{BASE_URL}/api/admin/stripe/checkout-check", json={})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["mode"] == "test" and d["ok"] is True, d.get("failed")
    names = [x["step"] for x in d["steps"]]
    assert sum(n.startswith("price ") for n in names) == 22
    for n in ("create customer", "expire checkout session", "create checkout session with bundle discount", "expire discounted session", "delete throwaway customer"):
        assert n in names, names


def test_admin_status_has_last_checkout_error(admin):
    d = admin.get(f"{BASE_URL}/api/admin/stripe/status").json()
    assert "last_checkout_error" in d


def test_checkout_check_requires_admin(trial_user):
    s, _, _ = trial_user
    assert s.post(f"{BASE_URL}/api/admin/stripe/checkout-check", json={}).status_code in (401, 403)
    assert requests.post(f"{BASE_URL}/api/admin/stripe/checkout-check", json={}).status_code in (401, 403)


def test_cors_preflight_own_origin():
    r = requests.options(f"{BASE_URL}/api/auth/me", headers={"Origin": BASE_URL, "Access-Control-Request-Method": "GET"})
    assert r.headers.get("access-control-allow-origin") == BASE_URL
    r = requests.options(f"{BASE_URL}/api/auth/me", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "GET"})
    assert r.headers.get("access-control-allow-origin") != "https://evil.example"
