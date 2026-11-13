# Phase 29: audit validation, report costs, Overview plan. One test per journey. Run serially in its own process.
import os
import sys
import uuid
from datetime import datetime, timezone

import pytest
import requests
from dotenv import load_dotenv
from pymongo import MongoClient

sys.path.insert(0, "/app/backend")
load_dotenv("/app/backend/.env")
load_dotenv("/app/frontend/.env")
B = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") + "/api"
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
PW = "Phase29-Test-2026"
from auth import hash_password  # noqa: E402
from report_costs import costs_for, TASK_TOOL  # noqa: E402
from tool_catalog import BY_SLUG, BUNDLE, BUILT  # noqa: E402

BASE = {"email": "p29@example.com", "company_name": "P29", "team_size": 3, "hourly_cost": 35, "model": "Claude Sonnet 5.5",
        "tasks": {"leads": {"volume": 5, "minutes": 5}}}


def post(tasks=None, **over):
    body = {**BASE, **over}
    if tasks is not None:
        body["tasks"] = tasks
    return requests.post(f"{B}/audit", json=body, timeout=30)


@pytest.mark.parametrize("tasks,field,msg", [
    ({"leads": {"volume": -5, "minutes": 5}}, "tasks.leads.volume", "Enter 0 or more"),
    ({"leads": {"volume": 2.5, "minutes": 5}}, "tasks.leads.volume", "Enter a whole number"),
    ({"leads": {"volume": 5, "minutes": -1}}, "tasks.leads.minutes", "Enter 0 or more"),
    ({"leads": {"volume": 5, "minutes": 700}}, "tasks.leads.minutes", "Enter 600 or less"),
    ({"leads": {"volume": 200000, "minutes": 5}}, "tasks.leads.volume", "Enter 100,000 or less"),
])
def test_audit_task_fields_get_field_specific_422(tasks, field, msg):
    r = post(tasks)
    assert r.status_code == 422
    f = r.json()["fields"]
    assert {"field": field, "message": msg} in f
    assert "taking longer" not in r.text


@pytest.mark.parametrize("over,field,msg", [({"team_size": 0}, "team_size", "Enter 1 or more"), ({"hourly_cost": -3}, "hourly_cost", "Enter 1 or more"),
                                            ({"hourly_cost": 5000}, "hourly_cost", "Enter 2,000 or less")])
def test_audit_team_fields_get_field_specific_422(over, field, msg):
    r = post(None, **over)
    assert r.status_code == 422 and {"field": field, "message": msg} in r.json()["fields"]


def test_other_routes_keep_default_422_shape():
    r = requests.post(f"{B}/auth/login", json={"email": 5}, timeout=30)
    assert r.status_code == 422 and isinstance(r.json()["detail"], list)


def opp(key, annual):
    return {"task_key": key, "annual_usd": annual}


def test_costs_math_bundle_and_payback():
    c = costs_for([opp("invoices", 11138), opp("scheduling", 7956), opp("leads", 7426)])
    slugs = [TASK_TOOL[k] for k in ("invoices", "scheduling", "leads")]
    assert [t["slug"] for t in c["tools"]] == slugs
    assert c["dfy_setup"] == sum(BY_SLUG[s]["setup"] for s in slugs) and c["self"]["setup"] == 0
    d = c["dfy"]
    c = {**c, **d}
    full = sum(BY_SLUG[s]["monthly"] for s in slugs)
    assert c["full_monthly"] == full and c["discounted"] == (3 >= BUNDLE["min"])
    assert c["monthly"] == (round(full * (100 - BUNDLE["percent"])) / 100 if c["discounted"] else full)
    assert c["first_charge"] == c["setup"] + c["monthly"]
    assert c["net_first_year"] == c["annual_savings"] - c["setup"] - 12 * c["monthly"]
    w = c["payback_weeks"]
    import math
    weekly = c["annual_savings"] / 52
    assert weekly * w >= c["setup"] + c["monthly"] * math.ceil(w / (52 / 12))
    assert weekly * (w - 1) < c["setup"] + c["monthly"] * math.ceil((w - 1) / (52 / 12)) or w == 1


def test_costs_no_payback_within_year_is_none():
    c = costs_for([opp("support_emails", 300)])
    assert c["self"]["payback_weeks"] is None and c["self"]["net_first_year"] < 0 and c["dfy"]["payback_weeks"] is None


