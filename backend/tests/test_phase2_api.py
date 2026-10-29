# Fieldwork Phase 2 API tests: auth (JWT + Google session), portal, admin CRUD, requests, catalog, messages, RBAC/IDOR
import os
import time
import uuid
import subprocess
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
API = f"{BASE_URL}/api"
ADMIN = {"email": "admin@fieldwork.co", "password": "Fieldwork-Admin-2026"}
DEMO = {"email": "tom@haldenandsons.co", "password": "Halden-Demo-2026"}


def mongo(js):
    return subprocess.run(["mongosh", "--quiet", "--eval", f"use('test_database'); {js}"], capture_output=True, text=True).stdout.strip()


def login(creds):
    r = requests.post(f"{API}/auth/login", json=creds)
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def uniq():
    return uuid.uuid4().hex[:8]


@pytest.fixture(scope="session", autouse=True)
def clear_lock():
    mongo("db.login_attempts.deleteMany({})")
    yield
    mongo("db.login_attempts.deleteMany({}); db.users.deleteMany({email: /^test_p2_/}); db.user_sessions.deleteMany({session_token: /test_session/});")


@pytest.fixture(scope="session")
def admin():
    return login(ADMIN)


@pytest.fixture(scope="session")
def demo():
    return login(DEMO)


@pytest.fixture(scope="session")
def demo_id(demo):
    return requests.get(f"{API}/auth/me", headers=demo).json()["id"]


def register(company="TEST Co"):
    email = f"test_p2_{uniq()}@example.com"
    r = requests.post(f"{API}/auth/register", json={"name": "TEST P2", "company": company, "email": email, "password": "Passw0rd!x"})
    assert r.status_code == 201, r.text
    return email, {"Authorization": f"Bearer {r.json()['access_token']}"}, r


# ---------- auth ----------
class TestAuth:
    def test_register_sets_cookies_and_me(self):
        email, h, r = register("TEST Plumbing")
        sc = r.headers.get("set-cookie", "")
        assert "access_token=" in sc and "refresh_token=" in sc and "HttpOnly" in sc and "Secure" in sc
        me = requests.get(f"{API}/auth/me", headers=h).json()
        assert me["email"] == email and me["company"] == "TEST Plumbing" and me["role"] == "client"
        assert "password_hash" not in me
        h2 = mongo(f"print(db.users.findOne({{email:'{email}'}}).password_hash.slice(0,4))")
        assert h2 == "$2b$"

    def test_duplicate_email(self):
        r = requests.post(f"{API}/auth/register", json={"name": "x", "company": "y", "email": DEMO["email"].upper(), "password": "Passw0rd!x"})
        assert r.status_code == 409 and r.json()["detail"] == "An account with this email already exists"

    def test_short_password_no_account(self):
        email = f"test_p2_{uniq()}@example.com"
        r = requests.post(f"{API}/auth/register", json={"name": "x", "company": "y", "email": email, "password": "12345"})
        assert r.status_code == 422 and r.json()["detail"] == "Use at least 8 characters"
        assert mongo(f"print(db.users.countDocuments({{email:'{email}'}}))") == "0"

    def test_wrong_password(self):
        r = requests.post(f"{API}/auth/login", json={"email": DEMO["email"], "password": "wrongpass1"})
        assert r.status_code == 401 and r.json()["detail"] == "Email or password is incorrect"
        mongo("db.login_attempts.deleteMany({})")

    def test_bruteforce_lockout(self):
        email = f"test_p2_lock_{uniq()}@example.com"
        codes = [requests.post(f"{API}/auth/login", json={"email": email, "password": "nopenope"}).status_code for _ in range(6)]
        assert codes[:5] == [401] * 5 and codes[5] == 429, codes
        mongo("db.login_attempts.deleteMany({})")

    def test_cookie_session_and_logout(self):
        s = requests.Session()
        r = s.post(f"{API}/auth/login", json=DEMO)
        assert r.status_code == 200
        assert s.get(f"{API}/auth/me").status_code == 200
        assert s.post(f"{API}/auth/refresh").status_code == 200
        s.post(f"{API}/auth/logout")
        assert s.get(f"{API}/auth/me").status_code == 401

    def test_google_session_token(self):
        out = mongo("""var uid='user_test'+Date.now(); var tok='test_session_'+Date.now();
db.users.insertOne({_id: uid, email: 'test_p2_google_'+Date.now()+'@example.com', name:'G User', company:'', role:'client', providers:['google'], created_at: new Date().toISOString()});
db.user_sessions.insertOne({user_id: uid, session_token: tok, expires_at: new Date(Date.now()+7*24*3600*1000), created_at: new Date()}); print(tok);""")
        tok = out.splitlines()[-1]
        r = requests.get(f"{API}/auth/me", headers={"Authorization": f"Bearer {tok}"})
        assert r.status_code == 200 and r.json()["providers"] == ["google"]
        r2 = requests.get(f"{API}/portal/summary", cookies={"session_token": tok})
        assert r2.status_code == 200

    def test_google_bad_session(self):
        r = requests.post(f"{API}/auth/google/session", json={"session_id": "bogus"})
        assert r.status_code == 401


