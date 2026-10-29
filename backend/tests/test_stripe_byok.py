# Stripe BYOK / bootstrap / checkout / webhook regression tests
import os
import re
import glob
import pytest
import requests
import stripe
from dotenv import dotenv_values

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL") or dotenv_values("/app/frontend/.env")["REACT_APP_BACKEND_URL"]
BASE_URL = BASE_URL.rstrip("/")
ENV = dotenv_values("/app/backend/.env")
ADMIN = ("admin@fieldwork.co", "Fieldwork-Admin-2026")
TOM = ("tom@haldenandsons.co", "Halden-Demo-2026")


def login(email, pw):
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/login", json={"email": email, "password": pw})
    if r.status_code != 200:
        pytest.skip(f"login failed {email}: {r.status_code}")
    s.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
    return s


@pytest.fixture(scope="module")
def admin():
    return login(*ADMIN)


@pytest.fixture(scope="module")
def tom():
    return login(*TOM)


@pytest.fixture(scope="module")
def sk():
    key = ENV.get("STRIPE_API_KEY")
    if not key or key == "sk_test_emergent":
        key = ENV.get("STRIPE_SECRET_KEY")
    stripe.api_key = key
    return key


# Admin stripe status
class TestStatus:
    def test_status_admin(self, admin):
        r = admin.get(f"{BASE_URL}/api/admin/stripe/status")
        assert r.status_code == 200
        d = r.json()
        assert d["mode"] == "test"
        assert d["key_var"] == "STRIPE_SECRET_KEY"
        assert d["webhook_secret"] == "env"
        assert re.fullmatch(r"…\w{4}", d["account"]), d["account"]
        assert d["account"].endswith(ENV["STRIPE_ACCOUNT_ID"][-4:])
        assert not d.get("error")
        assert len(d["items"]) == 8
        assert all(v == "ok" for v in d["items"].values()), d["items"]
        assert "sk_" not in str(d) and "whsec_" not in str(d)

    def test_status_client_forbidden(self, tom):
        r = tom.get(f"{BASE_URL}/api/admin/stripe/status")
        assert r.status_code in (401, 403)

    def test_status_anon(self):
        assert requests.get(f"{BASE_URL}/api/admin/stripe/status").status_code in (401, 403)
        assert requests.post(f"{BASE_URL}/api/admin/stripe/resync").status_code in (401, 403)

    def test_resync_client_forbidden(self, tom):
        assert tom.post(f"{BASE_URL}/api/admin/stripe/resync").status_code in (401, 403)


# Idempotent resync
class TestResync:
    def test_resync_twice_no_dupes(self, admin, sk):
        for _ in range(2):
            r = admin.post(f"{BASE_URL}/api/admin/stripe/resync", timeout=90)
            assert r.status_code == 200
            d = r.json()
            assert not d.get("error"), d
            assert all(v == "ok" for v in d["items"].values()), d["items"]
        prods = [p for p in stripe.Product.list(active=True, limit=100).auto_paging_iter()
                 if (p.metadata or {}).get("fieldwork_plan")]
        assert sorted(p.metadata["fieldwork_plan"] for p in prods) == ["growth", "pro", "starter"]
        for p in prods:
            assert p.statement_descriptor == "FIELDWORK"
        amounts = {"starter": 4900, "growth": 14900, "pro": 39900}
        for plan, amt in amounts.items():
            prices = stripe.Price.list(lookup_keys=[f"fw_{plan}_monthly"], active=True, limit=10).data
            assert len(prices) == 1
            assert prices[0].unit_amount == amt and prices[0].recurring.interval == "month"
            prod = next(p for p in prods if p.metadata["fieldwork_plan"] == plan)
            assert len(stripe.Price.list(product=prod.id, active=True).data) == 1
        url = ENV["PUBLIC_BASE_URL"].strip('"').rstrip("/") + "/api/stripe/webhook"
        hooks = [w for w in stripe.WebhookEndpoint.list(limit=100).auto_paging_iter() if w.url == url]
        assert len(hooks) == 1
        cfgs = stripe.billing_portal.Configuration.list(is_default=True, active=True, limit=5).data
        assert len(cfgs) == 1
        c = stripe.billing_portal.Configuration.retrieve(cfgs[0].id, expand=["features.subscription_update.products"])
        assert c.features.subscription_cancel.enabled
        assert c.features.subscription_update.enabled
        assert len(c.features.subscription_update.products) == 3
        assert c.default_return_url.endswith("/portal/billing")


