# Phase 8 iteration_16 retest: fixes from iteration_15 (verify auto-resend limit, reminder retry, canceling discount, follow-up 402, trial notes)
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
RUN = uuid.uuid4().hex[:6]
EMAIL_U = f"delivered+TEST_fixu{RUN}@resend.dev"
EMAIL_V = f"delivered+TEST_fixv{RUN}@resend.dev"
PW = "Trial-Test-2026"
MSG_EXPIRED = "This link has expired. We've sent you a new one."
MSG_ALREADY = "Your email is already verified. Sign in to continue."
CAP_FU = "You've used your trial allowance for Lead Follow-up. Get started to keep going."
NOTES = {
    "website-chatbot": "Free trial allowance: 50 chats on 1 website. Paid limits apply once you get started.",
    "email-reply-drafter": "Free trial allowance: 10 drafts. Paid limits apply once you get started.",
    "review-replies": "Free trial allowance: 10 replies. Paid limits apply once you get started.",
    "lead-follow-up": "Free trial allowance: 25 emails. Paid limits apply once you get started.",
}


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


def iso(days):
    return (datetime.now(timezone.utc) + timedelta(days=days)).isoformat()


@pytest.fixture(scope="module")
def admin():
    return login("admin@fieldwork.co", "Fieldwork-Admin-2026")


@pytest.fixture(scope="module")
def u():
    db.trial_claims.delete_many({})
    s = register(EMAIL_U)
    r = requests.post(f"{BASE_URL}/api/auth/verify", json={"token": token(EMAIL_U)})
    assert r.status_code == 200 and r.json()["trial"] == "running", r.text
    yield s
    if os.environ.get("KEEP_USERS"):
        return
    for e in (EMAIL_U, EMAIL_V):
        d = db.users.find_one({"email": e.lower()})
        if d:
            for c in ("tool_history", "conversations", "bots", "email_log", "sequences", "verify_requests", "email_verifications"):
                db[c].delete_many({"client_id": d["_id"]} if c not in ("verify_requests", "email_verifications") else {"user_id": d["_id"]})
            db.users.delete_one({"_id": d["_id"]})
    db.trial_claims.delete_many({})


@pytest.fixture(scope="module")
def v(u):
    return register(EMAIL_V)


# FIX 1: old-link auto-resend shares the 5/hour limit (unverified users only); verified users get no email
class TestVerifyLimit:
    def _used_token(self, email):
        t = token(email)
        import hashlib
        db.email_verifications.update_one({"token_hash": hashlib.sha256(t.encode()).hexdigest()}, {"$set": {"used_at": datetime.now(timezone.utc)}})
        return t

    def test_under_limit_resends_once(self, v):
        cid = uid(EMAIL_V)
        db.verify_requests.delete_many({"user_id": cid})
        db.verify_requests.insert_many([{"user_id": cid, "created_at": datetime.now(timezone.utc)} for _ in range(4)])
        t = token(EMAIL_V, expired=True)
        n = db.email_verifications.count_documents({"user_id": cid})
        r = requests.post(f"{BASE_URL}/api/auth/verify", json={"token": t})
        assert r.status_code == 400 and r.json()["detail"] == MSG_EXPIRED
        assert db.verify_requests.count_documents({"user_id": cid}) == 5
        assert db.email_verifications.count_documents({"user_id": cid}) == n + 1  # one new link sent

    def test_over_limit_no_send_same_copy(self, v):
        cid = uid(EMAIL_V)
        for used in (False, False, True):
            t = self._used_token(EMAIL_V) if used else token(EMAIL_V, expired=True)
            n = db.email_verifications.count_documents({"user_id": cid})
            r = requests.post(f"{BASE_URL}/api/auth/verify", json={"token": t})
            assert r.status_code == 400 and r.json()["detail"] == MSG_EXPIRED
            assert db.email_verifications.count_documents({"user_id": cid}) == n  # nothing sent
            assert db.verify_requests.count_documents({"user_id": cid}) == 5

    def test_verified_user_old_link_no_email(self, u):
        cid = uid(EMAIL_U)
        db.verify_requests.delete_many({"user_id": cid})
        for t in (self._used_token(EMAIL_U), token(EMAIL_U, expired=True)):
            n = db.email_verifications.count_documents({"user_id": cid})
            r = requests.post(f"{BASE_URL}/api/auth/verify", json={"token": t})
            assert r.status_code == 400 and r.json()["detail"] == MSG_ALREADY
            assert db.email_verifications.count_documents({"user_id": cid}) == n  # no new link
            assert db.verify_requests.count_documents({"user_id": cid}) == 0
        assert u.get(f"{BASE_URL}/api/portal/trial").json()["status"] == "running"  # trial untouched

    def test_resend_429_after_old_link_hits(self, v):
        cid = uid(EMAIL_V)
        db.verify_requests.delete_many({"user_id": cid})
        db.verify_requests.insert_many([{"user_id": cid, "created_at": datetime.now(timezone.utc)} for _ in range(5)])
        r = v.post(f"{BASE_URL}/api/auth/verify/resend")
        assert r.status_code == 429, r.text


