"""Cleanup on a throwaway database: only explicitly marked test data goes, real-looking accounts stay, deletes are soft."""
import os
import uuid

import pytest
from pymongo import MongoClient

import core  # noqa: F401  (loads .env)
import cleanup

OWNER = os.environ["OWNER_ADMIN_EMAIL"].lower()


@pytest.fixture()
def scratch():
    cli = MongoClient(os.environ["MONGO_URL"])
    name = f"cleanup_scratch_{uuid.uuid4().hex[:8]}"
    db = cli[name]
    db.users.insert_many([
        {"_id": "u_owner", "email": OWNER, "role": "admin"},
        {"_id": "u_seed", "email": "tom@haldenandsons.co", "role": "client"},
        {"_id": "u_flag", "email": "someone@x.com", "role": "client", "is_test": True},
        {"_id": "u_prev", "email": "tscheck-a@resend.dev", "role": "client", "created_env": "preview"},
        {"_id": "u_real", "email": "design@mozeid.com", "company": "Demo LLC", "name": "Demo Live", "role": "client", "created_env": "production"},
        {"_id": "u_legacy", "email": "pattern@example.com", "role": "client"},
        {"_id": "u_prev_real", "email": "tscheck-b@resend.dev", "role": "client", "created_env": "preview", "trial": {"status": "running"}},
    ])
    db.projects.insert_many([{"_id": "p_seed", "client_id": "u_seed"}, {"_id": "p_real", "client_id": "u_real"}])
    db.connect_settings.insert_one({"_id": "cs_real", "client_id": "u_real", "tag": "demollc-7a92a1"})
    db.leads.insert_many([{"email": "lead@example.com", "source": "audit"}, {"email": "x@y.co", "attempt_id": "seed-demo"}])
    db.demo_runs.insert_one({"ip": "1.2.3.4"})
    yield db
    cli.drop_database(name)


def test_default_removes_only_marked_test_data(scratch):
    dry = cleanup.run(scratch)
    assert {r["email"] for r in dry["remove_accounts"]} == {"tom@haldenandsons.co", "someone@x.com", "tscheck-a@resend.dev"}
    assert [r["email"] for r in dry["kept_real"]] == ["tscheck-b@resend.dev"] and dry["kept_real"][0]["kept_because"] == ["trial"]
    r = cleanup.run(scratch, apply=True, by="admin@test")
    emails = {u["email"] for u in scratch.users.find()}
    assert {OWNER, "design@mozeid.com", "pattern@example.com", "tscheck-b@resend.dev"} == emails
    assert scratch.projects.find_one({"_id": "p_real"}) and not scratch.projects.find_one({"_id": "p_seed"})
    assert scratch.connect_settings.find_one({"_id": "cs_real"})
    assert scratch.leads.find_one({"email": "lead@example.com"}) and not scratch.leads.find_one({"attempt_id": "seed-demo"})
    assert scratch.demo_runs.count_documents({}) == 1
    assert scratch.trash.count_documents({}) == r["total"] and scratch.trash.find_one({"doc._id": "u_seed", "by": "admin@test"})
    log = scratch.safety_log.find_one({"event": "cleanup"})
    assert log["mode"] == "default" and log["by"] == "admin@test"
    assert cleanup.run(scratch)["total"] == 0


def test_real_signals_always_kept(scratch):
    scratch.users.update_one({"_id": "u_flag"}, {"$set": {"last_login_at": "2026-10-30T00:00:00Z"}})
    scratch.touchpoints.insert_one({"email": "tom@haldenandsons.co"})
    dry = cleanup.run(scratch)
    kept = {r["email"]: r["kept_because"] for r in dry["kept_real"]}
    assert kept["someone@x.com"] == ["has signed in"] and kept["tom@haldenandsons.co"] == ["lead touchpoint"]


def test_full_reset_blocked_in_production(scratch, monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    with pytest.raises(PermissionError):
        cleanup.run(scratch, apply=True, everything=True)
    monkeypatch.setenv("APP_ENV", "preview")
    r = cleanup.run(scratch, apply=True, everything=True)
    assert [u["email"] for u in scratch.users.find()] == [OWNER] and scratch.trash.count_documents({"mode": "full"}) == r["total"]
