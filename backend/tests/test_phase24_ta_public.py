# Phase 24 TA: Invoice Chaser safety endpoints over the public URL (maya@northsidedental.co)
import os
import uuid
from datetime import date, timedelta

import pytest
import requests

def _base():
    v = os.environ.get("REACT_APP_BACKEND_URL")
    if not v:
        for ln in open("/app/frontend/.env"):
            if ln.startswith("REACT_APP_BACKEND_URL="):
                v = ln.split("=", 1)[1].strip()
    return v.rstrip("/")

BASE = _base()
API = f"{BASE}/api/portal/chaser"


@pytest.fixture(scope="module")
def s():
    ss = requests.Session()
    r = ss.post(f"{BASE}/api/auth/login", json={"email": "maya@northsidedental.co", "password": "Northside-Demo-2026"})
    if r.status_code != 200:
        pytest.skip(f"login failed {r.status_code}")
    ss.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
    st = ss.get(f"{API}/settings").json()
    yield ss
    # leave account not paused
    if ss.get(f"{API}/settings").json().get("paused_all") and not st.get("paused_all"):
        ss.post(f"{API}/resume-all")


@pytest.fixture(scope="module")
def created(s):
    ids = []
    yield ids
    for i in ids:
        s.delete(f"{API}/{i}")


def body(num, due, email=None, chase=True):
    return {"customer_name": "TEST_Cust", "customer_email": email or f"test_{uuid.uuid4().hex[:6]}@example.com", "invoice_number": num,
            "amount": 120.5, "currency": "USD", "issue_date": min(due, date.today()).isoformat(), "due_date": due.isoformat(), "pay_link": "", "chase": chase}


def test_plan_future_and_overdue(s):
    f = s.post(f"{API}/plan", json={"customer_email": "a@example.com", "due_date": (date.today() + timedelta(days=30)).isoformat()}).json()
    assert f["right_away"] is False and f["message"].startswith("First reminder goes to a@example.com on ")
    assert len(f["steps"]) >= 1
    o = s.post(f"{API}/plan", json={"customer_email": "a@example.com", "due_date": (date.today() - timedelta(days=10)).isoformat()}).json()
    assert o["right_away"] is True and "right away" in o["message"]
    for m in (f["message"], o["message"]):
        assert "\u2014" not in m and "\u2013" not in m


def test_save_without_chasing_and_resume_plan(s, created):
    num = f"TEST_P24_{uuid.uuid4().hex[:5]}"
    r = s.post(API, json=body(num, date.today() - timedelta(days=5), chase=False))
    assert r.status_code == 201, r.text
    inv = r.json(); created.append(inv["id"])
    assert inv["status"] == "Paused" and inv["pause_reason"] == "Saved without chasing"
    p = s.get(f"{API}/{inv['id']}/plan").json()
    assert p["right_away"] is True
    r = s.post(f"{API}/{inv['id']}/status", json={"action": "resume"})
    assert r.status_code == 200 and r.json()["status"] in ("Open", "Overdue")


def test_start_chasing_schedules(s, created):
    num = f"TEST_P24_{uuid.uuid4().hex[:5]}"
    inv = s.post(API, json=body(num, date.today() + timedelta(days=20))).json(); created.append(inv["id"])
    assert inv["status"] in ("Not due", "Open")
    assert any(st["status"] == "Scheduled" for st in inv["steps"])


