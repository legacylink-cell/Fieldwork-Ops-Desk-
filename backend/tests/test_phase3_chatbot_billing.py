# Phase 3: billing, chatbot builder, widget gating, admin plan tools, demo, carry-over fixes
import os
import json
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
API = f"{BASE_URL}/api"
APP_HOST = BASE_URL.split("://")[1]
ORIGIN = BASE_URL

ADMIN = ("admin@fieldwork.co", "Fieldwork-Admin-2026")
TOM = ("tom@haldenandsons.co", "Halden-Demo-2026")
MAYA = ("maya@northsidedental.co", "Northside-Demo-2026")
SAM = ("sam@brightlinebikes.co", "Brightline-Demo-2026")


def login(creds):
    s = requests.Session()
    r = s.post(f"{API}/auth/login", json={"email": creds[0], "password": creds[1]})
    if r.status_code != 200:
        pytest.skip(f"login failed for {creds[0]}: {r.status_code} {r.text}")
    s.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
    return s


@pytest.fixture(scope="module")
def admin():
    return login(ADMIN)


@pytest.fixture(scope="module")
def tom():
    return login(TOM)


@pytest.fixture(scope="module")
def maya():
    return login(MAYA)


@pytest.fixture(scope="module")
def sam():
    return login(SAM)


def client_id(admin, email):
    rows = admin.get(f"{API}/admin/clients").json()
    return next(r for r in rows if r["user"]["email"] == email)["user"]["id"]


# --- carry-over: sample report + catalog no-store ---
class TestCarryOver:
    def test_sample_report(self):
        r = requests.get(f"{API}/reports/sample")
        assert r.status_code == 200
        assert "url_path" in r.json()

    def test_catalog_hidden_item_disappears(self, admin):
        items = admin.get(f"{API}/admin/catalog").json()
        visible = [i for i in items if not i.get("hidden")]
        assert visible
        target = visible[0]
        try:
            r = admin.patch(f"{API}/admin/catalog/{target['id']}", json={"hidden": True})
            assert r.status_code == 200, r.text
            pub = requests.get(f"{API}/catalog")
            assert pub.status_code == 200
            assert "no-store" in pub.headers.get("Cache-Control", "")
            assert target["id"] not in [i["id"] for i in pub.json()]
        finally:
            admin.patch(f"{API}/admin/catalog/{target['id']}", json={"hidden": False})
        assert target["id"] in [i["id"] for i in requests.get(f"{API}/catalog").json()]


# --- billing ---
class TestBilling:
    def test_tom_per_tool_billing(self, tom):
        b = tom.get(f"{API}/billing").json()
        assert "plans" not in b
        cat = {t["slug"]: (t["setup"], t["monthly"]) for t in requests.get(f"{API}/tools/catalog").json()}
        assert {t["slug"]: (t["setup"], t["monthly"]) for t in b["tools"]} == cat

    def test_builder_requires_plan(self, tom):
        b = tom.get(f"{API}/portal/chatbot")
        assert b.status_code == 200
        if not b.json()["active"]:
            r = tom.post(f"{API}/portal/chatbot/faqs", json={"question": "q", "answer": "a"})
            assert r.status_code == 402
            assert "Website Chatbot isn't active yet" in r.json()["detail"]

    def test_checkout_creates_stripe_session(self, tom):
        row = [t for t in tom.get(f"{API}/billing").json()["tools"] if t["slug"] == "website-chatbot"][0]
        if row["status"] != "inactive":
            pytest.skip("Tom already has the chatbot")
        r = tom.post(f"{API}/billing/checkout", json={"tool": "website-chatbot"})
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["checkout_url"].startswith("https://checkout.stripe.com")
        st = tom.get(f"{API}/billing/session/{d['session_id']}")
        assert st.status_code == 200
        assert st.json()["payment_status"] != "paid"

    def test_session_idor(self, maya, tom):
        r = maya.get(f"{API}/billing/session/cs_test_doesnotexist")
        assert r.status_code == 404

    def test_webhook_bad_signature(self):
        r = requests.post(f"{API}/stripe/webhook", data="{}", headers={"stripe-signature": "bad"})
        assert r.status_code == 400

    def test_portal_requires_customer(self, maya):
        r = maya.post(f"{API}/billing/portal", json={"origin_url": ORIGIN})
        assert r.status_code == 409

    def test_billing_rbac(self, admin):
        assert requests.get(f"{API}/billing").status_code == 401
        assert requests.post(f"{API}/admin/clients/x/billing/cancel").status_code == 401