# ---------- portal ----------
class TestPortal:
    def test_demo_summary(self, demo):
        d = requests.get(f"{API}/portal/summary", headers=demo).json()
        assert len(d["projects"]) == 2 and len(d["automations"]) == 3 and len(d["invoices"]) == 3
        assert all(a.get("hours_per_week") is not None for a in d["automations"])
        sav = requests.get(f"{API}/portal/savings", headers=demo).json()
        assert abs(d["totals"]["hours"] - sum(s["hours"] for s in sav)) < 1e-6
        assert abs(d["totals"]["dollars"] - sum(s["dollars"] for s in sav)) < 1e-6
        assert {i["status"] for i in d["invoices"]} <= {"Paid", "Due"}
        assert len(d["monthly"]) >= 1
        assert len(d["audits"]) >= 1

    def test_empty_new_client(self):
        _, h, _ = register()
        d = requests.get(f"{API}/portal/summary", headers=h).json()
        assert d["projects"] == [] and d["totals"]["hours"] == 0 and d["audits"] == []

    def test_audit_matched_by_email(self, admin):
        email = f"test_p2_{uniq()}@example.com"
        rid = requests.get(f"{API}/reports/sample").json()["report_id"]
        mongo(f"db.leads.insertOne({{email:'{email}', name:'TEST', source:'audit', report_id:'{rid}', created_at:new Date().toISOString()}})")
        r = requests.post(f"{API}/auth/register", json={"name": "a", "company": "b", "email": email, "password": "Passw0rd!x"})
        h = {"Authorization": f"Bearer {r.json()['access_token']}"}
        audits = requests.get(f"{API}/portal/audits", headers=h).json()
        assert any(a["id"] == rid for a in audits)
        mongo(f"db.leads.deleteMany({{email:'{email}'}})")

    def test_admin_cannot_use_portal(self, admin):
        assert requests.get(f"{API}/portal/summary", headers=admin).status_code == 403


