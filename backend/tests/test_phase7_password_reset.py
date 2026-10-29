# Phase 7: Google removal, forgot/reset password, admin temp password, auth regression
import os
import time
import uuid
import hashlib
import secrets
from datetime import datetime, timezone, timedelta

import pytest
import requests
from pymongo import MongoClient


def _env(path, key):
    for line in open(path):
        if line.startswith(key + "="):
            return line.split("=", 1)[1].strip().strip('"')


BASE_URL = (os.environ.get("REACT_APP_BACKEND_URL") or _env("/app/frontend/.env", "REACT_APP_BACKEND_URL")).rstrip("/")
API = f"{BASE_URL}/api"
db = MongoClient(_env("/app/backend/.env", "MONGO_URL"))[_env("/app/backend/.env", "DB_NAME")]

ADMIN = ("admin@fieldwork.co", "Fieldwork-Admin-2026")
CLIENT = ("tom@haldenandsons.co", "Halden-Demo-2026")
MSG_SENT = "If an account exists for that email, we've sent a reset link. It expires in 1 hour."
MSG_EXPIRED = "This reset link has expired or was already used."


def login(email, pw):
    s = requests.Session()
    r = s.post(f"{API}/auth/login", json={"email": email, "password": pw})
    return s, r


def make_token(uid, expires_in=timedelta(hours=1)):
    tok = secrets.token_urlsafe(32)
    now = datetime.now(timezone.utc)
    db.password_resets.insert_one({"token_hash": hashlib.sha256(tok.encode()).hexdigest(), "user_id": uid,
                                   "created_at": now, "expires_at": now + expires_in, "used_at": None})
    return tok


@pytest.fixture(scope="module")
def test_user():
    email = f"delivered+qa{uuid.uuid4().hex[:6]}@resend.dev"
    r = requests.post(f"{API}/auth/register", json={"name": "TEST QA", "company": "TEST Co", "email": email, "password": "OrigPass-123"})
    assert r.status_code == 201, r.text
    uid = r.json()["user"]["id"]
    yield {"email": email, "id": uid, "token": r.json()["access_token"]}
    db.users.delete_one({"_id": uid})
    db.password_resets.delete_many({"user_id": uid})
    db.reset_requests.delete_many({"email": email})


# Google routes gone
class TestGoogleRemoved:
    @pytest.mark.parametrize("p", ["google/session", "google/start", "google/callback", "google/config"])
    def test_404(self, p):
        assert requests.get(f"{API}/auth/{p}").status_code == 404
        assert requests.post(f"{API}/auth/{p}").status_code == 404

    def test_openapi(self):
        spec = requests.get(f"{API}/openapi.json").json()
        assert not [p for p in spec["paths"] if "google" in p.lower()]


# Auth regression
class TestAuthRegression:
    def test_duplicate_and_short(self, test_user):
        r = requests.post(f"{API}/auth/register", json={"name": "a", "company": "b", "email": test_user["email"], "password": "whatever123"})
        assert r.status_code == 409 and r.json()["detail"] == "An account with this email already exists"
        r = requests.post(f"{API}/auth/register", json={"name": "a", "company": "b", "email": "x" + test_user["email"], "password": "short"})
        assert r.status_code == 422 and r.json()["detail"] == "Use at least 8 characters"

    def test_wrong_password(self):
        _, r = login(CLIENT[0], "definitely-wrong")
        assert r.status_code == 401 and r.json()["detail"] == "Email or password is incorrect"
        db.login_attempts.delete_many({"identifier": {"$regex": "haldenandsons"}})

    def test_roles(self):
        s, r = login(*CLIENT)
        assert r.status_code == 200
        assert s.get(f"{API}/admin/clients").status_code == 403
        a, r = login(*ADMIN)
        assert r.status_code == 200 and a.get(f"{API}/admin/clients").status_code == 200
        s.post(f"{API}/auth/logout")


# Forgot endpoint
class TestForgot:
    def test_generic_message(self, test_user):
        for e in [test_user["email"], f"nobody{uuid.uuid4().hex[:6]}@resend.dev"]:
            r = requests.post(f"{API}/auth/forgot", json={"email": e})
            assert r.status_code == 200 and r.json()["message"] == MSG_SENT
        assert db.password_resets.count_documents({"user_id": test_user["id"]}) >= 1

    def test_invalid_email(self):
        assert requests.post(f"{API}/auth/forgot", json={"email": "nope"}).status_code == 422

    def test_supersede(self, test_user):
        old = make_token(test_user["id"])
        requests.post(f"{API}/auth/forgot", json={"email": test_user["email"]})
        assert requests.get(f"{API}/auth/reset/check", params={"token": old}).json()["valid"] is False


