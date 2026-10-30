# Phase 8 Part A: per-tool billing, honest menu, per-tool gating, admin comp/revoke
import os
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
HOST = BASE_URL.split("://", 1)[1]
BUILT = ["website-chatbot", "email-reply-drafter", "review-replies", "lead-follow-up"]
PRICES = {"website-chatbot": (900, 79), "email-reply-drafter": (300, 29), "review-replies": (600, 39), "lead-follow-up": (1200, 79)}
HIDDEN = ["quote-generator", "client-onboarding-docs", "invoice-chaser", "appointment-reminders", "crm-data-entry",
          "weekly-ops-report", "support-triage", "social-scheduler"]
TOM_ID = "user_4e972a9de9af"
BRIGHT_ID = "user_7de67cdec320"
BRIGHT_BOT = "bot_rPAafF8r3pe8rw"
TOM_BOT = "bot_yGu9CRD6b9Xsww"


def login(email, pw):
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/login", json={"email": email, "password": pw})
    assert r.status_code == 200, r.text
    s.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
    return s


@pytest.fixture(scope="module")
def admin():
    return login("admin@fieldwork.co", "Fieldwork-Admin-2026")


@pytest.fixture(scope="module")
def tom():
    return login("tom@haldenandsons.co", "Halden-Demo-2026")


@pytest.fixture(scope="module")
def north():
    return login("maya@northsidedental.co", "Northside-Demo-2026")


@pytest.fixture(scope="module")
def bright():
    return login("sam@brightlinebikes.co", "Brightline-Demo-2026")


# ---- public catalog / honest menu ----
class TestPublicCatalog:
    def test_tools_catalog(self):
        d = requests.get(f"{BASE_URL}/api/tools/catalog").json()
        assert [t["slug"] for t in d] == BUILT
        for t in d:
            assert (t["setup"], t["monthly"]) == PRICES[t["slug"]]

    def test_catalog_only_built(self):
        d = requests.get(f"{BASE_URL}/api/catalog").json()
        slugs = [x["slug"] for x in d]
        assert sorted(slugs) == sorted(BUILT)
        s = str(d).lower()
        for h in ["quote generator", "invoice chaser", "onboarding docs", "starter", "growth plan", "pro plan"]:
            assert h not in s, h


# ---- billing state + checkout ----
class TestBilling:
    def test_tom_billing_all_inactive(self, tom):
        d = tom.get(f"{BASE_URL}/api/billing").json()
        assert [t["slug"] for t in d["tools"]] == BUILT
        assert all(t["status"] == "inactive" for t in d["tools"]), d["tools"]
        assert d["active_count"] == 0 and d["discount_active"] is False

    def test_checkout_unknown_and_hidden(self, tom):
        assert tom.post(f"{BASE_URL}/api/billing/checkout", json={"tool": "nope"}).status_code == 404
        assert tom.post(f"{BASE_URL}/api/billing/checkout", json={"tool": "quote-generator"}).status_code == 404

    def test_checkout_session_has_setup_and_monthly(self, tom):
        r = tom.post(f"{BASE_URL}/api/billing/checkout", json={"tool": "review-replies"})
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["checkout_url"].startswith("https://checkout.stripe.com")
        assert d["session_id"].startswith("cs_test_")
        st = tom.get(f"{BASE_URL}/api/billing/session/{d['session_id']}").json()
        assert st["tool"] == "review-replies" and st["payment_status"] == "pending"

    def test_checkout_already_active_409(self, north):
        assert north.post(f"{BASE_URL}/api/billing/checkout", json={"tool": "website-chatbot"}).status_code == 409

    def test_cancel_inactive_409(self, tom):
        assert tom.post(f"{BASE_URL}/api/billing/tools/email-reply-drafter/cancel").status_code == 409

    def test_cancel_comped_409(self, north):
        r = north.post(f"{BASE_URL}/api/billing/tools/email-reply-drafter/cancel")
        assert r.status_code == 409 and "managed" in r.text

    def test_no_plan_fields(self, north):
        d = north.get(f"{BASE_URL}/api/billing").json()
        assert "plan" not in d
        # iteration_15: comped tools no longer count toward the bundle discount
        assert d["active_count"] == 0 and d["discount_active"] is False
        # comped tools never get the Stripe bundle price
        assert all(t["monthly_effective"] == t["monthly"] for t in d["tools"])


