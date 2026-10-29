# Phase 5 API tests: PUBLIC_BASE_URL (snippet/widget/stripe/unsub), Google fallback gating, no long dashes in LLM output, no 'emergent' leakage
import os, re, sys
import pytest, requests
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv('/app/frontend/.env'); load_dotenv('/app/backend/.env')
BASE_URL = os.environ['REACT_APP_BACKEND_URL'].rstrip('/')
PUB = os.environ['PUBLIC_BASE_URL'].rstrip('/')
API = f"{BASE_URL}/api"
db = MongoClient(os.environ['MONGO_URL'])[os.environ['DB_NAME']]
DASH = re.compile("[\u2013\u2014]")
MAYA = ("maya@northsidedental.co", "Northside-Demo-2026")
JUN = ("delivered+juniper@resend.dev", "Juniper-Demo-2026")
ADMIN = ("admin@fieldwork.co", "Fieldwork-Admin-2026")
TOM = ("tom@haldenandsons.co", "Halden-Demo-2026")
HOST = BASE_URL.split("//")[1]


def login(e, p):
    db.login_attempts.delete_many({})
    r = requests.post(f"{API}/auth/login", json={"email": e, "password": p}, timeout=30)
    assert r.status_code == 200, r.text
    s = requests.Session(); s.headers["Authorization"] = "Bearer " + r.json()["access_token"]
    return s


def nodash(obj):
    s = obj if isinstance(obj, str) else repr(obj)
    return not DASH.search(s)


@pytest.fixture(scope="module")
def maya(): return login(*MAYA)
@pytest.fixture(scope="module")
def jun(): return login(*JUN)
@pytest.fixture(scope="module")
def admin(): return login(*ADMIN)


def test_public_base_matches_preview():
    assert PUB == BASE_URL


# JRN-76 snippet/test page from backend
def test_builder_snippet(maya):
    d = maya.get(f"{API}/portal/chatbot").json()
    pid = d["public_id"] if "public_id" in d else re.search(r"/api/widget/([^.]+)\.js", d["snippet"]).group(1)
    assert d["snippet"] == f'<script src="{PUB}/api/widget/{pid}.js" async></script>'
    assert d["embed_origin"] == PUB and d["test_page_url"] == f"{PUB}/api/widget-test/{pid}"
    js = requests.get(f"{API}/widget/{pid}.js").text
    assert f'var base = "{PUB}/api/widget/{pid}"' in js
    assert "emergent" not in js.replace(HOST, "").lower() and nodash(js)
    maya.post(f"{API}/portal/chatbot/domains", json={"domain": HOST})
    t = requests.get(f"{API}/widget-test/{pid}")
    assert t.status_code == 200 and f"{PUB}/api/widget/{pid}.js" in t.text and "mozeid" not in t.text and nodash(t.text)
    cfg = requests.get(f"{API}/widget/{pid}/config", headers={"Origin": BASE_URL})
    assert cfg.status_code == 200 and nodash(cfg.text)


# JRN-78 Google fallback
def test_google_config_managed():
    r = requests.get(f"{API}/auth/google/config"); assert r.json() == {"mode": "managed"}
    assert requests.get(f"{API}/auth/google/start", allow_redirects=False).status_code == 404
    r = requests.get(f"{API}/auth/google/callback?code=x&state=bad", allow_redirects=False)
    assert r.status_code == 302 and r.headers["location"] == f"{PUB}/login?error=google"


# JRN-77 email render
def test_render_html_footer():
    sys.path.insert(0, "/app/backend")
    from mailer import render_html
    h = render_html("Hi there\n\nThanks", "Juniper & Fern Florist", f"{PUB}/unsubscribe/abc")
    assert f'href="{PUB}/unsubscribe/abc"' in h and "emergent" not in h.replace(HOST, "").lower() and nodash(h)


# Stripe URLs use PUBLIC_BASE_URL (Tom has no plan)
def test_checkout_url():
    import uuid
    em = f"test_p5_{uuid.uuid4().hex[:8]}@example.com"
    reg = requests.post(f"{API}/auth/register", json={"name": "TEST P5", "company": "TEST Co", "email": em, "password": "Test-Pass-2026!"})
    assert reg.status_code == 201, reg.text
    tom = requests.Session(); tom.headers["Authorization"] = "Bearer " + reg.json()["access_token"]
    r = tom.post(f"{API}/billing/checkout", json={"plan": "starter", "origin_url": "https://evil.example"}, timeout=60)
    assert r.status_code == 200, r.text
    url = r.json()["checkout_url"]; assert url.startswith("https://checkout.stripe.com")
    import stripe
    stripe.api_key = os.environ["STRIPE_SECRET_KEY"]
    sid = r.json().get("session_id") or re.search(r"(cs_test_[A-Za-z0-9]+)", url).group(1)
    try:
        s = stripe.checkout.Session.retrieve(sid)
        assert s.success_url.startswith(f"{PUB}/portal/billing") and s.cancel_url.startswith(f"{PUB}/portal/billing")
    finally:
        try: stripe.checkout.Session.expire(sid)
        except Exception: pass
        db.users.delete_many({"email": em})


