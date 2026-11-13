# Phase 27: Portal Overview built from tool access. Each test is one journey. Run serially.
import os
import secrets
import sys
import uuid
from datetime import datetime, timedelta, timezone

import pytest
import requests
from dotenv import load_dotenv
from pymongo import MongoClient

sys.path.insert(0, "/app/backend")
load_dotenv("/app/backend/.env")
load_dotenv("/app/frontend/.env")
B = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") + "/api"
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
PW = "Overview-Test-2026"
from auth import hash_password  # noqa: E402
from tool_catalog import BUILT  # noqa: E402

ALL = [t["slug"] for t in BUILT]
SEEDED = ["rate_items", "quotes", "tool_history", "chase_invoices", "triage_msgs", "appointments", "crm_records", "conversations", "ops_reports"]


def make_user(**extra):
    uid = f"user_p27{uuid.uuid4().hex[:8]}"
    email = f"{uid}@overview.test"
    db.users.insert_one({"_id": uid, "email": email, "name": "P27", "company": "P27 Co", "role": "client", "password_hash": hash_password(PW),
                         "providers": ["password"], "created_at": datetime.now(timezone.utc).isoformat(), "tools": {}, "free_access": {}, **extra})
    return uid, email


def login(email):
    s = requests.Session()
    r = s.post(f"{B}/auth/login", json={"email": email, "password": PW})
    assert r.status_code == 200, r.text
    s.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
    return s


@pytest.fixture
def users():
    made = []

    def mk(**extra):
        u = make_user(**extra)
        made.append(u[0])
        return u
    yield mk
    for coll in SEEDED:
        db[coll].delete_many({"client_id": {"$in": made}})
    db.users.delete_many({"_id": {"$in": made}})


def test_free_access_all_tools_shows_every_card(users):
    uid, email = users(free_access={s: {"until": None} for s in ALL})
    s = login(email)
    o = s.get(f"{B}/portal/overview").json()
    assert [t["slug"] for t in o["tools"]] == ALL
    assert all(t["access"]["kind"] == "free" and t["access"]["label"] == "Free access" for t in o["tools"])
    assert o["others"] == []
    assert s.get(f"{B}/portal/summary").json()["tools_on"] == 11
    for t in o["tools"]:
        assert t["state"] in ("Running", "Needs setup")
        if t["state"] == "Needs setup":
            assert t["next_step"] and t["path"].startswith("/portal/")
        assert t["stats"] and all("—" not in x and "–" not in x for x in t["stats"])


def test_paid_trial_and_none_access(users):
    future = (datetime.now(timezone.utc) + timedelta(days=5)).isoformat()
    uid, email = users(tools={"quote-generator": {"status": "active", "source": "stripe"}}, trial={"status": "running", "ends_at": future})
    o = login(email).get(f"{B}/portal/overview").json()
    kinds = {t["slug"]: t["access"]["kind"] for t in o["tools"]}
    assert kinds["quote-generator"] == "paid" and kinds["website-chatbot"] == "trial" and len(kinds) == 11
    uid2, email2 = users()
    o2 = login(email2).get(f"{B}/portal/overview").json()
    assert o2["tools"] == [] and len(o2["others"]) + len(o2["plan"]["items"]) == 11
    assert login(email2).get(f"{B}/portal/summary").json()["tools_on"] == 0


def test_expired_free_access_and_unpaid_tools_hidden(users):
    past = (datetime.now(timezone.utc) - timedelta(days=2)).date().isoformat()
    uid, email = users(free_access={"invoice-chaser": {"until": past}, "crm-data-entry": {"until": None}},
                       tools={"quote-generator": {"status": "inactive", "source": "stripe"}})
    o = login(email).get(f"{B}/portal/overview").json()
    assert [t["slug"] for t in o["tools"]] == ["crm-data-entry"]
    assert {t["slug"] for t in o["others"]} >= {"invoice-chaser", "quote-generator"}