# Reset flow
class TestReset:
    def test_full_flow(self, test_user):
        old_access = test_user["token"]
        assert requests.get(f"{API}/auth/me", headers={"Authorization": f"Bearer {old_access}"}).status_code == 200
        tok = make_token(test_user["id"])
        assert requests.get(f"{API}/auth/reset/check", params={"token": tok}).json()["valid"] is True
        r = requests.post(f"{API}/auth/reset", json={"token": tok, "password": "short"})
        assert r.status_code == 422
        r = requests.post(f"{API}/auth/reset", json={"token": tok, "password": "NewPass-456"})
        assert r.status_code == 200 and r.json()["message"] == "Your password is updated. Sign in with your new password."
        assert requests.get(f"{API}/auth/me", headers={"Authorization": f"Bearer {old_access}"}).status_code == 401
        r = requests.post(f"{API}/auth/reset", json={"token": tok, "password": "Another-789"})
        assert r.status_code == 400 and r.json()["detail"] == MSG_EXPIRED
        assert login(test_user["email"], "OrigPass-123")[1].status_code == 401
        assert login(test_user["email"], "NewPass-456")[1].status_code == 200

    def test_expired(self, test_user):
        tok = make_token(test_user["id"], timedelta(seconds=-5))
        assert requests.get(f"{API}/auth/reset/check", params={"token": tok}).json()["valid"] is False
        assert requests.post(f"{API}/auth/reset", json={"token": tok, "password": "NewPass-999"}).status_code == 400

    def test_reset_clears_lockout_plus_email(self, test_user):
        # lockout for a '+' email should be cleared after reset
        for _ in range(5):
            login(test_user["email"], "wrong-wrong")
        assert login(test_user["email"], "NewPass-456")[1].status_code == 429
        tok = make_token(test_user["id"])
        assert requests.post(f"{API}/auth/reset", json={"token": tok, "password": "Locked-Out-1"}).status_code == 200
        r = login(test_user["email"], "Locked-Out-1")[1]
        db.login_attempts.delete_many({"identifier": {"$regex": "resend"}})
        assert r.status_code == 200, f"lockout not cleared for + email: {r.status_code}"


# Throttle
class TestThrottle:
    def test_cap_5(self, test_user):
        db.reset_requests.delete_many({"email": test_user["email"]})
        db.password_resets.delete_many({"user_id": test_user["id"]})
        msgs = [requests.post(f"{API}/auth/forgot", json={"email": test_user["email"]}) for _ in range(6)]
        assert all(m.status_code == 200 and m.json()["message"] == MSG_SENT for m in msgs)
        n = db.password_resets.count_documents({"user_id": test_user["id"]})
        assert n <= 5, n


# Admin temp password
class TestAdminTempPassword:
    def test_set_typed_and_generated(self, test_user):
        a, _ = login(*ADMIN)
        u, r = login(test_user["email"], "Locked-Out-1")
        tok = r.json().get("access_token")
        r = a.post(f"{API}/admin/clients/{test_user['id']}/password", json={"password": "short"})
        assert r.status_code == 422
        r = a.post(f"{API}/admin/clients/{test_user['id']}/password", json={"password": "Typed-Temp-1"})
        assert r.status_code == 200 and r.json()["password"] == "Typed-Temp-1"
        assert requests.get(f"{API}/auth/me", headers={"Authorization": f"Bearer {tok}"}).status_code == 401
        assert login(test_user["email"], "Typed-Temp-1")[1].status_code == 200
        r = a.post(f"{API}/admin/clients/{test_user['id']}/password", json={"password": ""})
        gen = r.json()["password"]
        assert r.status_code == 200 and len(gen) >= 8
        assert login(test_user["email"], gen)[1].status_code == 200
        assert db.users.find_one({"_id": test_user["id"]})["password_hash"].startswith("$2b$")

    def test_client_cannot_call(self, test_user):
        s, _ = login(*CLIENT)
        assert s.post(f"{API}/admin/clients/{test_user['id']}/password", json={"password": ""}).status_code == 403