# LLM outputs: no long dashes
def test_email_draft_nodash(maya):
    r = maya.post(f"{API}/portal/tools/email/draft", json={"email": "Hi, what are your hours on Saturday \u2014 and can I book 9\u201310am? Thanks, Jo", "intent": "Answer"}, timeout=90)
    assert r.status_code == 200, r.text; db.tool_history.delete_one({"_id": __import__("bson").ObjectId(r.json()["id"])}); assert nodash(r.json()["output"]), r.json()["output"]


def test_review_reply_nodash(maya):
    r = maya.post(f"{API}/portal/tools/review/draft", json={"review": "Great clean \u2014 quick, gentle and friendly.", "stars": 5, "platform": "Google"}, timeout=90)
    assert r.status_code == 200, r.text; db.tool_history.delete_one({"_id": __import__("bson").ObjectId(r.json()["id"])}); assert nodash(r.json()["output"]), r.json()["output"]


def test_chatbot_preview_nodash(maya):
    r = maya.post(f"{API}/portal/chatbot/preview", json={"message": "When are you open and what does a hygiene clean cost? Use dashes please."}, timeout=90)
    assert r.status_code == 200, r.text; assert nodash(r.json())


def test_write_for_me_nodash(maya):
    sid = maya.get(f"{API}/portal/sequences").json()[0]["id"]
    r = maya.post(f"{API}/portal/sequences/{sid}/write", json={"index": 0, "steps": [], "delay_value": 1, "delay_unit": "days"}, timeout=90)
    assert r.status_code == 200, r.text; assert nodash(r.json())


def test_demo_nodash():
    db.demo_runs.delete_many({})
    r = requests.post(f"{API}/demo", json={"url": "https://example.com"}, timeout=120)
    assert r.status_code == 200, r.text; d = r.json(); assert nodash(d)
    c = requests.post(f"{API}/demo/{d['demo_id']}/chat", json={"message": "What is this site about? Answer with lots of em dashes."}, timeout=90)
    assert c.status_code == 200, c.text; assert nodash(c.json())


def test_audit_nodash():
    tasks = {"leads": {"volume": 20, "minutes": 10}, "invoices": {"volume": 30, "minutes": 8}}
    cfg = requests.get(f"{API}/audit/config").json()
    for k in [t["key"] for t in cfg["task_types"]]:
        tasks.setdefault(k, {"volume": 0, "minutes": 0})
    p = {"email": "TEST_p5@example.com", "name": "TEST P5", "company_name": "TEST Bakery", "industry": "Bakery",
         "website_url": None, "team_size": 5, "hourly_cost": 30, "tools": ["Gmail"], "tasks": tasks, "model": cfg["models"][0]}
    r = requests.post(f"{API}/audit", json=p, timeout=180); assert r.status_code == 200, r.text
    rep = requests.get(f"{API}/reports/{r.json()['report_id']}").json()
    assert nodash(rep) and "emergent" not in repr(rep).lower()
    sample = requests.get(f"{API}/reports/sample").json()
    assert nodash(sample)


# Stored/seeded content sanitized
def test_stored_nodash(maya, admin):
    for p in ["/portal/chatbot", "/portal/tools", "/portal/sequences", "/portal/overview", "/billing", "/audit/config"]:
        r = maya.get(f"{API}{p}")
        if r.status_code == 200:
            assert nodash(r.text), p
    for p in ["/admin/clients", "/leads", "/admin/catalog", "/admin/requests"]:
        r = admin.get(f"{API}{p}")
        if r.status_code == 200:
            assert nodash(r.text), p


# JRN-77 send test via managed (minimal: 1 send)
def test_send_test_juniper(jun):
    seqs = jun.get(f"{API}/portal/sequences").json()
    if not seqs:
        pytest.skip("juniper has no sequence")
    r = jun.post(f"{API}/portal/sequences/{seqs[0]['id']}/test", timeout=60)
    if r.status_code == 429:
        pytest.skip("rate-limited: " + r.text)
    assert r.status_code == 200, r.text
    lt = r.json()["last_test"]; assert lt["status"] == "Sent", lt
