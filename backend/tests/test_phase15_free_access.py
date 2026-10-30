import os
import secrets
import requests
import pytest

API = [l.split("=", 1)[1].strip() for l in open("/app/frontend/.env") if l.startswith("REACT_APP_BACKEND_URL")][0] + "/api"


def _login(email, pw):
    r = requests.post(f"{API}/auth/login", json={"email": email, "password": pw}, timeout=30)
    r.raise_for_status()
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture(scope="module")
def env15():
    admin = _login("admin@fieldwork.co", "Fieldwork-Admin-2026")
    email = f"p15free{secrets.token_hex(3)}@example.org"
    r = requests.post(f"{API}/auth/register", json={"name": "Free", "company": "Free Co", "email": email, "password": "FreeAccess123!"}, timeout=30)
    assert r.status_code == 201
    uid = r.json()["user"]["id"]
    client = {"Authorization": f"Bearer {r.json()['access_token']}"}
    yield admin, client, uid
    import asyncio
    import sys
    sys.path.insert(0, "/app/backend")
    from dotenv import load_dotenv
    load_dotenv("/app/backend/.env")
    from motor.motor_asyncio import AsyncIOMotorClient

    async def clean():
        db = AsyncIOMotorClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
        for c in await db.list_collection_names():
            for f in ("user_id", "client_id"):
                await db[c].delete_many({f: uid})
        await db.users.delete_one({"_id": uid})
    asyncio.run(clean())


def _billing(client, slug):
    return next(t for t in requests.get(f"{API}/billing", headers=client, timeout=30).json()["tools"] if t["slug"] == slug)


def test_free_access_flow(env15):
    admin, client, uid = env15
    assert _billing(client, "quote-generator")["status"] == "inactive"
    r = requests.put(f"{API}/admin/clients/{uid}/free-access/quote-generator", json={"on": True}, headers=admin, timeout=30)
    assert r.status_code == 200
    row = next(t for t in r.json()["tools"] if t["slug"] == "quote-generator")
    assert row["on"] and row["until"] is None and not row["paid"]
    b = _billing(client, "quote-generator")
    assert b["status"] == "included" and b["free_until"] is None and b["trial_note"] is None
    bill = requests.get(f"{API}/billing", headers=client, timeout=30).json()
    assert bill["active_count"] == 0 and not bill["discount_active"]
    me = requests.get(f"{API}/auth/me", headers=client, timeout=30).json()
    assert me["free_access"]["quote-generator"]["until"] is None

    r = requests.put(f"{API}/admin/clients/{uid}/free-access/email-reply-drafter", json={"on": True, "until": "2099-01-31"}, headers=admin, timeout=30)
    assert _billing(client, "email-reply-drafter")["free_until"] == "2099-01-31"
    assert requests.get(f"{API}/portal/tools", headers=client, timeout=30).json()["tools"]["email-reply-drafter"] is True

    r = requests.put(f"{API}/admin/clients/{uid}/free-access/email-reply-drafter", json={"on": True, "until": "2020-01-01"}, headers=admin, timeout=30)
    assert r.status_code == 200  # past dates allowed outside production as a test hook
    assert _billing(client, "email-reply-drafter")["status"] == "inactive"
    assert requests.get(f"{API}/portal/tools", headers=client, timeout=30).json()["tools"]["email-reply-drafter"] is False

    r = requests.put(f"{API}/admin/clients/{uid}/free-access/quote-generator", json={"on": False}, headers=admin, timeout=30)
    assert _billing(client, "quote-generator")["status"] == "inactive"
    log = r.json()["log"]
    assert log[0]["tool"] == "quote-generator" and log[0]["on"] is False and log[0]["admin_email"] == "admin@fieldwork.co"
    assert len(log) == 4


def test_all_tools_and_bad_date(env15):
    admin, client, uid = env15
    r = requests.post(f"{API}/admin/clients/{uid}/free-access/all", json={"on": True}, headers=admin, timeout=30)
    assert all(t["on"] for t in r.json()["tools"]) and len(r.json()["tools"]) == 11
    assert all(t["status"] == "included" for t in requests.get(f"{API}/billing", headers=client, timeout=30).json()["tools"])
    r = requests.post(f"{API}/admin/clients/{uid}/free-access/all", json={"on": False}, headers=admin, timeout=30)
    assert not any(t["on"] for t in r.json()["tools"])
    assert requests.put(f"{API}/admin/clients/{uid}/free-access/quote-generator", json={"on": True, "until": "nope"}, headers=admin, timeout=30).status_code == 422
    assert requests.put(f"{API}/admin/clients/{uid}/free-access/not-a-tool", json={"on": True}, headers=admin, timeout=30).status_code == 404


def test_client_cannot_change_free_access(env15):
    _, client, uid = env15
    assert requests.put(f"{API}/admin/clients/{uid}/free-access/quote-generator", json={"on": True}, headers=client, timeout=30).status_code == 403
    assert requests.post(f"{API}/admin/clients/{uid}/free-access/all", json={"on": True}, headers=client, timeout=30).status_code == 403
    assert requests.get(f"{API}/admin/clients/{uid}/free-access", headers=client, timeout=30).status_code == 403
