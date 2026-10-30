# Phase 10 trial: ops-report failed preview doesn't use allowance (Phase 9 fix); support-triage trial cap 20 -> 21st 'Over limit', reply blocked
import subprocess
import time
import uuid

import pytest
import requests

BASE = [ln.split("=", 1)[1].strip() for ln in open("/app/frontend/.env") if ln.startswith("REACT_APP_BACKEND_URL=")][0].rstrip("/") + "/api"
EMAIL = f"delivered+p10trial{int(time.time())}@resend.dev"
PW = "P10-Trial-Pass-2026"


def mongo(js):
    env = dict(l.strip().split("=", 1) for l in open("/app/backend/.env") if "=" in l and not l.startswith("#"))
    url = env["MONGO_URL"].strip('"') + "/" + env["DB_NAME"].strip('"')
    return subprocess.run(["mongosh", "--quiet", url, "--eval", js], capture_output=True, text=True).stdout.strip()


@pytest.fixture(scope="module")
def u():
    mongo('db.trial_claims.deleteMany({_id:"delivered@resend.dev"})')
    s = requests.Session()
    r = s.post(f"{BASE}/auth/register", json={"name": "TEST P10", "company": "TEST P10 Co", "email": EMAIL, "password": PW})
    assert r.status_code in (200, 201), r.text
    s.headers["Authorization"] = "Bearer " + r.json()["access_token"]
    tok = subprocess.run(["python", "/app/scripts/verify_token.py", EMAIL], capture_output=True, text=True).stdout.strip().split()[-1]
    assert requests.post(f"{BASE}/auth/verify", json={"token": tok}).status_code == 200
    s.cid = s.get(f"{BASE}/auth/me").json()["id"]
    print("TRIAL USER", EMAIL, s.cid)
    yield s


def meter(u, slug):
    return next(m for m in u.get(f"{BASE}/portal/trial").json()["meters"] if m["slug"] == slug)


def test_ops_failed_preview_not_counted(u):
    assert meter(u, "weekly-ops-report")["used"] == 0
    mongo(f'db.users.updateOne({{_id:"{u.cid}"}},{{$set:{{email:"p10fail{int(time.time())}@northsidedental.co"}}}})')
    try:
        r = u.post(f"{BASE}/portal/ops-report/preview", json={}, timeout=120)
        print("failed preview", r.status_code, r.text[:300])
        assert r.status_code != 200 or r.json()["status"] != "Sent"
        assert meter(u, "weekly-ops-report")["used"] == 0
    finally:
        mongo(f'db.users.updateOne({{_id:"{u.cid}"}},{{$set:{{email:"{EMAIL}"}}}})')
    r = u.post(f"{BASE}/portal/ops-report/preview", json={}, timeout=120)
    print("ok preview", r.status_code, r.text[:200])
    assert r.status_code == 200 and r.json()["status"] == "Sent"
    assert meter(u, "weekly-ops-report")["used"] == 1


def test_triage_trial_cap(u):
    setup = u.get(f"{BASE}/portal/triage/setup").json()
    print("setup", setup)
    assert setup["cap"] == 20 and setup["address"].startswith("support+")
    adm = requests.Session()
    assert adm.post(f"{BASE}/auth/login", json={"email": "admin@fieldwork.co", "password": "Fieldwork-Admin-2026"}).status_code == 200
    acts = []
    for i in range(21):
        raw = (f"Message-ID: <p10cap{i}-{uuid.uuid4().hex}@example.com>\r\nFrom: Cust {i} <delivered+cust{i}@resend.dev>\r\nDelivered-To: {setup['address']}\r\n"
               f"Subject: Question number {i}\r\nContent-Type: text/plain\r\n\r\nHi, what are your opening hours? ({i})\r\n")
        r = adm.post(f"{BASE}/admin/triage/inject", json={"raw": raw}, timeout=90).json()
        acts.append(r["action"])
        last = r
    print("actions", acts)
    assert acts[:20] == ["triaged"] * 20 and acts[20] == "over_cap"
    s = u.get(f"{BASE}/portal/triage/setup").json()
    assert s["over_cap"] is True and s["held"] == 1 and s["cap_message"]
    m = u.get(f"{BASE}/portal/triage/messages/{last['id']}").json()
    assert m["status"] == "Over limit"
    rr = u.post(f"{BASE}/portal/triage/messages/{last['id']}/reply", json={"draft": "Hello there"})
    assert rr.status_code == 422
    assert meter(u, "support-triage")["used"] == 20
    open("/tmp/p10_trial_user.txt", "w").write(f"{EMAIL}\n{PW}\n{u.cid}\n")
