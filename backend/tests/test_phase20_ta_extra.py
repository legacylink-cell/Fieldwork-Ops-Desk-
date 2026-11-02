"""Phase 20 extra checks by testing agent: restore conflicts, purge, validation edge cases."""
import os
import secrets
import uuid

import pytest
import requests
from pymongo import MongoClient

import core  # noqa: F401
from auth import hash_password

API = open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].split()[0].strip('"') + "/api"
PW = "Tscheck-Ta20x-" + secrets.token_hex(3)


@pytest.fixture(scope="module")
def db():
    return MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]


@pytest.fixture(scope="module")
def adm():
    s = requests.Session()
    assert s.post(f"{API}/auth/login", json={"email": "admin@fieldwork.co", "password": "Fieldwork-Admin-2026"}, timeout=20).ok
    return s


@pytest.fixture(scope="module", autouse=True)
def cleanup(db):
    yield
    rx = {"$regex": "ta20x"}
    db.trash.delete_many({"$or": [{"doc.email": rx}, {"doc._id": rx}, {"doc.client_id": rx}, {"label": rx}]})
    db.users.delete_many({"$or": [{"_id": rx}, {"email": rx}]})
    db.messages.delete_many({"client_id": rx})
    db.touchpoints.delete_many({"email": rx})
    db.user_sessions.delete_many({"user_id": rx})


def make(db, key):
    uid = f"user_ta20x{key}{secrets.token_hex(2)}"
    em = f"tscheck-ta20x-{key}-{secrets.token_hex(2)}@example.com"
    db.users.insert_one({"_id": uid, "email": em, "name": "X", "company": "TA20X", "role": "client", "providers": ["password"], "email_verified": True,
                         "password_hash": hash_password(PW), "tools": {}, "created_at": "2026-01-01T00:00:00+00:00",
                         "trial": {"status": "running", "started_at": "2026-01-01T00:00:00+00:00", "ends_at": "2099-01-01T00:00:00+00:00"}})
    db.messages.insert_one({"client_id": uid, "sender": "client", "body": "x", "read_by_admin": True, "read_by_client": True, "created_at": "2026-01-01T00:00:00+00:00"})
    return uid, em


# Restore after the same email re-registered: the trashed account must not be silently lost
def test_restore_conflict_does_not_lose_data(db, adm):
    uid, em = make(db, "conf")
    batch = adm.post(f"{API}/admin/clients/{uid}/delete", json={"confirm": em}, timeout=30).json()["batch"]
    r = requests.post(f"{API}/auth/register", json={"name": "New", "company": "New Co", "email": em, "password": PW + "Z"}, timeout=20)
    print("register status", r.status_code)
    rr = adm.post(f"{API}/admin/trash/{batch}/restore", timeout=30)
    print("restore", rr.status_code, rr.text[:200])
    orig_back = db.users.find_one({"_id": uid})
    still_in_trash = db.trash.find_one({"batch": batch, "doc._id": uid})
    assert orig_back or still_in_trash, "Original account was dropped from trash without being restored (data loss)"


def test_purge_unknown_batch_404(adm):
    assert adm.post(f"{API}/admin/trash/nope{uuid.uuid4().hex}/purge", json={"confirm": "PERMANENTLY DELETE"}, timeout=20).status_code == 404


def test_restore_unknown_batch_404(adm):
    assert adm.post(f"{API}/admin/trash/nope{uuid.uuid4().hex}/restore", timeout=20).status_code == 404


def test_delete_unknown_client_404(adm):
    assert adm.get(f"{API}/admin/clients/nope_x/delete-preview", timeout=20).status_code == 404


def test_empty_messages_delete_422(adm):
    assert adm.post(f"{API}/admin/messages/delete", json={}, timeout=20).status_code == 422


def test_lowercase_delete_rejected_by_backend(adm):
    r = adm.post(f"{API}/admin/leads/delete", json={"emails": ["a-ta20x@example.com", "b-ta20x@example.com"], "confirm": "delete"}, timeout=20)
    assert r.status_code == 422


def test_missing_touchpoint_404(adm):
    assert adm.post(f"{API}/admin/leads/touchpoints/nope{uuid.uuid4().hex}/delete", timeout=20).status_code == 404
