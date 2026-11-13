# Phase 29/29b live review (testing agent): audit 422, sample report costs, Overview plan, setup requests, deck validation. Run with -n 0.
import os

import pytest
import requests
from dotenv import load_dotenv

load_dotenv("/app/frontend/.env")
B = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") + "/api"


def login(email, pw):
    s = requests.Session()
    r = s.post(f"{B}/auth/login", json={"email": email, "password": pw}, timeout=30)
    if r.status_code != 200:
        pytest.skip(f"login failed {email}: {r.status_code}")
    s.headers["Authorization"] = "Bearer " + r.json()["access_token"]
    return s


@pytest.fixture(scope="module")
def admin():
    return login("admin@fieldwork.co", "Fieldwork-Admin-2026")


# Audit validation
def test_audit_negative_volume_422_shape():
    body = {"email": "TEST_p29live@example.com", "company_name": "TEST_P29", "team_size": 3, "hourly_cost": 35,
            "tasks": {"leads": {"volume": -5, "minutes": 5}}}
    r = requests.post(f"{B}/audit", json=body, timeout=30)
    assert r.status_code == 422
    assert {"field": "tasks.leads.volume", "message": "Enter 0 or more"} in r.json()["fields"]


# Sample report costs
def test_sample_report_costs():
    rid = requests.get(f"{B}/reports/sample", timeout=60).json()["report_id"]
    c = requests.get(f"{B}/reports/{rid}", timeout=30).json()["costs"]
    assert c["self"]["setup"] == 0 and c["self"]["first_charge"] == c["monthly"]
    assert c["dfy"]["setup"] == c["dfy_setup"] == sum(t["setup"] for t in c["tools"])
    assert c["dfy"]["first_charge"] == c["dfy_setup"] + c["monthly"]
    if len(c["tools"]) >= 3:
        assert c["discounted"] and c["monthly"] < c["full_monthly"]
    if c["self"]["payback_weeks"] and c["dfy"]["payback_weeks"]:
        assert c["dfy"]["payback_weeks"] >= c["self"]["payback_weeks"]
    assert round(c["self"]["net_first_year"] - c["dfy"]["net_first_year"], 2) == c["dfy_setup"]


# Overview plan for demo user
def test_overview_demo_start_here():
    s = login("overview.demo@fieldwork.test", "Overview-Demo-2026")
    d = s.get(f"{B}/portal/overview", timeout=30)
    if d.status_code == 404:
        d = s.get(f"{B}/overview", timeout=30)
    assert d.status_code == 200, d.text
    d = d.json()
    assert d["plan"]["kind"] == "start" and len(d["plan"]["items"]) == 3 and d["plan"]["audit_path"] == "/audit"
    states = [t["state"] for t in d["rest"]]
    order = {"Running": 0, "Needs setup": 1}
    assert states == sorted(states, key=lambda x: order.get(x, 2))
    in_plan = {i["slug"] for i in d["plan"]["items"]}
    assert not in_plan & {t["slug"] for t in d["rest"]}


# Admin setup requests edge cases
def test_admin_setup_requests_patch_edges(admin):
    assert admin.get(f"{B}/admin/setup-requests", timeout=30).status_code == 200
    assert admin.patch(f"{B}/admin/setup-requests/nope-xyz", json={"status": "Done"}, timeout=30).status_code == 404
    assert admin.patch(f"{B}/admin/setup-requests/nope-xyz", json={}, timeout=30).status_code == 400


def test_setup_requests_unauthenticated():
    assert requests.get(f"{B}/admin/setup-requests", timeout=30).status_code in (401, 403)
    assert requests.get(f"{B}/billing/setup-requests", timeout=30).status_code in (401, 403)


# Tom billing: dfy checkout session (not paid) has setup line
def test_tom_billing_tools_and_dfy_checkout():
    s = login("tom@haldenandsons.co", "Halden-Demo-2026")
    r = s.get(f"{B}/billing", timeout=60)
    assert r.status_code == 200
    data = r.json()
    tools = data.get("tools") or []
    inactive = [t for t in tools if not t.get("active")]
    assert tools, data.keys()
    slug = (inactive or tools)[0]["slug"]
    c = s.post(f"{B}/billing/checkout", json={"tool": slug, "setup": "dfy"}, timeout=60)
    print("dfy checkout", slug, c.status_code, c.text[:200])
    assert c.status_code in (200, 409)
    if c.status_code == 200:
        assert c.json()["checkout_url"].startswith("https://checkout.stripe.com")
    bad = s.post(f"{B}/billing/checkout", json={"tool": slug, "setup": "bogus"}, timeout=30)
    assert bad.status_code == 422


# Deck preview validation
def test_deck_preview_negative_tasks_422(admin):
    meta = admin.get(f"{B}/admin/decks/meta", timeout=30).json()
    pre = meta["presets"]["Home services"]
    tools = [{"slug": s, **pre[s]} for s in list(pre)[:1]]
    tools[0]["tasks"] = -3
    body = {"company": "TEST_deck", "industry": "Home services", "team_size": 6, "hourly_cost": 38, "tools": tools, "setup_mode": "both"}
    r = admin.post(f"{B}/admin/decks/preview", json=body, timeout=30)
    assert r.status_code == 422
    body["tools"][0]["tasks"] = 10
    ok = admin.post(f"{B}/admin/decks/preview", json=body, timeout=30)
    assert ok.status_code == 200 and "alt" in ok.json()