# ---------- requests + catalog ----------
class TestRequestsCatalog:
    def test_request_flow_and_status(self, admin):
        _, h, _ = register()
        cat = requests.get(f"{API}/catalog").json()
        ic = next(c for c in cat if c["slug"] == "invoice-chaser")
        assert requests.get(f"{API}/catalog/invoice-chaser").status_code == 200
        r = requests.post(f"{API}/portal/requests", headers=h, json={"catalog_id": ic["id"], "note": "TEST note"})
        assert r.status_code == 201 and r.json()["status"] == "Requested"
        rid = r.json()["id"]
        assert any(x["id"] == rid for x in requests.get(f"{API}/admin/requests", headers=admin).json())
        assert requests.patch(f"{API}/admin/requests/{rid}", headers=admin, json={"status": "Quoted"}).json()["status"] == "Quoted"
        assert requests.get(f"{API}/portal/requests/{rid}", headers=h).json()["status"] == "Quoted"
        assert requests.patch(f"{API}/admin/requests/{rid}", headers=admin, json={"status": "Bogus"}).status_code == 422

    def test_catalog_crud_hide_delete(self, admin):
        name = f"TEST Item {uniq()}"
        r = requests.post(f"{API}/admin/catalog", headers=admin, json={"name": name, "setup_price": 100, "monthly_price": 10, "hours_per_week": 2})
        assert r.status_code == 201, r.text
        it = r.json()
        r = requests.patch(f"{API}/admin/catalog/{it['id']}", headers=admin, json={"monthly_price": 25})
        assert r.json()["monthly_price"] == 25 and r.json()["name"] == name
        assert any(c["id"] == it["id"] for c in requests.get(f"{API}/catalog").json())
        requests.patch(f"{API}/admin/catalog/{it['id']}", headers=admin, json={"hidden": True})
        assert not any(c["id"] == it["id"] for c in requests.get(f"{API}/catalog").json())
        assert requests.get(f"{API}/catalog/{it['slug']}").status_code == 404
        _, h, _ = register()
        assert requests.post(f"{API}/portal/requests", headers=h, json={"catalog_id": it["id"]}).status_code == 404
        assert requests.delete(f"{API}/admin/catalog/{it['id']}", headers=admin).status_code == 200
        assert not any(c["id"] == it["id"] for c in requests.get(f"{API}/admin/catalog", headers=admin).json())
        assert requests.delete(f"{API}/admin/catalog/{it['id']}", headers=admin).status_code == 404

    def test_catalog_duplicate_slug(self, admin):
        r = requests.post(f"{API}/admin/catalog", headers=admin, json={"name": "Invoice Chaser", "setup_price": 1, "monthly_price": 1, "hours_per_week": 1})
        assert r.status_code == 409


# ---------- admin client CRUD ----------
class TestAdminClientCrud:
    def test_savings_increase_totals(self, admin, demo, demo_id):
        before = requests.get(f"{API}/portal/summary", headers=demo).json()["totals"]
        r = requests.post(f"{API}/admin/clients/{demo_id}/savings", headers=admin, json={"month": "2025-12", "hours": 10, "dollars": 300, "note": "TEST"})
        assert r.status_code == 201, r.text
        sid = r.json()["id"]
        after = requests.get(f"{API}/portal/summary", headers=demo).json()["totals"]
        assert round(after["hours"] - before["hours"], 6) == 10 and round(after["dollars"] - before["dollars"], 6) == 300
        assert requests.delete(f"{API}/admin/clients/{demo_id}/savings/{sid}", headers=admin).status_code == 200
        assert requests.get(f"{API}/portal/summary", headers=demo).json()["totals"] == before

    def test_savings_bad_month(self, admin, demo_id):
        r = requests.post(f"{API}/admin/clients/{demo_id}/savings", headers=admin, json={"month": "Dec 2025", "hours": 1, "dollars": 1})
        assert r.status_code == 422

    @pytest.mark.parametrize("path,body,portal", [
        ("projects", {"name": "TEST Project", "status": "Building"}, "projects"),
        ("automations", {"name": "TEST Auto", "status": "Live", "hours_per_week": 3}, "automations"),
        ("invoices", {"number": "TEST-001", "amount": 500, "date": "2025-12-01", "status": "Due"}, "invoices"),
    ])
    def test_crud_appears_in_portal(self, admin, demo, demo_id, path, body, portal):
        r = requests.post(f"{API}/admin/clients/{demo_id}/{path}", headers=admin, json=body)
        assert r.status_code == 201, r.text
        iid = r.json()["id"]
        assert requests.get(f"{API}/portal/{portal}/{iid}", headers=demo).status_code == 200
        r = requests.patch(f"{API}/admin/clients/{demo_id}/{path}/{iid}", headers=admin, json={"status": "Paused" if path != "invoices" else "Paid"})
        assert r.status_code == 200, r.text
        assert requests.delete(f"{API}/admin/clients/{demo_id}/{path}/{iid}", headers=admin).status_code == 200
        assert requests.get(f"{API}/portal/{portal}/{iid}", headers=demo).status_code == 404

    def test_clients_list_and_leads(self, admin, demo_id):
        rows = requests.get(f"{API}/admin/clients", headers=admin).json()
        assert any(r["user"]["id"] == demo_id for r in rows)
        d = requests.get(f"{API}/admin/clients/{demo_id}", headers=admin).json()
        assert len(d["project_list"]) >= 2
        leads = requests.get(f"{API}/admin/leads", headers=admin).json()
        assert {"audit", "contact"} <= {l["source"] for l in leads}
        assert requests.get(f"{API}/admin/clients/nope", headers=admin).status_code == 404
        ov = requests.get(f"{API}/admin/overview", headers=admin).json()
        assert ov["clients"] >= 1