# Checkout session (not paid, expired afterwards)
class TestCheckout:
    def test_checkout_tom(self, tom, sk):
        b = tom.get(f"{BASE_URL}/api/billing")
        assert b.status_code == 200
        assert b.json()["active"] is False
        r = tom.post(f"{BASE_URL}/api/billing/checkout", json={"plan": "starter"}, timeout=60)
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["checkout_url"].startswith("https://checkout.stripe.com")
        assert d["session_id"].startswith("cs_test_")
        s = stripe.checkout.Session.retrieve(d["session_id"])
        try:
            assert s.automatic_tax.enabled is False
            assert s.consent_collection and s.consent_collection.terms_of_service == "required"
            assert s.mode == "subscription"
            assert s.success_url.endswith("/portal/billing?session_id={CHECKOUT_SESSION_ID}")
            st = tom.get(f"{BASE_URL}/api/billing/session/{d['session_id']}")
            assert st.status_code == 200
            assert st.json()["payment_status"] == "pending"
        finally:
            stripe.checkout.Session.expire(d["session_id"])
        assert stripe.checkout.Session.retrieve(d["session_id"]).status == "expired"

    def test_checkout_invalid_plan(self, tom):
        assert tom.post(f"{BASE_URL}/api/billing/checkout", json={"plan": "gold"}).status_code == 422

    def test_checkout_admin_forbidden(self, admin):
        assert admin.post(f"{BASE_URL}/api/billing/checkout", json={"plan": "starter"}).status_code in (401, 403)


# Webhook signature
class TestWebhook:
    def test_invalid_sig(self):
        r = requests.post(f"{BASE_URL}/api/stripe/webhook", data=b'{"type":"x"}',
                          headers={"stripe-signature": "t=1,v1=deadbeef", "Content-Type": "application/json"})
        assert r.status_code == 400

    def test_missing_sig(self):
        r = requests.post(f"{BASE_URL}/api/stripe/webhook", data=b'{}', headers={"Content-Type": "application/json"})
        assert r.status_code == 400

    def test_valid_sig_env_secret(self):
        import json, time
        secret = ENV["STRIPE_WEBHOOK_SECRET"]
        payload = json.dumps({"id": "evt_test_x", "object": "event", "type": "ping.test", "data": {"object": {"id": "x"}}})
        ts = int(time.time())
        sig = stripe.WebhookSignature._compute_signature(f"{ts}.{payload}", secret)
        r = requests.post(f"{BASE_URL}/api/stripe/webhook", data=payload,
                          headers={"stripe-signature": f"t={ts},v1={sig}", "Content-Type": "application/json"})
        assert r.status_code == 200, r.text


# Secrets not logged
def test_logs_no_secrets():
    pat = re.compile(r"(sk_(test|live)_[A-Za-z0-9]{10,}|rk_(test|live)_[A-Za-z0-9]{10,}|whsec_[A-Za-z0-9]{10,})")
    hits = []
    for f in glob.glob("/var/log/supervisor/backend*.log"):
        with open(f, errors="ignore") as fh:
            for line in fh:
                if pat.search(line):
                    hits.append(f"{f}: {line[:120]}")
    assert not hits, hits[:5]


# Regression
class TestRegression:
    def test_admin_clients(self, admin):
        r = admin.get(f"{BASE_URL}/api/admin/clients")
        assert r.status_code == 200
        assert len(r.json()) >= 3

    def test_billing_northside_active(self):
        s = login("maya@northsidedental.co", "Northside-Demo-2026")
        d = s.get(f"{BASE_URL}/api/billing").json()
        assert d["active"] is True and d["plan"] == "growth"

    def test_brightline_starter_tools_locked(self):
        s = login("sam@brightlinebikes.co", "Brightline-Demo-2026")
        d = s.get(f"{BASE_URL}/api/billing").json()
        assert d["plan"] == "starter" and d["emails_limit"] == 0
