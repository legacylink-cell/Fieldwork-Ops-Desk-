# Phase 16 extra: Leads edge cases (403 on all admin endpoints, validation, demo linking, admin-created, case dedupe, overview count)
import os
import sys
import asyncio
import secrets
import requests
import pytest

API = [l.split("=", 1)[1].strip() for l in open("/app/frontend/.env") if l.startswith("REACT_APP_BACKEND_URL")][0] + "/api"
TAG = f"p16x{secrets.token_hex(3)}"
EMAILS = [f"delivered+{TAG}a@resend.dev", f"delivered+{TAG}b@resend.dev", f"delivered+{TAG}c@resend.dev"]
BIDS = [f"{TAG}bid0001", f"{TAG}bid0002"]


def _db():
    sys.path.insert(0, "/app/backend")
    from dotenv import load_dotenv
    load_dotenv("/app/backend/.env")
    from motor.motor_asyncio import AsyncIOMotorClient
    return AsyncIOMotorClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]


def _clean():
    async def go():
        db = _db()
        users = await db.users.find({"email": {"$in": EMAILS}}, {"_id": 1}).to_list(50)
        for u in users:
            for c in await db.list_collection_names():
                for f in ("user_id", "client_id"):
                    await db[c].delete_many({f: u["_id"]})
        await db.users.delete_many({"email": {"$in": EMAILS}})
        await db.trial_claims.delete_many({"_id": {"$in": EMAILS + ["delivered@resend.dev"]}}) if False else None
        await db.trial_claims.delete_many({"_id": {"$in": EMAILS}})
        await db.touchpoints.delete_many({"$or": [{"email": {"$in": EMAILS}}, {"browser_id": {"$in": BIDS}}, {"url": {"$regex": TAG}}]})
        await db.lead_meta.delete_many({"_id": {"$in": EMAILS}})
        await db.leads.delete_many({"email": {"$in": EMAILS}})
        await db.demo_runs.delete_many({"url": {"$regex": TAG}})
    asyncio.run(go())


@pytest.fixture(scope="module", autouse=True)
def cleanup():
    _clean()
    yield
    _clean()


def _login(email, pw):
    r = requests.post(f"{API}/auth/login", json={"email": email, "password": pw}, timeout=30)
    r.raise_for_status()
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture(scope="module")
def admin():
    return _login("admin@fieldwork.co", "Fieldwork-Admin-2026")


@pytest.fixture(scope="module")
def client():
    return _login("tom@haldenandsons.co", "Halden-Demo-2026")


# JRN-247: every admin leads endpoint is 403 for clients, 401 without auth
@pytest.mark.parametrize("method,path", [("get", ""), ("get", "/anonymous"), ("get", "/export.csv"),
                                         ("get", "/person/tom@haldenandsons.co"), ("put", "/person/tom@haldenandsons.co")])
def test_client_403_and_anon_401(client, method, path):
    kw = {"json": {"status": "Won", "notes": "x"}} if method == "put" else {}
    r = getattr(requests, method)(f"{API}/admin/leads{path}", headers=client, timeout=30, **kw)
    assert r.status_code == 403, (path, r.status_code)
    r = getattr(requests, method)(f"{API}/admin/leads{path}", timeout=30, **kw)
    assert r.status_code in (401, 403), (path, r.status_code)


# JRN-240: legacy account shows Sign-up
def test_mozeid_signup(admin):
    r = requests.get(f"{API}/admin/leads", params={"q": "design@mozeid.com"}, headers=admin, timeout=30)
    assert r.status_code == 200
    rows = [p for p in r.json()["people"] if p["email"] == "design@mozeid.com"]
    assert rows and "signup" in rows[0]["sources"] and "Sign-up" in rows[0]["source_labels"]
    print("mozeid account:", rows[0]["account"])


def test_validation(admin):
    r = requests.put(f"{API}/admin/leads/person/design@mozeid.com", json={"status": "Bogus"}, headers=admin, timeout=30)
    assert r.status_code == 422
    r = requests.put(f"{API}/admin/leads/person/nobody-{TAG}@x.dev", json={"status": "New"}, headers=admin, timeout=30)
    assert r.status_code == 404
    r = requests.get(f"{API}/admin/leads/person/nobody-{TAG}@x.dev", headers=admin, timeout=30)
    assert r.status_code == 404
    r = requests.post(f"{API}/audit/attempt", json={"attempt_id": "short"}, timeout=30)
    assert r.status_code == 422


