# Phase 4 API tests: tools gating, brand voice, email/review drafts, models, history, sequences CRUD/leads, isolation, limits, suspension
import os, re, time
import pytest, requests
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv('/app/frontend/.env'); load_dotenv('/app/backend/.env')
BASE_URL = os.environ['REACT_APP_BACKEND_URL'].rstrip('/')
db = MongoClient(os.environ['MONGO_URL'])[os.environ['DB_NAME']]
MAYA = ("maya@northsidedental.co", "Northside-Demo-2026")
JUN = ("delivered+juniper@resend.dev", "Juniper-Demo-2026")
SAM = ("sam@brightlinebikes.co", "Brightline-Demo-2026")
ADMIN = ("admin@fieldwork.co", "Fieldwork-Admin-2026")


def login(e, p):
    db.login_attempts.delete_many({})
    r = requests.post(f"{BASE_URL}/api/auth/login", json={"email": e, "password": p}, timeout=30)
    assert r.status_code == 200, r.text
    s = requests.Session(); s.headers["Authorization"] = "Bearer " + r.json()["access_token"]
    return s


@pytest.fixture(scope="module")
def maya(): return login(*MAYA)
@pytest.fixture(scope="module")
def jun(): return login(*JUN)
@pytest.fixture(scope="module")
def sam(): return login(*SAM)
@pytest.fixture(scope="module")
def admin(): return login(*ADMIN)
@pytest.fixture(scope="module")
def maya_id(): return db.users.find_one({"email": MAYA[0]})["_id"]
@pytest.fixture(scope="module")
def maya_sid(maya): return maya.get(f"{BASE_URL}/api/portal/sequences").json()[0]["id"]


# JRN-56 Starter locked
def test_starter_locked(sam):
    r = sam.get(f"{BASE_URL}/api/portal/tools"); d = r.json()
    assert r.status_code == 200 and d["access"] is False and d["message"] == "Available on Growth and Pro"
    r = sam.post(f"{BASE_URL}/api/portal/tools/email/draft", json={"email": "hi", "intent": "Answer"})
    assert r.status_code == 402 and r.json()["detail"] == "Available on Growth and Pro"
    assert sam.get(f"{BASE_URL}/api/portal/sequences").status_code == 402


# JRN-57 brand voice persists
def test_voice_save(maya):
    cur = maya.get(f"{BASE_URL}/api/portal/tools").json()["voice"]
    r = maya.put(f"{BASE_URL}/api/portal/tools/voice", json={**cur, "tone": "Friendly", "signoff": "Maya", "avoid": ["cheap", " cheap "]})
    assert r.status_code == 200 and r.json()["voice"]["avoid"] == ["cheap"]
    g = maya.get(f"{BASE_URL}/api/portal/tools").json()
    assert g["voice"]["signoff"] == "Maya" and g["voice"]["tone"] == "Friendly" and g["access"] is True


# JRN-58/59 email draft
def test_email_empty(maya):
    r = maya.post(f"{BASE_URL}/api/portal/tools/email/draft", json={"email": "   ", "intent": "Answer"})
    assert r.status_code == 422 and r.json()["detail"] == "Paste the email you want to reply to"


def test_email_draft(maya):
    t = time.time()
    r = maya.post(f"{BASE_URL}/api/portal/tools/email/draft", json={"email": "Hi, this is Jordan. Can I move my cleaning from Thursday to Saturday morning? Thanks, Jordan", "intent": "Answer"}, timeout=60)
    el = time.time() - t
    assert r.status_code == 200, r.text
    d = r.json(); out = d["output"]
    print("EMAIL", el, d["model"], out)
    assert "maya" in out[-80:].lower() and "cheap" not in out.lower()
    assert d["model"] == "Claude Sonnet 5.5" and el < 15
    assert not re.search(r"\b(AI|language model)\b", out)
    assert d["id"]


# JRN-60/61 reviews
def test_review_one_star(maya):
    r = maya.post(f"{BASE_URL}/api/portal/tools/review/draft", json={"review": "Waited 50 minutes past my appointment time and nobody told me why. Terrible.", "stars": 1, "platform": "Google"}, timeout=60)
    assert r.status_code == 200, r.text
    out = r.json()["output"].lower(); print("REVIEW1", out)
    assert any(w in out for w in ["sorry", "apolog"])
    assert not any(w in out for w in ["refund", "discount", "free ", "voucher", "credit"])
    assert any(w in out for w in ["555-0142-7788", "hello@northsidedental", "get in touch", "call", "contact"])