def test_running_states_numbers_alerts_and_savings(users):
    uid, email = users(free_access={s: {"until": None} for s in ALL})
    now = datetime.now(timezone.utc)
    iso = now.isoformat()
    db.rate_items.insert_one({"_id": uuid.uuid4().hex, "client_id": uid, "name": "Mow", "price": 50, "created_at": iso})
    db.quotes.insert_many([{"_id": uuid.uuid4().hex, "client_id": uid, "lines": [], "tax_rate": 0, "token": secrets.token_urlsafe(16), "sent_at": iso, "created_at": iso} for _ in range(3)])
    db.tool_history.insert_many([{"client_id": uid, "tool": "email", "output": "x", "created_at": iso} for _ in range(6)])
    db.chase_invoices.insert_one({"_id": uuid.uuid4().hex, "client_id": uid, "customer_name": "A", "invoice_number": "1", "amount": 10,
                                  "due_date": now.date().isoformat(), "status": "Paused", "pause_reason": "Customer replied", "claim_token": secrets.token_urlsafe(16), "created_at": iso})
    db.appointments.insert_one({"_id": uuid.uuid4().hex, "client_id": uid, "customer_email": "", "status": "Scheduled", "start": now + timedelta(hours=20), "created_at": iso})
    db.triage_msgs.insert_one({"_id": uuid.uuid4().hex, "client_id": uid, "status": "Open", "category": "Urgent", "priority": "High", "created_at": iso})
    o = login(email).get(f"{B}/portal/overview").json()
    by = {t["slug"]: t for t in o["tools"]}
    assert by["quote-generator"]["state"] == "Running" and by["quote-generator"]["stats"][0] == "3 quotes sent in 30 days"
    assert by["email-reply-drafter"]["state"] == "Running" and by["email-reply-drafter"]["stats"][0] == "6 replies drafted in 30 days"
    assert by["invoice-chaser"]["state"] == "Running"
    assert by["appointment-reminders"]["state"] == "Running"
    assert by["website-chatbot"]["state"] == "Needs setup" and "website" in by["website-chatbot"]["next_step"]
    keys = {a["key"] for a in o["alerts"]}
    assert {"invoice-replies", "appt-no-email", "triage-urgent"} <= keys
    assert o["running"] + o["needs_setup"] == 11
    # 3 quotes x 20 min + 6 drafts x 5 min + 1 triage x 4 min = 94 min
    assert o["savings"]["actions"] == 10 and o["savings"]["hours"] == round(94 / 60, 1)
    assert o["savings"]["minutes_per_action"]["quotes_sent"] == 20


def test_client_isolation(users):
    a, ea = users(free_access={s: {"until": None} for s in ALL})
    b, eb = users(free_access={s: {"until": None} for s in ALL})
    db.tool_history.insert_many([{"client_id": a, "tool": "email", "output": "x", "created_at": datetime.now(timezone.utc).isoformat()} for _ in range(4)])
    ob = {t["slug"]: t for t in login(eb).get(f"{B}/portal/overview").json()["tools"]}
    assert ob["email-reply-drafter"]["state"] == "Needs setup" and ob["email-reply-drafter"]["stats"][0].startswith("0 ")
    assert requests.get(f"{B}/portal/overview").status_code == 401


def test_admin_cannot_use_client_overview():
    s = requests.Session()
    r = s.post(f"{B}/auth/login", json={"email": "admin@fieldwork.co", "password": "Fieldwork-Admin-2026"})
    assert r.status_code == 200
    s.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
    assert s.get(f"{B}/portal/overview").status_code == 403


def test_overview_is_fast(users):
    import time
    uid, email = users(free_access={s: {"until": None} for s in ALL})
    s = login(email)
    t0 = time.time()
    assert s.get(f"{B}/portal/overview").status_code == 200
    assert time.time() - t0 < 2.0


def test_ops_loop_includes_free_access_clients():
    import inspect
    import ops_report
    src = inspect.getsource(ops_report.ops_loop)
    assert "free_access." in src