# FIX 2: reminder retries on mailer failure with backoff (2, 4, 8, 16 min), gives up after 5, never re-sent after success
class TestReminder:
    def _attempts(self, cid):
        return db.users.find_one({"_id": cid})["trial"].get("reminder_attempts") or 0

    def test_failure_retries_then_gives_up(self, admin, u):
        cid = uid(EMAIL_U)
        # "cvv" in the greeting trips the mailer safety check -> MailError, no network send
        db.users.update_one({"_id": cid}, {"$set": {"name": "cvv", "trial.reminded": False, "trial.reminder_attempts": 0, "trial.reminder_failed": False},
                                           "$unset": {"trial.reminder_message_id": "", "trial.reminder_retry_at": ""}})
        assert admin.post(f"{BASE_URL}/api/admin/clients/{cid}/trial/ends-at", json={"ends_at": iso(2.9)}).status_code == 200
        time.sleep(2)
        t = db.users.find_one({"_id": cid})["trial"]
        assert t["reminder_attempts"] == 1 and t["reminded"] is False and t["reminder_retry_at"] > iso(1 / 1440), t  # ~2 min backoff
        # backoff holds: another tick right away doesn't retry
        admin.post(f"{BASE_URL}/api/admin/clients/{cid}/trial/ends-at", json={"ends_at": iso(2.9)})
        time.sleep(2)
        assert self._attempts(cid) == 1
        # fast-forward each backoff window
        for want in (2, 3, 4, 5):
            db.users.update_one({"_id": cid}, {"$set": {"trial.reminder_retry_at": iso(-0.001)}})
            admin.post(f"{BASE_URL}/api/admin/clients/{cid}/trial/ends-at", json={"ends_at": iso(2.9)})
            time.sleep(2)
            assert self._attempts(cid) == want
        t = db.users.find_one({"_id": cid})["trial"]
        assert t["reminded"] is True and t["reminder_failed"] is True and not t.get("reminder_message_id"), t
        db.users.update_one({"_id": cid}, {"$set": {"trial.reminder_retry_at": iso(-0.001)}})
        admin.post(f"{BASE_URL}/api/admin/clients/{cid}/trial/ends-at", json={"ends_at": iso(2.9)})
        time.sleep(2)
        assert self._attempts(cid) == 5  # gave up

    def test_success_not_resent(self, admin, u):
        cid = uid(EMAIL_U)
        db.users.update_one({"_id": cid}, {"$set": {"name": "TEST Trial", "trial.reminded": False, "trial.reminder_attempts": 0, "trial.reminder_failed": False},
                                           "$unset": {"trial.reminder_retry_at": ""}})
        admin.post(f"{BASE_URL}/api/admin/clients/{cid}/trial/ends-at", json={"ends_at": iso(2.9)})
        t = None
        for _ in range(40):
            t = db.users.find_one({"_id": cid})["trial"]
            if t.get("reminder_message_id"):
                break
            if (t.get("reminder_attempts") or 0) > 0 and not t.get("reminded"):  # mailer busy (429): skip the backoff window
                db.users.update_one({"_id": cid}, {"$set": {"trial.reminder_retry_at": iso(-0.001)}})
            time.sleep(5)
        assert t.get("reminder_message_id"), t
        mid = t["reminder_message_id"]
        r = admin.post(f"{BASE_URL}/api/admin/clients/{cid}/trial/extend")
        assert r.status_code == 200
        assert db.users.find_one({"_id": cid})["trial"]["reminded"] is True
        admin.post(f"{BASE_URL}/api/admin/clients/{cid}/trial/ends-at", json={"ends_at": iso(10)})
        assert db.users.find_one({"_id": cid})["trial"]["reminded"] is True
        admin.post(f"{BASE_URL}/api/admin/clients/{cid}/trial/ends-at", json={"ends_at": iso(2.8)})
        time.sleep(4)
        t = db.users.find_one({"_id": cid})["trial"]
        assert t["reminder_message_id"] == mid and t["reminded"] is True
        # restore a 14-day trial for the UI checks
        admin.post(f"{BASE_URL}/api/admin/clients/{cid}/trial/ends-at", json={"ends_at": iso(13.99)})
        assert u.get(f"{BASE_URL}/api/portal/trial").json()["days_left"] == 14


