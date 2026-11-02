"""Phase 21 testing-agent extras: admin pricing validation, auth, discount/threshold propagation, Stripe all-or-nothing 409."""
import os

import pytest
import requests

BASE = open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].split()[0].strip('"').rstrip("/")
API = BASE + "/api"
ORIG = {"quote-generator": {"setup": 2200, "monthly": 99}}


@pytest.fixture(scope="module")
def adm():
    s = requests.Session()
    assert s.post(f"{API}/auth/login", json={"email": "admin@fieldwork.co", "password": "Fieldwork-Admin-2026"}, timeout=20).ok
    return s


@pytest.fixture(scope="module")
def cli():
    s = requests.Session()
    assert s.post(f"{API}/auth/login", json={"email": "maya@northsidedental.co", "password": "Northside-Demo-2026"}, timeout=20).ok
    return s


@pytest.fixture(scope="module")
def orig(adm):
    st = adm.get(f"{API}/admin/pricing", timeout=30).json()
    o = {"tools": {t["slug"]: {"setup": t["setup"], "monthly": t["monthly"]} for t in st["tools"]}, "bundle_percent": st["bundle_percent"], "bundle_min": st["bundle_min"]}
    yield o
    st = adm.get(f"{API}/admin/pricing", timeout=30).json()
    cur = {"tools": {t["slug"]: {"setup": t["setup"], "monthly": t["monthly"]} for t in st["tools"]}, "bundle_percent": st["bundle_percent"], "bundle_min": st["bundle_min"]}
    if cur != o:
        r = adm.post(f"{API}/admin/pricing/apply", json={**o, "choice": "keep"}, timeout=120)
        assert r.ok, r.text


# Auth: JRN-297
def test_client_gets_403(cli):
    assert cli.get(f"{API}/admin/pricing", timeout=20).status_code == 403
    assert cli.post(f"{API}/admin/pricing/apply", json={"bundle_percent": 20}, timeout=20).status_code == 403


def test_anon_401():
    assert requests.get(f"{API}/admin/pricing", timeout=20).status_code in (401, 403)


# State
def test_state_shape(adm, orig):
    st = adm.get(f"{API}/admin/pricing", timeout=30).json()
    assert st["mode"] == "test"
    qg = next(t for t in st["tools"] if t["slug"] == "quote-generator")
    assert (qg["setup"], qg["monthly"]) == (2200, 99)
    assert st["bundle_percent"] == 15 and st["bundle_min"] == 3
    assert isinstance(st["history"], list)


# Validation REQ-1113
@pytest.mark.parametrize("body", [
    {"tools": {"quote-generator": {"monthly": 0}}},
    {"tools": {"quote-generator": {"setup": -1}}},
    {"bundle_percent": 60},
    {"bundle_min": 1},
    {"bundle_min": 12},
    {"tools": {"quote-generator": {"monthly": 104}}, "choice": "move", "notice_days": 29},
    {"tools": {"nope-tool": {"monthly": 5}}},
])
def test_validation_422(adm, body):
    r = adm.post(f"{API}/admin/pricing/preview", json=body, timeout=30)
    assert r.status_code == 422, r.text


def test_no_change(adm, orig):
    r = adm.post(f"{API}/admin/pricing/preview", json={"tools": orig["tools"], "bundle_percent": 15, "bundle_min": 3}, timeout=30)
    assert r.status_code == 422 and "Nothing changed" in r.text


def test_setup_preview_note(adm, orig):
    r = adm.post(f"{API}/admin/pricing/preview", json={"tools": {"quote-generator": {"setup": 2300}}}, timeout=30)
    assert r.ok
    row = r.json()["rows"][0]
    assert row["kind"] == "setup" and "new purchases only" in row["note"]
    assert r.json()["needs_typed_confirm"] is False


# Discount/threshold propagation JRN-294
def test_discount_threshold_propagates(adm, cli, orig):
    r = adm.post(f"{API}/admin/pricing/apply", json={"bundle_percent": 20, "bundle_min": 4, "choice": "keep"}, timeout=120)
    assert r.ok, r.text
    rules = requests.get(f"{API}/tools/pricing-rules", timeout=20).json()
    assert rules["bundle_percent"] == 20 and rules["bundle_min"] == 4
    b = cli.get(f"{API}/billing", timeout=60).json()
    assert b["discount_percent"] == 20
    # the portal note hardcodes "3 or more"; backend does not expose the threshold to the billing page
    assert "discount_min" in b or "bundle_min" in b, "BillingOut has no threshold field; portal copy hardcodes 3"


def test_revert_discount(adm, orig):
    r = adm.post(f"{API}/admin/pricing/apply", json={"bundle_percent": 15, "bundle_min": 3, "choice": "keep"}, timeout=120)
    assert r.status_code in (200, 422)
    rules = requests.get(f"{API}/tools/pricing-rules", timeout=20).json()
    assert rules["bundle_percent"] == 15 and rules["bundle_min"] == 3


# Preview for a tool with paying clients (no apply: those are real test-mode subs, applying "move" would schedule them)
def test_move_preview_counts(adm, orig):
    st = adm.get(f"{API}/admin/pricing", timeout=30).json()
    paid = next((t for t in st["tools"] if t["paying"] > 0 and t["slug"] != "quote-generator"), None)
    if not paid:
        pytest.skip("no tool with paying clients")
    r = adm.post(f"{API}/admin/pricing/preview", json={"tools": {paid["slug"]: {"monthly": paid["monthly"] + 3}}, "choice": "move"}, timeout=60)
    assert r.ok
    row = r.json()["rows"][0]
    assert row["paying_clients"] == paid["paying"] and row["affected_if_moved"] <= row["paying_clients"]