# JRN-243: anonymous demo then sign-up in same browser links
def test_demo_links_on_signup(admin):
    h = {"X-Fw-Browser": BIDS[0]}
    r = requests.post(f"{API}/demo", json={"url": f"https://example.com/?{TAG}"}, headers=h, timeout=60)
    print("demo status", r.status_code)
    anon = requests.get(f"{API}/admin/leads/anonymous", headers=admin, timeout=30).json()
    mine = [a for a in anon if a.get("url", "").endswith(TAG)]
    assert mine and mine[0]["source"] == "demo" and mine[0]["source_label"] == "Try it demo"
    assert "ip" not in mine[0] and "key" not in mine[0] and "_id" not in mine[0]
    r = requests.post(f"{API}/auth/register", json={"name": "Test P16", "company": f"Co {TAG}", "email": EMAILS[0], "password": "Passw0rd-123!"},
                      headers=h, timeout=30)
    assert r.status_code in (200, 201), r.text
    anon = requests.get(f"{API}/admin/leads/anonymous", headers=admin, timeout=30).json()
    assert not [a for a in anon if a.get("url", "").endswith(TAG)]
    tl = requests.get(f"{API}/admin/leads/person/{EMAILS[0]}", headers=admin, timeout=30).json()
    assert {t["source"] for t in tl} >= {"signup", "demo"}


# Admin-created client is a Sign-up lead; overview count = unique emails
def test_admin_created_and_overview(admin):
    r = requests.post(f"{API}/admin/clients", json={"name": "Admin Made", "company": "AM", "email": EMAILS[1], "password": "Passw0rd-123!"},
                      headers=admin, timeout=30)
    assert r.status_code == 201, r.text
    tl = requests.get(f"{API}/admin/leads/person/{EMAILS[1]}", headers=admin, timeout=30).json()
    assert tl[0]["source"] == "signup" and tl[0]["detail"]["method"] == "Added by admin"
    ov = requests.get(f"{API}/admin/overview", headers=admin, timeout=30).json()
    ppl = requests.get(f"{API}/admin/leads", headers=admin, timeout=30).json()["people"]
    assert ov["leads"] == len(ppl), (ov["leads"], len(ppl))


# Case-insensitive dedupe: contact with uppercased email joins the same row
def test_case_dedupe(admin):
    up = EMAILS[2].upper()
    r = requests.post(f"{API}/contact", json={"name": "Case", "email": up, "company": "C", "phone": "", "message": "hi"}, timeout=30)
    assert r.status_code == 201
    r = requests.post(f"{API}/audit/attempt", json={"attempt_id": f"{TAG}att01", "email": up, "website_url": f"https://{TAG}.dev"}, timeout=30)
    assert r.status_code == 202 and r.json()["saved"] is True
    ppl = requests.get(f"{API}/admin/leads", params={"q": TAG + "c"}, headers=admin, timeout=30).json()["people"]
    rows = [p for p in ppl if p["email"] == EMAILS[2]]
    assert len(rows) == 1 and set(rows[0]["sources"]) == {"contact", "audit_started"}
    # source filter + csv consistency
    ppl_f = requests.get(f"{API}/admin/leads", params={"source": "contact", "q": TAG}, headers=admin, timeout=30).json()["people"]
    csv = requests.get(f"{API}/admin/leads/export.csv", params={"source": "contact", "q": TAG}, headers=admin, timeout=30)
    assert csv.status_code == 200 and "text/csv" in csv.headers["content-type"]
    lines = [l for l in csv.text.strip().splitlines()[1:] if l]
    assert len(lines) == len(ppl_f)


# Invalid browser id header is ignored (no crash)
def test_bad_browser_header():
    r = requests.post(f"{API}/audit/attempt", json={"attempt_id": f"{TAG}att02", "website_url": f"https://{TAG}.bad"},
                      headers={"X-Fw-Browser": "../$bad"}, timeout=30)
    assert r.status_code == 202
