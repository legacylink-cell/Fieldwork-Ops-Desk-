"""Cleanup modes on a scratch copy of the preview data (never the preview DB itself)."""
import os
import uuid

import pytest
from pymongo import MongoClient

import core  # noqa: F401  (loads .env)
import cleanup

OWNER = "hello@fieldworkopsdesk.com"


@pytest.fixture()
def scratch():
    cli = MongoClient(os.environ["MONGO_URL"])
    src, name = cli[os.environ["DB_NAME"]], f"cleanup_scratch_{uuid.uuid4().hex[:8]}"
    dst = cli[name]
    for c in src.list_collection_names():
        docs = list(src[c].find())
        if docs:
            dst[c].insert_many(docs)
    if not dst.users.find_one({"email": OWNER}):
        dst.users.insert_one({"_id": "user_owner_t", "email": OWNER, "role": "admin"})
    dst.users.insert_one({"_id": "user_real_t", "email": "owner.friend@gmail.com", "role": "client"})
    dst.leads.insert_one({"email": "real.lead@gmail.com", "source": "audit"})
    yield dst
    cli.drop_database(name)


def test_default_mode_matches_test_users_keeps_real(scratch):
    r = cleanup.run(scratch, apply=True)
    emails = {u["email"] for u in scratch.users.find()}
    assert OWNER in emails and "owner.friend@gmail.com" in emails
    assert not any(e.endswith(("@resend.dev", "@example.com", "@fieldwork.co")) or "tscheck" in e for e in emails)
    assert scratch.catalog.count_documents({}) == 11 and scratch.reports.count_documents({"sample": True}) >= 1
    assert r["remaining"]["users"] == len(emails) - 1
    assert cleanup.run(scratch)["total"] == 0


def test_full_reset_leaves_only_owner_catalog_sample(scratch):
    live_stripe = {"_id": "webhook:acct_x:live", "endpoint_id": "we_x"}
    scratch.stripe_config.insert_one(live_stripe)
    dry = cleanup.run(scratch, everything=True)
    assert dry["counts"]["users"] == scratch.users.count_documents({"email": {"$ne": OWNER}}) and not dry["applied"]
    r = cleanup.run(scratch, apply=True, everything=True)
    assert [u["email"] for u in scratch.users.find()] == [OWNER]
    assert all(v == 0 for v in r["remaining"].values()), r["remaining"]
    assert scratch.catalog.count_documents({}) == 11 and scratch.reports.count_documents({"sample": True}) >= 1
    assert scratch.reports.count_documents({"sample": {"$ne": True}}) == 0
    assert scratch.stripe_config.find_one({"_id": "webhook:acct_x:live"}) and not scratch.stripe_config.find_one({"_id": {"$regex": ":test$"}})
    assert cleanup.run(scratch, everything=True)["total"] == 0