def test_review_five_star(maya):
    r = maya.post(f"{BASE_URL}/api/portal/tools/review/draft", json={"review": "Dr. Shah was so gentle with my kids. Lovely team!", "stars": 5, "platform": "Yelp"}, timeout=60)
    assert r.status_code == 200
    out = r.json()["output"].lower(); print("REVIEW5", out)
    assert "thank" in out and r.json()["input"]["platform"] == "Yelp"


def test_review_validation(maya):
    assert maya.post(f"{BASE_URL}/api/portal/tools/review/draft", json={"review": "x", "stars": 6}).status_code == 422
    r = maya.post(f"{BASE_URL}/api/portal/tools/review/draft", json={"review": " ", "stars": 3})
    assert r.status_code == 422 and r.json()["detail"] == "Paste the review you want to reply to"


# JRN-62 model switching + Q-21 speed
@pytest.mark.parametrize("model", ["GPT 5.5", "Gemini 3.1 Pro"])
def test_models(maya, model):
    assert maya.put(f"{BASE_URL}/api/portal/tools/model", json={"model": model}).json()["model"] == model
    t = time.time()
    r = maya.post(f"{BASE_URL}/api/portal/tools/review/draft", json={"review": "Nice clean office.", "stars": 4, "platform": "Facebook"}, timeout=60)
    el = time.time() - t; print(model, el)
    assert r.status_code == 200 and r.json()["model"] == model
    assert el < 15, f"{model} took {el:.1f}s"


def test_restore_model(maya):
    assert maya.put(f"{BASE_URL}/api/portal/tools/model", json={"model": "Claude Sonnet 5.5"}).status_code == 200
    assert maya.put(f"{BASE_URL}/api/portal/tools/model", json={"model": "GPT-4"}).status_code == 422


# JRN-63 history newest first, max 20
def test_history(maya):
    h = maya.get(f"{BASE_URL}/api/portal/tools/history?tool=review").json()
    assert 1 <= len(h) <= 20
    ts = [x["created_at"] for x in h]; assert ts == sorted(ts, reverse=True)
    assert maya.get(f"{BASE_URL}/api/portal/tools/history/{h[0]['id']}").json()["id"] == h[0]["id"]


# JRN-72 isolation
def test_isolation(maya, jun, maya_sid):
    jsid = jun.get(f"{BASE_URL}/api/portal/sequences").json()[0]["id"]
    assert maya.get(f"{BASE_URL}/api/portal/sequences/{jsid}").status_code == 404
    assert maya.get(f"{BASE_URL}/api/portal/sequences/{jsid}/leads").status_code == 404
    assert maya.put(f"{BASE_URL}/api/portal/sequences/{jsid}", json={"name": "x", "steps": [{"subject": "a", "body": "b", "delay_value": 1, "delay_unit": "days"}]}).status_code == 404
    assert maya.post(f"{BASE_URL}/api/portal/sequences/{jsid}/test").status_code == 404
    jl = db.seq_leads.find_one({"client_id": db.users.find_one({"email": JUN[0]})["_id"]})
    if jl:
        assert maya.get(f"{BASE_URL}/api/portal/sequence-leads/{jl['_id']}").status_code == 404
        assert maya.post(f"{BASE_URL}/api/portal/sequence-leads/{jl['_id']}/status", json={"status": "Stop"}).status_code == 404
    hid = maya.get(f"{BASE_URL}/api/portal/tools/history?tool=review").json()[0]["id"]
    assert jun.get(f"{BASE_URL}/api/portal/tools/history/{hid}").status_code == 404
    assert maya.get(f"{BASE_URL}/api/portal/sequences/notanid").status_code == 404


# JRN-64/65 write step + Off-gate + validation
def test_write_step(maya, maya_sid):
    r = maya.post(f"{BASE_URL}/api/portal/sequences/{maya_sid}/write", json={"index": 0, "steps": [], "delay_value": 1, "delay_unit": "minutes"}, timeout=60)
    assert r.status_code == 200, r.text
    d = r.json(); print("WRITE", d)
    assert "{first_name}" in d["body"] and d["subject"] and "cheap" not in d["body"].lower()


def test_sequence_validation(maya, maya_sid):
    st = {"subject": "a", "body": "b", "delay_value": 1, "delay_unit": "days"}
    assert maya.put(f"{BASE_URL}/api/portal/sequences/{maya_sid}", json={"name": "x", "steps": [st] * 5}).status_code == 422
    assert maya.put(f"{BASE_URL}/api/portal/sequences/{maya_sid}", json={"name": "x", "steps": []}).status_code == 422
    assert maya.put(f"{BASE_URL}/api/portal/sequences/{maya_sid}", json={"name": "x", "steps": [{**st, "delay_unit": "weeks"}]}).status_code == 422