# ---------- messages ----------
class TestMessages:
    def test_thread_round_trip(self, admin):
        _, h, _ = register()
        cid = requests.get(f"{API}/auth/me", headers=h).json()["id"]
        r = requests.post(f"{API}/portal/messages", headers=h, json={"body": "Can we add SMS reminders?"})
        assert r.status_code == 201
        inbox = requests.get(f"{API}/admin/messages", headers=admin).json()
        t = next(x for x in inbox if x["client_id"] == cid)
        assert t["last_body"] == "Can we add SMS reminders?" and t["unread"] == 1
        assert requests.post(f"{API}/admin/clients/{cid}/messages", headers=admin, json={"body": "Yes — scoping this week"}).status_code == 201
        msgs = requests.get(f"{API}/portal/messages", headers=h).json()
        assert [m["body"] for m in msgs] == ["Can we add SMS reminders?", "Yes — scoping this week"]
        assert requests.post(f"{API}/portal/messages", headers=h, json={"body": "   "}).status_code == 422


# ---------- RBAC / IDOR ----------
ADMIN_ROUTES = [("GET", "/leads"), ("GET", "/admin/overview"), ("GET", "/admin/leads"), ("GET", "/admin/clients"),
                ("POST", "/admin/clients"), ("GET", "/admin/clients/x"), ("PATCH", "/admin/clients/x"),
                ("POST", "/admin/clients/x/projects"), ("PATCH", "/admin/clients/x/savings/y"), ("DELETE", "/admin/clients/x/invoices/y"),
                ("GET", "/admin/requests"), ("PATCH", "/admin/requests/x"), ("GET", "/admin/catalog"), ("POST", "/admin/catalog"),
                ("PATCH", "/admin/catalog/x"), ("DELETE", "/admin/catalog/x"), ("GET", "/admin/messages"),
                ("GET", "/admin/clients/x/messages"), ("POST", "/admin/clients/x/messages")]


class TestSecurity:
    def test_admin_routes_anon_401_client_403(self, demo):
        bad = []
        for m, p in ADMIN_ROUTES:
            a = requests.request(m, f"{API}{p}", json={}).status_code
            c = requests.request(m, f"{API}{p}", json={}, headers=demo).status_code
            if a != 401 or c != 403:
                bad.append((m, p, a, c))
        assert not bad, bad

    def test_all_admin_routes_covered_by_openapi(self, demo):
        spec = requests.get(f"{API}/openapi.json").json()
        paths = [p for p in spec["paths"] if p.startswith("/api/admin") or p == "/api/leads"]
        for p in paths:
            for m in spec["paths"][p]:
                url = API + p[4:].replace("{cid}", "x").replace("{item_id}", "y").replace("{rid}", "x")
                assert requests.request(m.upper(), url, json={}).status_code == 401, (m, p)

    def test_idor_404(self, admin, demo, demo_id):
        _, hb, _ = register()
        s = requests.get(f"{API}/portal/summary", headers=demo).json()
        msgs = requests.get(f"{API}/portal/messages", headers=demo).json()
        ids = {"projects": s["projects"][0]["id"], "invoices": s["invoices"][0]["id"], "automations": s["automations"][0]["id"],
               "messages": msgs[0]["id"]}
        if s["requests"]:
            ids["requests"] = s["requests"][0]["id"]
        for k, v in ids.items():
            assert requests.get(f"{API}/portal/{k}/{v}", headers=demo).status_code == 200, k
            assert requests.get(f"{API}/portal/{k}/{v}", headers=hb).status_code == 404, k
        assert requests.get(f"{API}/portal/projects/not-an-oid", headers=hb).status_code == 404

    def test_q10_login_to_summary_fast(self):
        t0 = time.time()
        h = login(DEMO)
        assert requests.get(f"{API}/portal/summary", headers=h).status_code == 200
        assert time.time() - t0 < 3
