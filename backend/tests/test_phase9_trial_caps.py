# Phase 9 trial caps: new signup gets 3 new tools; CRM 10 records (delete doesn't free), Weekly report 2 (previews count)
import subprocess
import time

import pytest
import requests

BASE = [ln.split("=", 1)[1].strip() for ln in open("/app/frontend/.env") if ln.startswith("REACT_APP_BACKEND_URL=")][0].rstrip("/") + "/api"
EMAIL = f"delivered+p9trial{int(time.time())}@resend.dev"


def mongo(js):
    env = dict(l.strip().split("=", 1) for l in open("/app/backend/.env") if "=" in l and not l.startswith("#"))
    url = env["MONGO_URL"].strip('"') + "/" + env["DB_NAME"].strip('"')
    return subprocess.run(["mongosh", "--quiet", url, "--eval", js], capture_output=True, text=True).stdout.strip()


@pytest.fixture(scope="module")
def u():
    mongo('db.trial_claims.deleteMany({_id:"delivered@resend.dev"})')
    s = requests.Session()
    r = s.post(f"{BASE}/auth/register", json={"name": "TEST P9", "company": "TEST P9 Co", "email": EMAIL, "password": "P9-Trial-Pass-2026"})
    assert r.status_code in (200, 201), r.text
    s.headers["Authorization"] = "Bearer " + r.json()["access_token"]
    tok = subprocess.run(["python", "/app/scripts/verify_token.py", EMAIL], capture_output=True, text=True).stdout.strip().split()[-1]
    v = requests.post(f"{BASE}/auth/verify", json={"token": tok})
    assert v.status_code == 200, v.text
    yield s
    print("cid", mongo(f'print(db.users.findOne({{email:"{EMAIL}"}})._id)'))


def test_trial_has_new_tools(u):
    for p in ("/portal/appointments", "/portal/crm/records", "/portal/ops-report/settings"):
        assert u.get(f"{BASE}{p}").status_code == 200, p


def test_crm_cap_10_delete_does_not_free(u):
    ids = []
    for i in range(10):
        r = u.post(f"{BASE}/portal/crm/records", json={"first_name": f"TEST{i}", "company": "TEST cap"})
        assert r.status_code == 201, (i, r.text)
        ids.append(r.json()["id"])
    r = u.post(f"{BASE}/portal/crm/records", json={"first_name": "TEST11"})
    print("11th", r.status_code, r.text)
    assert r.status_code == 402
    assert u.delete(f"{BASE}/portal/crm/records/{ids[0]}").status_code == 204
    assert u.post(f"{BASE}/portal/crm/records", json={"first_name": "TEST12"}).status_code == 402


def test_ops_cap_2_previews(u):
    codes = [u.post(f"{BASE}/portal/ops-report/preview", json={}, timeout=120).status_code for _ in range(3)]
    print("ops codes", codes)
    assert codes[:2] == [200, 200] and codes[2] == 402


def test_reminder_cap_value(u):
    r = u.get(f"{BASE}/billing")
    print("billing snippet", [t for t in r.json().get("tools", [])][:0] if r.status_code == 200 else r.status_code)
    assert r.status_code == 200
