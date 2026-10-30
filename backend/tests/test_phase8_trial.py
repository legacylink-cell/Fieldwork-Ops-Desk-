# Phase 8 trial add-on: verification, one-trial-per-email, caps, chatbot limits, reminder, expiry, extend, seeded accounts
import os
import time
import uuid
import subprocess
from datetime import datetime, timezone, timedelta

import pytest
import requests
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv("/app/backend/.env")
load_dotenv("/app/frontend/.env")
BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
BUILT = ["website-chatbot", "email-reply-drafter", "review-replies", "lead-follow-up"]
RUN = uuid.uuid4().hex[:6]
EMAIL1 = f"delivered+TEST_trial{RUN}@resend.dev"
EMAIL2 = f"Delivered+TEST_trial{RUN}+X@resend.dev"
PW = "Trial-Test-2026"
MSG_STARTED = "Your email is verified. Your 14-day free trial of every tool has started."
MSG_EXPIRED = "This link has expired. We've sent you a new one."


def token(email, expired=False):
    args = ["python", "/app/scripts/verify_token.py", email] + (["--expired"] if expired else [])
    return subprocess.check_output(args, text=True).strip()


def register(email):
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/register", json={"name": "TEST Trial", "company": "TEST Co", "email": email, "password": PW})
    assert r.status_code == 201, r.text
    s.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
    return s


def login(email, pw):
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/login", json={"email": email, "password": pw})
    assert r.status_code == 200, r.text
    s.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
    return s


def uid(email):
    return db.users.find_one({"email": email.lower()})["_id"]


@pytest.fixture(scope="module")
def admin():
    return login("admin@fieldwork.co", "Fieldwork-Admin-2026")


@pytest.fixture(scope="module")
def u1():
    db.trial_claims.delete_many({})
    s = register(EMAIL1)
    yield s
    # cleanup
    for e in (EMAIL1, EMAIL2):
        d = db.users.find_one({"email": e.lower()})
        if d:
            for c in ("tool_history", "conversations", "bots"):
                db[c].delete_many({"client_id": d["_id"]})
            db.users.delete_one({"_id": d["_id"]})
    db.trial_claims.delete_many({})