# FIX 3: cancelling Stripe tools count toward the discount, comp/trial don't
def test_canceling_counts_toward_discount(v):
    cid = uid(EMAIL_V)
    st = lambda s, src: {"status": s, "source": src}
    db.users.update_one({"_id": cid}, {"$set": {"email_verified": True, "tools": {
        "email-reply-drafter": st("active", "stripe"), "review-replies": st("active", "stripe"),
        "lead-follow-up": st("active", "stripe"), "website-chatbot": st("active", "comp")}}})
    b = v.get(f"{BASE_URL}/api/billing").json()
    assert b["active_count"] == 3 and b["discount_active"] is True, b
    eff = {x["slug"]: x["monthly_effective"] for x in b["tools"]}
    assert eff["email-reply-drafter"] == round(29 * 0.85, 2) and eff["website-chatbot"] == 79
    # scheduled to cancel: no longer counts (discount drops from the next cycle); comped never counts
    db.users.update_one({"_id": cid}, {"$set": {"tools.lead-follow-up": st("canceling", "stripe")}})
    b = v.get(f"{BASE_URL}/api/billing").json()
    assert b["active_count"] == 2 and b["discount_active"] is False
    db.users.update_one({"_id": cid}, {"$set": {"tools.lead-follow-up": st("active", "comp")}})
    b = v.get(f"{BASE_URL}/api/billing").json()
    assert b["active_count"] == 2 and b["discount_active"] is False


# FIX 4: lead follow-up trial cap -> 402, paid limit -> 429
def test_followup_trial_cap_402(u):
    cid = uid(EMAIL_U)
    sid = u.get(f"{BASE_URL}/api/portal/sequences").json()[0]["id"]
    now = datetime.now(timezone.utc).isoformat()
    db.email_log.insert_many([{"client_id": cid, "month": now[:7], "kind": "test", "message_id": "TEST", "to": "x@y.z", "at": now} for _ in range(25)])
    try:
        m = {x["slug"]: x for x in u.get(f"{BASE_URL}/api/portal/trial").json()["meters"]}
        assert m["lead-follow-up"]["used"] == 25
        r = u.post(f"{BASE_URL}/api/portal/sequences/{sid}/test")
        assert r.status_code == 402 and r.json()["detail"] == CAP_FU, r.text
    finally:
        db.email_log.delete_many({"client_id": cid, "message_id": "TEST"})


def test_followup_paid_limit_429():
    doc = db.users.find_one({"email": "maya@northsidedental.co"})
    had, old = "email_limit_override" in doc, doc.get("email_limit_override")
    db.users.update_one({"_id": doc["_id"]}, {"$set": {"email_limit_override": 0}})
    try:
        s = login("maya@northsidedental.co", "Northside-Demo-2026")
        sid = s.get(f"{BASE_URL}/api/portal/sequences").json()[0]["id"]
        r = s.post(f"{BASE_URL}/api/portal/sequences/{sid}/test")
        assert r.status_code == 429, r.text
    finally:
        db.users.update_one({"_id": doc["_id"]}, {"$set": {"email_limit_override": old}} if had else {"$unset": {"email_limit_override": ""}})


# FIX 7: trial notes on billing rows
def test_billing_trial_notes(u):
    b = u.get(f"{BASE_URL}/api/billing").json()
    assert {x["slug"]: x["trial_note"] for x in b["tools"]} == NOTES


# Regression: seeded accounts unchanged
@pytest.mark.parametrize("email,pw,n", [("maya@northsidedental.co", "Northside-Demo-2026", 4), ("sam@brightlinebikes.co", "Brightline-Demo-2026", 1),
                                         ("tom@haldenandsons.co", "Halden-Demo-2026", 0)])
def test_seeded_unchanged(email, pw, n):
    s = login(email, pw)
    t = s.get(f"{BASE_URL}/api/portal/trial").json()
    assert t["status"] is None and t["meters"] == []
    b = s.get(f"{BASE_URL}/api/billing").json()
    assert sum(1 for x in b["tools"] if x["status"] == "active") == n and b["active_count"] == 0