# ---- gating ----
class TestGating:
    def test_brightline_tools_locked(self, bright):
        d = bright.get(f"{BASE_URL}/api/portal/tools").json()
        assert d["access"] is False
        r = bright.post(f"{BASE_URL}/api/portal/tools/email/draft", json={"email": "Hi there can I book?", "intent": "Answer"})
        assert r.status_code == 402, r.text
        r = bright.post(f"{BASE_URL}/api/portal/tools/review/draft", json={"review": "Great bikes", "stars": 5, "platform": "Google"})
        assert r.status_code == 402, r.text
        assert bright.get(f"{BASE_URL}/api/portal/sequences").status_code == 402

    def test_brightline_chatbot_ok(self, bright):
        r = bright.get(f"{BASE_URL}/api/portal/chatbot")
        assert r.status_code == 200 and r.json()["active"] is True and r.json()["chats_limit"] == 2

    def test_northside_all_tools(self, north):
        d = north.get(f"{BASE_URL}/api/portal/tools").json()
        assert d["access"] is True
        assert all(d["tools"].values()), d["tools"]
        assert north.get(f"{BASE_URL}/api/portal/sequences").status_code == 200

    def test_tom_chatbot_builder_inactive(self, tom):
        r = tom.get(f"{BASE_URL}/api/portal/chatbot")
        assert r.status_code == 200 and r.json()["active"] is False

    def test_tom_widget_chat_blocked(self):
        r = requests.post(f"{BASE_URL}/api/widget/{TOM_BOT}/chat", data='{"message":"hi","visitor_id":"v_test1"}',
                          headers={"Content-Type": "text/plain", "Origin": BASE_URL})
        # No domains + no tool: 403 comes before 402 (domain check runs first)
        assert r.status_code in (402, 403), r.text
        print("Tom widget chat:", r.status_code, r.text)


# ---- admin comp / revoke ----
class TestAdminComp:
    def test_revoke_and_comp_chatbot_brightline(self, admin, bright):
        r = admin.post(f"{BASE_URL}/api/admin/clients/{BRIGHT_ID}/tools/website-chatbot/comp", json={"on": False})
        assert r.status_code == 200, r.text
        try:
            assert {t["slug"]: t["status"] for t in r.json()["tools"]}["website-chatbot"] == "inactive"
            assert bright.get(f"{BASE_URL}/api/portal/chatbot").json()["active"] is False
            w = requests.post(f"{BASE_URL}/api/widget/{BRIGHT_BOT}/chat", data='{"message":"hi","visitor_id":"v_test2"}',
                              headers={"Content-Type": "text/plain", "Origin": BASE_URL})
            assert w.status_code == 402, w.text
        finally:
            r2 = admin.post(f"{BASE_URL}/api/admin/clients/{BRIGHT_ID}/tools/website-chatbot/comp", json={"on": True})
            assert r2.status_code == 200
        assert bright.get(f"{BASE_URL}/api/portal/chatbot").json()["active"] is True

    def test_comp_and_revoke_drafter_tom(self, admin, tom):
        r = admin.post(f"{BASE_URL}/api/admin/clients/{TOM_ID}/tools/email-reply-drafter/comp", json={"on": True})
        assert r.status_code == 200
        try:
            d = tom.get(f"{BASE_URL}/api/portal/tools").json()
            assert d["access"] is True and d["tools"]["email-reply-drafter"] is True and d["tools"]["review-replies"] is False
            b = tom.get(f"{BASE_URL}/api/billing").json()
            row = [t for t in b["tools"] if t["slug"] == "email-reply-drafter"][0]
            assert row["status"] == "active" and row["source"] == "comp"
        finally:
            admin.post(f"{BASE_URL}/api/admin/clients/{TOM_ID}/tools/email-reply-drafter/comp", json={"on": False})
        assert tom.get(f"{BASE_URL}/api/portal/tools").json()["access"] is False

    def test_comp_unknown_tool_404(self, admin):
        assert admin.post(f"{BASE_URL}/api/admin/clients/{TOM_ID}/tools/bogus/comp", json={"on": True}).status_code == 404

    def test_comp_requires_admin(self, tom):
        assert tom.post(f"{BASE_URL}/api/admin/clients/{TOM_ID}/tools/review-replies/comp", json={"on": True}).status_code in (401, 403)

    def test_stripe_status(self, admin):
        d = admin.get(f"{BASE_URL}/api/admin/stripe/status").json()
        assert d["items"]["tool products + prices"] == "ok"
        assert d["items"]["bundle discount"] == "ok"


# ---- regression ----
class TestRegression:
    def test_auth_me_logout(self):
        s = login("tom@haldenandsons.co", "Halden-Demo-2026")
        assert s.get(f"{BASE_URL}/api/auth/me").json()["email"] == "tom@haldenandsons.co"
        assert s.post(f"{BASE_URL}/api/auth/logout").status_code == 200

    def test_bad_login(self):
        assert requests.post(f"{BASE_URL}/api/auth/login", json={"email": "tom@haldenandsons.co", "password": "x"}).status_code in (401, 429)
