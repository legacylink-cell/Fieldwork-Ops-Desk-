# Phase 15 deep regression: admin free access (REQ-500..511, JRN-230..235)
import os
import asyncio
import secrets
import sys
import requests
import pytest

sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv  # noqa: E402
load_dotenv("/app/backend/.env")
from motor.motor_asyncio import AsyncIOMotorClient  # noqa: E402

API = os.environ.get("REACT_APP_BACKEND_URL") or [l.split("=", 1)[1].strip() for l in open("/app/frontend/.env") if l.startswith("REACT_APP_BACKEND_URL")][0]
API = API.rstrip("/") + "/api"


def _db_run(fn):
    async def go():
        db = AsyncIOMotorClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
        return await fn(db)
    return asyncio.run(go())


def _login(email, pw):
    r = requests.post(f"{API}/auth/login", json={"email": email, "password": pw}, timeout=30)
    r.raise_for_status()
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture(scope="module")
def ctx():
    admin = _login("admin@fieldwork.co", "Fieldwork-Admin-2026")
    email = f"test_p15deep{secrets.token_hex(3)}@example.org"
    r = requests.post(f"{API}/auth/register", json={"name": "TEST Deep", "company": "TEST Deep Co", "email": email, "password": "FreeAccess123!"}, timeout=30)
    assert r.status_code == 201, r.text
    uid = r.json()["user"]["id"]
    client = {"Authorization": f"Bearer {r.json()['access_token']}"}
    yield admin, client, uid

    async def clean(db):
        for c in await db.list_collection_names():
            for f in ("user_id", "client_id", "owner_id"):
                await db[c].delete_many({f: uid})
        await db.users.delete_one({"_id": uid})
    _db_run(clean)


def _bill(client):
    return requests.get(f"{API}/billing", headers=client, timeout=30).json()


def _row(client, slug):
    return next(t for t in _bill(client)["tools"] if t["slug"] == slug)


def _fa(admin, uid):
    return requests.get(f"{API}/admin/clients/{uid}/free-access", headers=admin, timeout=30)


# REQ-500: 11 tools listed
def test_view_lists_all_tools(ctx):
    admin, _, uid = ctx
    r = _fa(admin, uid)
    assert r.status_code == 200
    d = r.json()
    assert len(d["tools"]) == 11
    assert all(not t["on"] and not t["paid"] for t in d["tools"])
    assert "_id" not in str(d)


# JRN-230 + REQ-507: on -> included, no sales/MRR change, no discount, checkout refused
def test_on_included_no_sales(ctx):
    admin, client, uid = ctx
    before = requests.get(f"{API}/admin/sales-summary", headers=admin, timeout=30).json()
    r = requests.put(f"{API}/admin/clients/{uid}/free-access/quote-generator", json={"on": True}, headers=admin, timeout=30)
    assert r.status_code == 200
    row = _row(client, "quote-generator")
    assert row["status"] == "included" and row["free_until"] is None and row["trial_note"] is None
    after = requests.get(f"{API}/admin/sales-summary", headers=admin, timeout=30).json()
    assert before["mrr_cents"] == after["mrr_cents"] and before["total_sales"] == after["total_sales"]
    co = requests.post(f"{API}/billing/checkout", json={"tool": "quote-generator"}, headers=client, timeout=60)
    assert co.status_code == 409, co.text
    doc = _db_run(lambda db: db.users.find_one({"_id": uid}))
    assert not doc.get("stripe_customer_id")


# JRN-230: client can use quote generator
def test_client_can_use_tool(ctx):
    _, client, _ = ctx
    r = requests.post(f"{API}/portal/quotes/rates", json={"name": "TEST rate", "unit": "hour", "unit_price": 50}, headers=client, timeout=30)
    assert r.status_code == 201, r.text
    assert any(x["name"] == "TEST rate" for x in requests.get(f"{API}/portal/quotes/rates", headers=client, timeout=30).json())


# JRN-232: off -> locked, data kept, log entries
def test_off_locks_keeps_data(ctx):
    admin, client, uid = ctx
    r = requests.put(f"{API}/admin/clients/{uid}/free-access/quote-generator", json={"on": False}, headers=admin, timeout=30)
    assert r.status_code == 200
    assert _row(client, "quote-generator")["status"] == "inactive"
    locked = requests.get(f"{API}/portal/quotes/rates", headers=client, timeout=30)
    assert locked.status_code in (402, 423)
    requests.put(f"{API}/admin/clients/{uid}/free-access/quote-generator", json={"on": True}, headers=admin, timeout=30)
    rates = requests.get(f"{API}/portal/quotes/rates", headers=client, timeout=30).json()
    assert any(x["name"] == "TEST rate" for x in rates)
    log = _fa(admin, uid).json()["log"]
    assert log[0]["tool"] == "quote-generator" and log[0]["on"] is True and log[0]["admin_email"] == "admin@fieldwork.co"
    assert log[1]["on"] is False and log[0]["at"]


