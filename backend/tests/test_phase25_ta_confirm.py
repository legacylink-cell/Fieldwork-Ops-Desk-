# Phase 25 TA: ask-before-sending confirmations for Lead Follow-up and Appointment Reminders (public URL, maya, serial)
import os
import asyncio
from datetime import datetime, timedelta
import pytest
import requests
from motor.motor_asyncio import AsyncIOMotorClient
from dotenv import load_dotenv

load_dotenv("/app/frontend/.env")
load_dotenv("/app/backend/.env")
BASE = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/") + "/api"
CREATED = {"seq_leads": [], "appointments": []}


def _db_delete(col, ids):
    async def go():
        db = AsyncIOMotorClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
        if ids:
            await db[col].delete_many({"_id": {"$in": ids}})
            if col == "seq_leads":
                await db.seq_sends.delete_many({"lead_id": {"$in": ids}})
    asyncio.run(go())


@pytest.fixture(scope="module")
def s():
    ses = requests.Session()
    r = ses.post(f"{BASE}/auth/login", json={"email": "maya@northsidedental.co", "password": "Northside-Demo-2026"})
    if r.status_code != 200:
        pytest.skip("login failed")
    seq = ses.get(f"{BASE}/portal/sequences").json()[0]
    ses.seq = seq
    ses.orig_on = seq["on"]
    yield ses
    # restore sequence state + clean up only what we created
    cur = ses.get(f"{BASE}/portal/sequences").json()[0]
    if cur["on"] != ses.orig_on:
        ses.post(f"{BASE}/portal/sequences/{seq['id']}/state", json={"on": ses.orig_on})
    for aid in CREATED["appointments"]:
        ses.delete(f"{BASE}/portal/appointments/{aid}")
    _db_delete("seq_leads", CREATED["seq_leads"])


def _future(days=3, hour=10):
    return (datetime.now() + timedelta(days=days)).replace(hour=hour, minute=0).strftime("%Y-%m-%dT%H:%M")


# --- Lead Follow-up ---
class TestFollowUps:
    def test_plan_when_off(self, s):
        sid = s.seq["id"]
        s.post(f"{BASE}/portal/sequences/{sid}/state", json={"on": False})
        p = s.post(f"{BASE}/portal/sequences/plan", json={"email": "TEST_a@example.com"}).json()
        assert p["held"] and "Off" in p["message"]
        r = s.post(f"{BASE}/portal/sequences/{sid}/leads", json={"name": "TEST_off", "email": "test_off_p25@example.com", "start": True})
        assert r.status_code == 409

    def test_plan_when_on(self, s):
        sid = s.seq["id"]
        r = s.post(f"{BASE}/portal/sequences/{sid}/state", json={"on": True})
        assert r.json()["on"] is True
        p = s.post(f"{BASE}/portal/sequences/plan", json={"email": "test_on_p25@example.com"}).json()
        assert not p["held"]
        assert p["message"].startswith("First email goes to test_on_p25@example.com")
        assert len(p["steps"]) == len(s.seq["steps"])
        for ch in ("\u2014", "\u2013"):
            assert ch not in p["message"]

    def test_add_start_true(self, s):
        sid = s.seq["id"]
        r = s.post(f"{BASE}/portal/sequences/{sid}/leads", json={"name": "TEST_Start", "email": "test_start_p25@example.com", "start": True})
        assert r.status_code == 201, r.text
        lead = r.json(); CREATED["seq_leads"].append(lead["id"])
        assert lead["status"] == "Active"
        assert all(st["status"] == "Scheduled" for st in lead["steps"])

    def test_add_start_false_then_start(self, s):
        sid = s.seq["id"]
        r = s.post(f"{BASE}/portal/sequences/{sid}/leads", json={"name": "TEST_Hold", "email": "test_hold_p25@example.com", "start": False})
        assert r.status_code == 201, r.text
        lead = r.json(); CREATED["seq_leads"].append(lead["id"])
        assert lead["status"] == "Not started"
        assert not any(st["status"] == "Scheduled" for st in lead["steps"])
        r2 = s.post(f"{BASE}/portal/sequence-leads/{lead['id']}/start")
        assert r2.status_code == 200 and r2.json()["status"] == "Active"
        assert any(st["status"] == "Scheduled" for st in r2.json()["steps"])
        r3 = s.post(f"{BASE}/portal/sequence-leads/{lead['id']}/start")
        assert r3.status_code == 409

    def test_preview(self, s):
        r = s.get(f"{BASE}/portal/sequences/{s.seq['id']}/preview")
        assert r.status_code == 200
        items = r.json()
        assert len(items) == len(s.seq["steps"])
        assert all(i["html"] and i["subject"] for i in items)
        assert "{first_name}" not in items[0]["html"]

    def test_send_test(self, s):
        r = s.post(f"{BASE}/portal/sequences/{s.seq['id']}/test/1")
        assert r.status_code in (200, 502), r.text
        if r.status_code == 200:
            assert r.json()["last_test"]["status"] in ("Sent", "Failed")
        r2 = s.post(f"{BASE}/portal/sequences/{s.seq['id']}/test/9")
        assert r2.status_code in (404, 422)