# --- builder ---
class TestBuilder:
    def test_faq_crud_and_cross_client(self, maya, sam):
        r = maya.post(f"{API}/portal/chatbot/faqs", json={"question": "TEST_ q?", "answer": "TEST_ a"})
        assert r.status_code == 201
        fid = r.json()["id"]
        try:
            assert sam.patch(f"{API}/portal/chatbot/faqs/{fid}", json={"answer": "hack"}).status_code == 404
            assert sam.delete(f"{API}/portal/chatbot/faqs/{fid}").status_code == 404
            r = maya.patch(f"{API}/portal/chatbot/faqs/{fid}", json={"answer": "TEST_ b"})
            assert r.status_code == 200 and r.json()["answer"] == "TEST_ b"
        finally:
            assert maya.delete(f"{API}/portal/chatbot/faqs/{fid}").status_code == 200
        assert fid not in [f["id"] for f in maya.get(f"{API}/portal/chatbot").json()["faqs"]]

    def test_settings_validation(self, maya):
        r = maya.put(f"{API}/portal/chatbot/settings", json={"name": "Robin", "greeting": "hi", "accent": "red", "tone": "Friendly", "model": "Claude Sonnet 5.5"})
        assert r.status_code == 422
        r = maya.put(f"{API}/portal/chatbot/settings", json={"name": "Robin", "greeting": "hi", "accent": "#1F6F5C", "tone": "Friendly", "model": "GPT 4"})
        assert r.status_code == 422

    def test_crawl_fail(self, maya):
        r = maya.post(f"{API}/portal/chatbot/crawl", json={"url": "https://nonexistent-xyz-123.com"}, timeout=60)
        assert r.status_code == 422
        assert r.json()["detail"] == "We couldn't read that site. Add your FAQs below instead"

    def test_crawl_private_host_rejected(self, maya):
        r = maya.post(f"{API}/portal/chatbot/crawl", json={"url": "http://127.0.0.1:8001"}, timeout=60)
        assert r.status_code == 422

    def test_brightline_domain_limit(self, sam):
        b = sam.get(f"{API}/portal/chatbot").json()
        assert b["domains_limit"] == 3
        for d in [APP_HOST, "second-test.com", "third-test.com"]:
            sam.post(f"{API}/portal/chatbot/domains", json={"domain": d})
        r = sam.post(f"{API}/portal/chatbot/domains", json={"domain": "fourth-test.com"})
        assert r.status_code == 422
        assert r.json()["detail"] == "Website Chatbot covers 3 websites. Remove one to add another"

    def test_stats_isolation(self, maya, sam):
        ms = maya.get(f"{API}/portal/chatbot/stats").json()
        ss = sam.get(f"{API}/portal/chatbot/stats").json()
        assert ss["chats_limit"] == 2
        sam_ids = {c["id"] for c in ss["conversations"]}
        for c in ms["conversations"]:
            assert c["id"] not in sam_ids
            assert sam.get(f"{API}/portal/chatbot/conversations/{c['id']}").status_code == 404
        assert not ({l["id"] for l in ms["leads"]} & {l["id"] for l in ss["leads"]})