def test_sample_report_has_costs_section():
    sid = requests.get(f"{B}/reports/sample", timeout=30).json()["report_id"]
    r = requests.get(f"{B}/reports/{sid}", timeout=30).json()
    assert r["costs"] and r["costs"]["dfy"]["setup"] > 0 and r["costs"]["self"]["setup"] == 0 and r["costs"]["tools"]
    assert db.reports.find_one({"_id": sid}).get("sample_version") >= 4


@pytest.fixture
def client():
    made = {"users": [], "reports": [], "leads": []}

    def mk(with_audit=False):
        uid = f"user_p29{uuid.uuid4().hex[:8]}"
        email = f"{uid}@phase29.test"
        db.users.insert_one({"_id": uid, "email": email, "name": "P29", "company": "P29", "role": "client", "password_hash": hash_password(PW),
                             "providers": ["password"], "created_at": datetime.now(timezone.utc).isoformat(), "tools": {},
                             "free_access": {"invoice-chaser": {"until": None}, "crm-data-entry": {"until": None}}})
        made["users"].append(uid)
        if with_audit:
            rid = f"p29{uuid.uuid4().hex[:8]}"
            db.reports.insert_one({"_id": rid, "created_at": datetime.now(timezone.utc).isoformat(), "company_name": "P29",
                                   "opportunities": [{"task_key": "scheduling", "label": "Scheduling", "annual_usd": 7956, "hours_week": 4.0},
                                                     {"task_key": "invoices", "label": "Invoices", "annual_usd": 5000, "hours_week": 2.5},
                                                     {"task_key": "leads", "label": "Leads", "annual_usd": 3000, "hours_week": 1.5},
                                                     {"task_key": "reporting", "label": "Reports", "annual_usd": 900, "hours_week": 0.5}]})
            lid = db.leads.insert_one({"email": email, "source": "audit", "report_id": rid, "created_at": datetime.now(timezone.utc).isoformat()}).inserted_id
            made["reports"].append(rid)
            made["leads"].append(lid)
        s = requests.Session()
        s.headers["Authorization"] = "Bearer " + s.post(f"{B}/auth/login", json={"email": email, "password": PW}).json()["access_token"]
        return s
    yield mk
    db.users.delete_many({"_id": {"$in": made["users"]}})
    db.reports.delete_many({"_id": {"$in": made["reports"]}})
    db.leads.delete_many({"_id": {"$in": made["leads"]}})


def test_overview_plan_from_audit_first_then_ordered_rest(client):
    o = client(with_audit=True).get(f"{B}/portal/overview").json()
    p = o["plan"]
    assert p["kind"] == "audit" and p["report_path"].startswith("/report/p29")
    assert [i["slug"] for i in p["items"]] == ["appointment-reminders", "invoice-chaser", "lead-follow-up"]
    assert p["items"][0]["annual_usd"] == 7956 and not p["items"][0]["has_access"] and p["items"][0]["path"] == "/portal/automations#appointment-reminders"
    assert p["items"][1]["has_access"] and p["items"][1]["next_step"]
    rest = [t["slug"] for t in o["rest"]]
    assert "invoice-chaser" not in rest and rest == ["crm-data-entry"]
    assert not {"appointment-reminders", "lead-follow-up"} & {x["slug"] for x in o["others"]}


def test_overview_start_here_without_audit_and_isolation(client):
    a = client(with_audit=True).get(f"{B}/portal/overview").json()
    b = client().get(f"{B}/portal/overview").json()
    assert a["plan"]["kind"] == "audit"
    assert b["plan"]["kind"] == "start" and len(b["plan"]["items"]) == 3 and b["plan"]["audit_path"] == "/audit"
    assert {i["slug"] for i in b["plan"]["items"]} <= {t["slug"] for t in BUILT}
    assert "report_path" not in b["plan"]


def test_rest_order_running_then_setup():
    import overview
    cards = [{"slug": "a", "state": "Needs setup"}, {"slug": "b", "state": "Running"}, {"slug": "c", "state": "Needs setup"}]
    assert [c["slug"] for c in sorted(cards, key=lambda t: overview.ORDER.get(t["state"], 2))] == ["b", "a", "c"]