def test_off_blocks_enroll(maya, maya_sid):
    maya.post(f"{BASE_URL}/api/portal/sequences/{maya_sid}/state", json={"on": False})
    r = maya.post(f"{BASE_URL}/api/portal/sequences/{maya_sid}/leads", json={"name": "Off Test", "email": "delivered+off@resend.dev"})
    assert r.status_code == 409 and r.json()["detail"] == "Switch the sequence On to enroll leads"


# JRN-67 duplicate / invalid
def test_dup_invalid(maya, maya_sid, maya_id):
    maya.post(f"{BASE_URL}/api/portal/sequences/{maya_sid}/state", json={"on": True})
    try:
        r = maya.post(f"{BASE_URL}/api/portal/sequences/{maya_sid}/leads", json={"name": "TEST Dup", "email": "delivered+t4dup@resend.dev"})
        assert r.status_code == 201, r.text
        assert [s["status"] for s in r.json()["steps"]] == ["Scheduled", "Scheduled"]
        for em in ["DELIVERED+t4dup@resend.dev", "not-an-email", "a@b"]:
            r2 = maya.post(f"{BASE_URL}/api/portal/sequences/{maya_sid}/leads", json={"name": "x", "email": em})
            assert r2.status_code == 422 and r2.json()["detail"] == "That email is invalid or already enrolled", (em, r2.text)
        lid = r.json()["id"]
        r3 = maya.post(f"{BASE_URL}/api/portal/sequence-leads/{lid}/status", json={"status": "Replied"})
        assert r3.json()["status"] == "Replied" and all(s["status"] == "Stopped" for s in r3.json()["steps"])
    finally:
        maya.post(f"{BASE_URL}/api/portal/sequences/{maya_sid}/state", json={"on": False})
        db.seq_leads.delete_many({"client_id": maya_id}); db.seq_sends.delete_many({"client_id": maya_id})


# JRN-74 limit + admin override
def test_limit(maya, admin, maya_id, maya_sid):
    used = maya.get(f"{BASE_URL}/api/portal/tools").json()["emails_used"]
    try:
        r = admin.patch(f"{BASE_URL}/api/admin/clients/{maya_id}/tools", json={"email_limit_override": used})
        assert r.status_code == 200 and r.json()["email_limit_override"] == used
        seq = maya.get(f"{BASE_URL}/api/portal/sequences").json()[0]
        assert seq["limit_reached"] is True
        r = maya.post(f"{BASE_URL}/api/portal/sequences/{maya_sid}/test")
        assert r.status_code == 429 and r.json()["detail"] == "You've reached this month's email limit"
    finally:
        admin.patch(f"{BASE_URL}/api/admin/clients/{maya_id}/tools", json={"email_limit_override": None})
    assert maya.get(f"{BASE_URL}/api/portal/sequences").json()[0]["emails_limit"] == 1000


# JRN-71 suspension -> 423
def test_suspended(maya, admin, maya_id):
    try:
        admin.patch(f"{BASE_URL}/api/admin/clients/{maya_id}/tools", json={"suspended": True})
        r = maya.post(f"{BASE_URL}/api/portal/tools/email/draft", json={"email": "hi", "intent": "Answer"})
        assert r.status_code == 423
        g = maya.get(f"{BASE_URL}/api/portal/tools").json()
        assert g["access"] is False and g["reason"] == "suspended"
    finally:
        admin.patch(f"{BASE_URL}/api/admin/clients/{maya_id}/tools", json={"suspended": False})
    assert db.users.find_one({"_id": maya_id})["suspended"] is False


# JRN-69 unsubscribe public endpoint
def test_unsub_tokens():
    assert requests.post(f"{BASE_URL}/api/unsubscribe/preview").json()["message"] == "You're unsubscribed."
    assert requests.post(f"{BASE_URL}/api/unsubscribe/bogus-token-xyz").status_code == 404


def test_openapi_and_plans():
    o = requests.get(f"{BASE_URL}/api/openapi.json").json()["paths"]
    for p in ["/api/portal/tools/email/draft", "/api/portal/tools/review/draft", "/api/portal/sequences/{sid}/leads", "/api/unsubscribe/{token}", "/api/portal/sequence-leads/{lid}/status"]:
        assert p in o, p