# --- Appointment Reminders ---
class TestAppointments:
    def test_plan(self, s):
        p = s.post(f"{BASE}/portal/appointments/plan", json={"start": _future(), "customer_email": "test_appt_p25@example.com"})
        assert p.status_code == 200, p.text
        d = p.json()
        assert d["count"] >= 1 and "First reminder goes to" in d["message"]
        past = s.post(f"{BASE}/portal/appointments/plan", json={"start": "2020-01-01T10:00", "customer_email": ""})
        assert past.status_code == 422

    def test_add_remind_true_and_false_then_resume(self, s):
        base = {"customer_name": "TEST_P25 Remind", "customer_email": "test_appt_p25@example.com", "start": _future(), "duration_min": 30, "location": "", "notes": ""}
        a = s.post(f"{BASE}/portal/appointments", json={**base, "remind": True}).json(); CREATED["appointments"].append(a["id"])
        assert not a.get("pause_reason") and any(r["status"] == "Scheduled" for r in a["reminders"])
        b = s.post(f"{BASE}/portal/appointments", json={**base, "customer_name": "TEST_P25 Held", "remind": False}).json(); CREATED["appointments"].append(b["id"])
        assert b["pause_reason"] == "Saved without reminders"
        assert not any(r["status"] == "Scheduled" for r in b["reminders"])
        p = s.get(f"{BASE}/portal/appointments/{b['id']}/plan").json()
        assert p["count"] >= 1
        r = s.post(f"{BASE}/portal/appointments/{b['id']}/resume").json()
        assert not r.get("pause_reason") and any(x["status"] == "Scheduled" for x in r["reminders"])

    def test_import_preview_and_import(self, s):
        d1 = _future(4); d2 = _future(5)
        csv = f"name,email,start\nTEST_P25 CSV1,test_csv1_p25@example.com,{d1}\nTEST_P25 CSV2,,{d2}\nTEST_P25 Bad,x@example.com,2020-01-01 10:00\n"
        pv = s.post(f"{BASE}/portal/appointments/import/preview", json={"csv": csv}).json()
        assert pv["ready"] == 2 and pv["with_reminders"] == 1 and pv["no_email"] == 1 and pv["skipped"] == 1
        before = {a["id"] for a in s.get(f"{BASE}/portal/appointments").json()}
        r = s.post(f"{BASE}/portal/appointments/import", json={"csv": csv, "remind": False}).json()
        assert r["imported"] == 2
        new = [a for a in s.get(f"{BASE}/portal/appointments").json() if a["id"] not in before]
        CREATED["appointments"].extend(a["id"] for a in new)
        assert len(new) == 2
        assert all(a.get("pause_reason") for a in new if a["customer_email"])