# REQ-502/503: future date then past date via hook
def test_end_dates(ctx):
    admin, client, uid = ctx
    r = requests.put(f"{API}/admin/clients/{uid}/free-access/invoice-chaser", json={"on": True, "until": "2099-03-15"}, headers=admin, timeout=30)
    assert r.status_code == 200
    assert _row(client, "invoice-chaser")["free_until"] == "2099-03-15"
    r = requests.put(f"{API}/admin/clients/{uid}/free-access/invoice-chaser", json={"on": True, "until": "2020-01-01"}, headers=admin, timeout=30)
    assert r.status_code == 200, r.text
    row = next(t for t in r.json()["tools"] if t["slug"] == "invoice-chaser")
    assert row["on"] is False and row["ended"] == "2020-01-01"
    assert _row(client, "invoice-chaser")["status"] == "inactive"


# Validation
def test_validation(ctx):
    admin, _, uid = ctx
    assert requests.put(f"{API}/admin/clients/{uid}/free-access/invoice-chaser", json={"on": True, "until": "2099-13-45"}, headers=admin, timeout=30).status_code == 422
    assert requests.put(f"{API}/admin/clients/{uid}/free-access/nope-tool", json={"on": True}, headers=admin, timeout=30).status_code == 404
    assert requests.get(f"{API}/admin/clients/doesnotexist123/free-access", headers=admin, timeout=30).status_code == 404


# JRN-235: client 403, anon 401
def test_client_forbidden(ctx):
    _, client, uid = ctx
    assert requests.get(f"{API}/admin/clients/{uid}/free-access", headers=client, timeout=30).status_code == 403
    assert requests.put(f"{API}/admin/clients/{uid}/free-access/quote-generator", json={"on": True}, headers=client, timeout=30).status_code == 403
    assert requests.post(f"{API}/admin/clients/{uid}/free-access/all", json={"on": True}, headers=client, timeout=30).status_code == 403
    assert requests.get(f"{API}/admin/clients/{uid}/free-access", timeout=30).status_code == 401


# JRN-233: paid by client
def test_paid_by_client(ctx):
    admin, client, uid = ctx
    _db_run(lambda db: db.users.update_one({"_id": uid}, {"$set": {"tools.review-replies": {"status": "active", "source": "stripe"}}}))
    d = _fa(admin, uid).json()
    row = next(t for t in d["tools"] if t["slug"] == "review-replies")
    assert row["paid"] is True and row["on"] is False
    _db_run(lambda db: db.users.update_one({"_id": uid}, {"$unset": {"tools.review-replies": ""}}))


# JRN-234: all on / all off
def test_all_on_off(ctx):
    admin, client, uid = ctx
    r = requests.post(f"{API}/admin/clients/{uid}/free-access/all", json={"on": True}, headers=admin, timeout=30)
    assert r.status_code == 200 and all(t["on"] for t in r.json()["tools"])
    b = _bill(client)
    assert all(t["status"] == "included" for t in b["tools"]) and b["active_count"] == 0 and not b["discount_active"]
    tools = requests.get(f"{API}/portal/tools", headers=client, timeout=30).json()["tools"]
    assert all(tools.values()), tools
    r = requests.post(f"{API}/admin/clients/{uid}/free-access/all", json={"on": False}, headers=admin, timeout=30)
    assert r.status_code == 200 and not any(t["on"] for t in r.json()["tools"])
    assert all(t["status"] == "inactive" for t in _bill(client)["tools"])
    assert r.json()["log"][0]["all"] is True


# Legacy comp endpoint maps to free access
def test_legacy_comp(ctx):
    admin, client, uid = ctx
    r = requests.post(f"{API}/admin/clients/{uid}/tools/support-triage/comp", json={"on": True}, headers=admin, timeout=30)
    assert r.status_code == 200
    assert _row(client, "support-triage")["status"] == "included"
    r = requests.post(f"{API}/admin/clients/{uid}/tools/support-triage/comp", json={"on": False}, headers=admin, timeout=30)
    assert r.status_code == 200 and _row(client, "support-triage")["status"] == "inactive"