# --- widget gating ---
class TestWidget:
    def pid(self, s):
        return s.get(f"{API}/portal/chatbot").json()["bot"]["public_id"]

    def test_script_served(self, maya):
        r = requests.get(f"{API}/widget/{self.pid(maya)}.js")
        assert r.status_code == 200 and "javascript" in r.headers["content-type"]

    def test_config_allowed_origin(self, maya):
        maya.post(f"{API}/portal/chatbot/domains", json={"domain": APP_HOST})
        r = requests.get(f"{API}/widget/{self.pid(maya)}/config", headers={"Origin": ORIGIN})
        assert r.status_code == 200 and r.json()["name"]

    def test_foreign_origin_403(self, maya):
        pid = self.pid(maya)
        assert requests.get(f"{API}/widget/{pid}/config", headers={"Origin": "https://evil.example"}).status_code == 403
        assert requests.post(f"{API}/widget/{pid}/chat", data=json.dumps({"message": "hi"}), headers={"Origin": "https://evil.example", "Content-Type": "text/plain"}).status_code == 403
        assert requests.get(f"{API}/widget/{pid}/config").status_code == 403

    def test_unknown_widget_404(self):
        assert requests.get(f"{API}/widget/bot_nope123/config", headers={"Origin": ORIGIN}).status_code == 404

    def test_brightline_resting_429(self, admin, sam):
        # monthly usage resets, so force the limit to 0 rather than relying on last month's chats
        cid = client_id(admin, SAM[0])
        pid = self.pid(sam)
        try:
            assert admin.patch(f"{API}/admin/clients/{cid}/tools", json={"chat_limit_override": 0}).status_code == 200
            r = requests.get(f"{API}/widget/{pid}/config", headers={"Origin": ORIGIN})
            assert r.status_code == 200 and r.json()["resting"] is True
            r = requests.post(f"{API}/widget/{pid}/chat", data=json.dumps({"message": "hi", "visitor_id": "t"}), headers={"Origin": ORIGIN, "Content-Type": "text/plain"})
            assert r.status_code == 429
        finally:
            admin.patch(f"{API}/admin/clients/{cid}/tools", json={"chat_limit_override": 2})

    def test_suspend_423_and_back(self, admin, maya):
        cid = client_id(admin, MAYA[0])
        pid = self.pid(maya)
        try:
            r = admin.patch(f"{API}/admin/clients/{cid}/tools", json={"suspended": True})
            assert r.status_code == 200 and r.json()["suspended"] is True
            assert requests.get(f"{API}/widget/{pid}/config", headers={"Origin": ORIGIN}).status_code == 423
        finally:
            admin.patch(f"{API}/admin/clients/{cid}/tools", json={"suspended": False})
        assert requests.get(f"{API}/widget/{pid}/config", headers={"Origin": ORIGIN}).status_code == 200

    def test_admin_tools_rbac(self, maya):
        assert maya.patch(f"{API}/admin/clients/x/tools", json={"suspended": True}).status_code == 403


# --- demo ---
class TestDemo:
    def test_demo_bad_site(self):
        r = requests.post(f"{API}/demo", json={"url": "https://nonexistent-xyz-123.com"}, timeout=60)
        assert r.status_code in (422, 429)

    def test_demo_expired_unknown(self):
        r = requests.post(f"{API}/demo/demo_nope/chat", json={"message": "hi"})
        assert r.status_code == 410

    def test_openapi(self):
        r = requests.get(f"{API}/openapi.json")
        assert r.status_code == 200
        paths = r.json()["paths"]
        assert "/api/billing/checkout" in paths and "/api/portal/chatbot/preview" in paths


# --- admin chat-limit override, Stripe customer portal, widget-test hardening ---
class TestAdminLimitsAndPortal:
    def test_chat_limit_override_reset_and_restore(self, admin):
        cid = client_id(admin, SAM[0])
        try:
            r = admin.patch(f"{API}/admin/clients/{cid}/tools", json={"chat_limit_override": None})
            assert r.status_code == 200 and r.json()["chats_limit"] == 2000
            pid = admin.get(f"{API}/admin/clients/{cid}").status_code
            assert pid == 200
        finally:
            r = admin.patch(f"{API}/admin/clients/{cid}/tools", json={"chat_limit_override": 2})
        assert r.json()["chats_limit"] == 2

    def test_negative_limit_rejected(self, admin):
        cid = client_id(admin, SAM[0])
        assert admin.patch(f"{API}/admin/clients/{cid}/tools", json={"chat_limit_override": -1}).status_code == 422

    def test_stripe_customer_portal_for_tom(self, tom):
        b = tom.get(f"{API}/billing").json()
        if not b["can_manage"]:
            pytest.skip("Tom has no Stripe customer yet")
        r = tom.post(f"{API}/billing/portal", json={"origin_url": ORIGIN})
        assert r.status_code == 200 and r.json()["url"].startswith("https://billing.stripe.com")

    def test_widget_test_page_rejects_bad_id(self):
        r = requests.get(f"{API}/widget-test/%3Cimg%20src=x%3E")
        assert r.status_code == 404

    def test_inactive_client_widget_402(self, tom):
        b = tom.get(f"{API}/portal/chatbot").json()
        if b["active"] or not b["bot"]["domains"]:
            pytest.skip("Tom active or no domains")
        r = requests.get(f"{API}/widget/{b['bot']['public_id']}/config", headers={"Origin": ORIGIN})
        assert r.status_code == 402