class TestTrial:
    # JRN-118 unverified
    def test_unverified_state(self, u1):
        t = u1.get(f"{BASE_URL}/api/portal/trial").json()
        assert t["email_verified"] is False and t["status"] is None
        assert u1.get(f"{BASE_URL}/api/portal/tools").json()["access"] is False

    def test_resend_rate_limit(self, u1):
        codes = [u1.post(f"{BASE_URL}/api/auth/verify/resend").status_code for _ in range(6)]
        assert codes[:5] == [200] * 5 and codes[5] == 429, codes

    # JRN-119 verify starts trial
    def test_verify_starts_trial(self, u1):
        r = requests.post(f"{BASE_URL}/api/auth/verify", json={"token": token(EMAIL1)})
        assert r.status_code == 200, r.text
        assert r.json()["message"] == MSG_STARTED and r.json()["trial"] == "running"
        t = u1.get(f"{BASE_URL}/api/portal/trial").json()
        assert t["status"] == "running" and t["days_left"] == 14
        assert sorted(m["slug"] for m in t["meters"]) == sorted(BUILT)
        assert all(m["used"] == 0 for m in t["meters"])
        caps = {m["slug"]: m["cap"] for m in t["meters"]}
        assert caps == {"website-chatbot": 50, "email-reply-drafter": 10, "review-replies": 10, "lead-follow-up": 25}
        tools = u1.get(f"{BASE_URL}/api/portal/tools").json()
        assert tools["access"] is True and all(tools["tools"].values())
        b = u1.get(f"{BASE_URL}/api/billing").json()
        assert all(x["status"] == "trial" for x in b["tools"]) and b["discount_active"] is False and b["active_count"] == 0

    # JRN-120 reused / expired link
    def test_reused_and_expired_link(self, u1):
        t = token(EMAIL1)
        assert requests.post(f"{BASE_URL}/api/auth/verify", json={"token": t}).status_code == 200
        r = requests.post(f"{BASE_URL}/api/auth/verify", json={"token": t})
        assert r.status_code == 400 and r.json()["detail"] == MSG_EXPIRED
        r = requests.post(f"{BASE_URL}/api/auth/verify", json={"token": token(EMAIL1, expired=True)})
        assert r.status_code == 400 and r.json()["detail"] == MSG_EXPIRED
        assert u1.get(f"{BASE_URL}/api/portal/trial").json()["status"] == "running"

    # JRN-121 one trial per normalised email
    def test_second_account_trial_used(self, u1):
        s = register(EMAIL2)
        r = requests.post(f"{BASE_URL}/api/auth/verify", json={"token": token(EMAIL2)})
        assert r.status_code == 200 and r.json()["trial"] == "used"
        assert "already had a free trial" in r.json()["message"]
        assert s.get(f"{BASE_URL}/api/portal/trial").json()["status"] == "used"
        assert s.get(f"{BASE_URL}/api/portal/tools").json()["access"] is False
        assert all(x["status"] == "inactive" for x in s.get(f"{BASE_URL}/api/billing").json()["tools"])
        assert s.post(f"{BASE_URL}/api/portal/tools/email/draft", json={"email": "Hi, are you open?"}).status_code == 402

    # JRN-122 email draft cap (1 real LLM draft + 9 seeded)
    def test_email_draft_cap(self, u1):
        r = u1.post(f"{BASE_URL}/api/portal/tools/email/draft", json={"email": "Hi, do you work weekends? Thanks, Ann", "intent": "Answer"}, timeout=90)
        assert r.status_code == 200, r.text
        now = datetime.now(timezone.utc).isoformat()
        db.tool_history.insert_many([{"client_id": uid(EMAIL1), "tool": "email", "input": {"email": "x", "intent": "Answer"}, "output": "TEST",
                                      "model": "m", "seconds": 0, "created_at": now} for _ in range(9)])
        m = {x["slug"]: x for x in u1.get(f"{BASE_URL}/api/portal/trial").json()["meters"]}
        assert m["email-reply-drafter"]["used"] == 10
        r = u1.post(f"{BASE_URL}/api/portal/tools/email/draft", json={"email": "Hi again"})
        assert r.status_code == 402
        assert r.json()["detail"] == "You've used your trial allowance for Email Reply Drafter. Get started to keep going."

    def test_review_cap(self, u1):
        now = datetime.now(timezone.utc).isoformat()
        db.tool_history.insert_many([{"client_id": uid(EMAIL1), "tool": "review", "input": {"review": "x", "stars": 5, "platform": "Google"},
                                      "output": "TEST", "model": "m", "seconds": 0, "created_at": now} for _ in range(10)])
        r = u1.post(f"{BASE_URL}/api/portal/tools/review/draft", json={"review": "Great", "stars": 5})
        assert r.status_code == 402 and "Review Replies" in r.json()["detail"]

    # JRN-123 chatbot 1 domain, 50 chats
    def test_chatbot_domain_and_chat_cap(self, u1):
        b = u1.get(f"{BASE_URL}/api/portal/chatbot").json()
        assert b["active"] is True and b["domains_limit"] == 1 and b["chats_limit"] == 50
        assert u1.post(f"{BASE_URL}/api/portal/chatbot/domains", json={"domain": "test-one.example.com"}).status_code == 200
        r = u1.post(f"{BASE_URL}/api/portal/chatbot/domains", json={"domain": "test-two.example.com"})
        assert r.status_code == 422, r.text
        pid = b["bot"]["public_id"]
        h = {"Origin": "https://test-one.example.com"}
        assert requests.get(f"{BASE_URL}/api/widget/{pid}/config", headers=h).json()["resting"] is False
        now = datetime.now(timezone.utc).isoformat()
        db.conversations.insert_many([{"client_id": uid(EMAIL1), "bot_id": "x", "visitor_id": "t", "origin": "test-one.example.com", "month": "2000-01",
                                       "messages": [], "created_at": now} for _ in range(50)])
        assert requests.get(f"{BASE_URL}/api/widget/{pid}/config", headers=h).json()["resting"] is True
        assert requests.post(f"{BASE_URL}/api/widget/{pid}/chat", headers=h, json={"message": "hi", "visitor_id": "v1"}).status_code == 429

    # JRN-124 reminder once
    def test_reminder(self, admin, u1):
        cid = uid(EMAIL1)
        ends = (datetime.now(timezone.utc) + timedelta(days=2.9)).isoformat()
        assert admin.post(f"{BASE_URL}/api/admin/clients/{cid}/trial/ends-at", json={"ends_at": ends}).status_code == 200
        doc = None
        for _ in range(36):  # mailer retries at 0/5/20/60s when the managed mailer rate-limits
            doc = db.users.find_one({"_id": cid})
            if doc["trial"].get("reminder_message_id"):
                break
            time.sleep(3)
        assert doc["trial"]["reminded"] is True and doc["trial"].get("reminder_message_id"), doc["trial"]
        mid, at = doc["trial"]["reminder_message_id"], doc["trial"]["reminded_at"]
        ends = (datetime.now(timezone.utc) + timedelta(days=2.8)).isoformat()
        admin.post(f"{BASE_URL}/api/admin/clients/{cid}/trial/ends-at", json={"ends_at": ends})
        time.sleep(5)
        doc = db.users.find_one({"_id": cid})
        assert doc["trial"]["reminder_message_id"] == mid and doc["trial"]["reminded_at"] == at

    # JRN-127 extend
    def test_extend(self, admin, u1):
        cid = uid(EMAIL1)
        before = datetime.fromisoformat(db.users.find_one({"_id": cid})["trial"]["ends_at"])
        r = admin.post(f"{BASE_URL}/api/admin/clients/{cid}/trial/extend")
        assert r.status_code == 200
        after = datetime.fromisoformat(r.json()["ends_at"])
        assert abs((after - before).total_seconds() - 7 * 86400) < 5
        assert u1.get(f"{BASE_URL}/api/portal/trial").json()["days_left"] == 10

    # JRN-125 expiry
    def test_expiry(self, admin, u1):
        cid = uid(EMAIL1)
        ends = (datetime.now(timezone.utc) - timedelta(days=0.01)).isoformat()
        assert admin.post(f"{BASE_URL}/api/admin/clients/{cid}/trial/ends-at", json={"ends_at": ends}).status_code == 200
        assert db.users.find_one({"_id": cid})["trial"]["status"] == "expired"
        t = u1.get(f"{BASE_URL}/api/portal/trial").json()
        assert t["status"] == "expired" and t["days_left"] == 0 and t["meters"] == []
        assert u1.get(f"{BASE_URL}/api/portal/tools").json()["access"] is False
        assert u1.post(f"{BASE_URL}/api/portal/tools/email/draft", json={"email": "x"}).status_code == 402
        u1.get(f"{BASE_URL}/api/portal/chatbot")
        pid = db.bots.find_one({"client_id": cid})["public_id"]
        r = requests.post(f"{BASE_URL}/api/widget/{pid}/chat", headers={"Origin": "https://test-one.example.com"}, json={"message": "hi", "visitor_id": "v2"})
        assert r.status_code == 402, r.text
        assert db.tool_history.count_documents({"client_id": cid}) >= 20
        assert db.bots.find_one({"client_id": cid})["domains"] == ["test-one.example.com"]
        # extend from expired brings it back
        r = admin.post(f"{BASE_URL}/api/admin/clients/{cid}/trial/extend")
        assert r.status_code == 200 and r.json()["status"] == "running" and r.json()["days_left"] == 7


# JRN-128 seeded accounts unaffected
@pytest.mark.parametrize("email,pw", [("maya@northsidedental.co", "Northside-Demo-2026"), ("sam@brightlinebikes.co", "Brightline-Demo-2026"),
                                      ("tom@haldenandsons.co", "Halden-Demo-2026")])
def test_seeded_no_trial(email, pw):
    s = login(email, pw)
    t = s.get(f"{BASE_URL}/api/portal/trial").json()
    assert t["status"] is None and t["meters"] == []
    assert all(x["status"] != "trial" for x in s.get(f"{BASE_URL}/api/billing").json()["tools"])


def test_northside_comped_no_discount():
    s = login("maya@northsidedental.co", "Northside-Demo-2026")
    b = s.get(f"{BASE_URL}/api/billing").json()
    assert all(x["status"] == "active" for x in b["tools"])
    assert b["active_count"] == 0 and b["discount_active"] is False