def test_import_preview_writes_nothing(s, created):
    before = len(s.get(API).json())
    t = date.today()
    nums = [f"TEST_P24C_{uuid.uuid4().hex[:5]}" for _ in range(3)]
    csv = "name,email,invoice number,amount,due date\n" + "\n".join(
        f"TEST_C{i},test_c{i}_{uuid.uuid4().hex[:4]}@example.com,{n},10,{(t + timedelta(days=d)).isoformat()}" for i, (n, d) in enumerate(zip(nums, [-9, 15, 30])))
    csv += "\nbad,notanemail,X1,10,2026-01-01"
    p = s.post(f"{API}/import/preview", json={"csv": csv}).json()
    assert p["ready"] == 3 and p["right_away"] == 1 and p["later"] == 2 and p["skipped"] == 1
    assert len(s.get(API).json()) == before
    r = s.post(f"{API}/import", json={"csv": csv, "chase": False}).json()
    assert r["imported"] == 3
    for i in s.get(API).json():
        if i["invoice_number"] in nums:
            created.append(i["id"]); assert i["status"] == "Paused"


def test_settings_preview_and_test(s):
    st = s.get(f"{API}/settings").json()
    assert "send_hour" in st and "timezone" in st and "paused_all" in st
    pv = s.get(f"{API}/settings/preview").json()
    assert len(pv) >= 1 and "stop-reminders/sample" in pv[0]["html"]
    r = s.post(f"{API}/settings/test/1")
    print("settings_test:", r.status_code, r.text)
    assert r.status_code in (200, 429, 422), r.text
    assert s.post(f"{API}/settings/test/99").status_code == 404


def test_pause_all_resume_all(s, created):
    num = f"TEST_P24_{uuid.uuid4().hex[:5]}"
    inv = s.post(API, json=body(num, date.today() + timedelta(days=20))).json(); created.append(inv["id"])
    assert s.post(f"{API}/pause-all").json()["paused"] >= 1
    assert s.get(f"{API}/{inv['id']}").json()["pause_reason"] == "All chasing is paused"
    assert s.post(f"{API}/{inv['id']}/status", json={"action": "resume"}).status_code == 409
    n = s.post(API, json=body(f"TEST_P24_{uuid.uuid4().hex[:5]}", date.today() + timedelta(days=20))).json(); created.append(n["id"])
    assert n["status"] == "Paused"
    plan = s.get(f"{API}/resume-all/plan").json()
    assert plan["count"] >= 2
    assert s.post(f"{API}/resume-all").json()["resumed"] >= 2
    assert s.get(f"{API}/settings").json()["paused_all"] is False
    assert s.get(f"{API}/{inv['id']}").json()["status"] in ("Not due", "Open")


def test_unsubscribe_blocks_resume(s, created):
    email = f"test_unsub_{uuid.uuid4().hex[:5]}@example.com"
    a = s.post(API, json=body(f"TEST_P24U_{uuid.uuid4().hex[:5]}", date.today() + timedelta(days=20), email)).json(); created.append(a["id"])
    b = s.post(API, json=body(f"TEST_P24U_{uuid.uuid4().hex[:5]}", date.today() - timedelta(days=3), email, chase=False)).json(); created.append(b["id"])
    tok = a.get("claim_token")
    if not tok:
        from pymongo import MongoClient
        from dotenv import dotenv_values
        env = dotenv_values("/app/backend/.env")
        tok = MongoClient(env["MONGO_URL"])[env["DB_NAME"]].chase_invoices.find_one({"_id": a["id"]})["claim_token"]
    r = requests.post(f"{BASE}/api/public/invoices/{tok}/unsubscribe")
    assert r.status_code == 200 and "won't get any more" in r.json()["message"]
    for x in (a, b):
        g = s.get(f"{API}/{x['id']}").json()
        assert g["pause_reason"] == "Customer unsubscribed" and g["unsubscribed"] is True
        assert s.post(f"{API}/{x['id']}/status", json={"action": "resume"}).status_code == 409
    # new invoice to the same address is held
    p = s.post(f"{API}/plan", json={"customer_email": email, "due_date": date.today().isoformat()}).json()
    assert p["held"] == "Customer unsubscribed"
    c = s.post(API, json=body(f"TEST_P24U_{uuid.uuid4().hex[:5]}", date.today() + timedelta(days=5), email)).json(); created.append(c["id"])
    assert c["status"] == "Paused"
