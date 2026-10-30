import os
import sys
import uuid
import asyncio
import secrets
import requests
import pytest

API = [l.split("=", 1)[1].strip() for l in open("/app/frontend/.env") if l.startswith("REACT_APP_BACKEND_URL")][0] + "/api"
TAG = f"p16{secrets.token_hex(3)}"


def _login(email, pw):
    r = requests.post(f"{API}/auth/login", json={"email": email, "password": pw}, timeout=30)
    r.raise_for_status()
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _db_clean(emails, bids):
    sys.path.insert(0, "/app/backend")
    from dotenv import load_dotenv
    load_dotenv("/app/backend/.env")
    from motor.motor_asyncio import AsyncIOMotorClient

    async def go():
        db = AsyncIOMotorClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
        users = await db.users.find({"email": {"$in": emails}}, {"_id": 1}).to_list(50)
        for u in users:
            for c in await db.list_collection_names():
                for f in ("user_id", "client_id"):
                    await db[c].delete_many({f: u["_id"]})
        await db.users.delete_many({"email": {"$in": emails}})
        await db.trial_claims.delete_many({"_id": {"$in": emails}})
        await db.touchpoints.delete_many({"$or": [{"email": {"$in": emails}}, {"browser_id": {"$in": bids}}, {"url": {"$regex": TAG}}]})
        await db.lead_meta.delete_many({"_id": {"$in": emails}})
        await db.leads.delete_many({"email": {"$in": emails}})
        await db.demo_runs.delete_many({"url": {"$regex": TAG}})
    asyncio.run(go())


@pytest.fixture(scope="module")
def ctx():
    admin = _login("admin@fieldwork.co", "Fieldwork-Admin-2026")
    emails, bids = [], []
    yield admin, emails, bids
    _db_clean(emails, bids)


def _people(admin, **params):
    return requests.get(f"{API}/admin/leads", params=params, headers=admin, timeout=30).json()["people"]


def test_attempt_then_signup_links_and_contact_dedupes(ctx):
    admin, emails, bids = ctx
    bid = f"bid{uuid.uuid4().hex[:16]}"
    bids.append(bid)
    h = {"X-Fw-Browser": bid}
    att = uuid.uuid4().hex
    r = requests.post(f"{API}/audit/attempt", json={"attempt_id": att, "website_url": f"https://{TAG}.example.org", "step": "business",
                                                    "answers": {"industry": "Bikes"}}, headers=h, timeout=30)
    assert r.status_code == 202
    anon = requests.get(f"{API}/admin/leads/anonymous", headers=admin, timeout=30).json()
    assert any(a["url"] == f"https://{TAG}.example.org" and a["source"] == "audit_started" for a in anon)

    email = f"{TAG}@example.org"
    emails.append(email)
    r = requests.post(f"{API}/auth/register", json={"name": "Pat", "company": "Pat Co", "email": email, "password": "LeadsTest123!"}, headers=h, timeout=30)
    assert r.status_code == 201
    r = requests.post(f"{API}/contact", json={"name": "Pat", "email": email.upper(), "company": "Pat Co", "message": "Hi"}, timeout=30)
    assert r.status_code == 201

    rows = [p for p in _people(admin, q=TAG)]
    assert len(rows) == 1
    p = rows[0]
    assert set(p["sources"]) == {"signup", "audit_started", "contact"}
    assert p["account"] == "Not verified" and p["status"] == "New" and p["website"] == f"https://{TAG}.example.org"
    anon = requests.get(f"{API}/admin/leads/anonymous", headers=admin, timeout=30).json()
    assert not any(a.get("browser_id") == bid for a in anon)
    tl = requests.get(f"{API}/admin/leads/person/{email}", headers=admin, timeout=30).json()
    assert {t["source"] for t in tl} == {"signup", "audit_started", "contact"}


def test_status_notes_filter_and_csv(ctx):
    admin, emails, _ = ctx
    email = emails[0]
    r = requests.put(f"{API}/admin/leads/person/{email}", json={"status": "Contacted", "notes": "Called Tuesday"}, headers=admin, timeout=30)
    assert r.status_code == 200
    p = _people(admin, q=TAG)[0]
    assert p["status"] == "Contacted" and p["notes"] == "Called Tuesday"
    assert requests.put(f"{API}/admin/leads/person/{email}", json={"status": "Maybe"}, headers=admin, timeout=30).status_code == 422
    assert _people(admin, q=TAG, status="Won") == []
    assert len(_people(admin, q=TAG, source="contact")) == 1
    assert _people(admin, q=TAG, source="demo") == []
    csv = requests.get(f"{API}/admin/leads/export.csv", params={"q": TAG}, headers=admin, timeout=30)
    assert csv.status_code == 200 and csv.headers["content-type"].startswith("text/csv")
    lines = csv.text.strip().splitlines()
    assert len(lines) == 2 and email in lines[1] and "Contacted" in lines[1]


def test_calcom_webhook_records_booking(ctx):
    admin, emails, _ = ctx
    email = emails[0]
    body = {"triggerEvent": "BOOKING_CREATED", "payload": {"uid": f"bk{TAG}", "title": "Discovery call", "startTime": "2099-01-01T10:00:00Z",
                                                          "attendees": [{"email": email, "name": "Pat"}]}}
    r = requests.post(f"{API}/leads/calcom", json=body, timeout=30)
    assert r.status_code == 200
    assert requests.post(f"{API}/leads/calcom", json={"triggerEvent": "PING"}, timeout=30).json()["ignored"] == "PING"
    assert "booking" in _people(admin, q=TAG)[0]["sources"]


def test_client_gets_403(ctx):
    _, emails, _ = ctx
    client = _login(emails[0], "LeadsTest123!")
    for path in ("/admin/leads", "/admin/leads/anonymous", "/admin/leads/export.csv", f"/admin/leads/person/{emails[0]}"):
        assert requests.get(f"{API}{path}", headers=client, timeout=30).status_code == 403
    assert requests.get(f"{API}/admin/leads", timeout=30).status_code == 401


def test_backfilled_signups_present(ctx):
    admin, _, _ = ctx
    signups = _people(admin, source="signup")
    assert len(signups) >= 3 and all(p["account"] != "No account" for p in signups)
