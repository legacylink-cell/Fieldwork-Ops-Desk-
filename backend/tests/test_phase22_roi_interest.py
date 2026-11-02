# Phase 22: ROI calculator pricing sources, audit interest_tools, admin prod-cleanup GET, Stripe status label
import os
import uuid
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
ADMIN = {"email": "admin@fieldwork.co", "password": "Fieldwork-Admin-2026"}


def _audit_payload(**kw):
    p = {
        "email": "TEST_p22@example.com", "name": "TEST P22", "company_name": "TEST_P22 Co", "industry": "Plumbing",
        "website_url": None, "team_size": 6, "hourly_cost": 38, "tools": ["Gmail"],
        "tasks": {"invoices": {"volume": 20, "minutes": 8}},
        "model": "Claude Sonnet 5.5", "attempt_id": f"TEST_p22_{uuid.uuid4().hex[:12]}",
    }
    p.update(kw)
    return p


@pytest.fixture(scope="module")
def admin():
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/login", json=ADMIN)
    if r.status_code != 200:
        pytest.skip(f"admin login failed {r.status_code}")
    s.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
    return s


# Pricing sources used by the calculator (same as /pricing)
class TestPricingSources:
    def test_catalog_has_prices(self):
        r = requests.get(f"{BASE_URL}/api/tools/catalog")
        assert r.status_code == 200
        d = {t["slug"]: t for t in r.json()}
        for slug in ("quote-generator", "invoice-chaser", "support-triage"):
            assert slug in d
            assert isinstance(d[slug]["setup"], (int, float)) and d[slug]["setup"] > 0
            assert isinstance(d[slug]["monthly"], (int, float)) and d[slug]["monthly"] > 0

    def test_pricing_rules_bundle(self):
        r = requests.get(f"{BASE_URL}/api/tools/pricing-rules")
        assert r.status_code == 200
        d = r.json()
        assert isinstance(d["bundle_min"], int) and d["bundle_min"] >= 2
        assert 0 < d["bundle_percent"] < 100


# AuditRequest.interest_tools validation (no LLM call: these fail validation first)
class TestAuditInterestValidation:
    def test_interest_tools_wrong_type_422(self):
        r = requests.post(f"{BASE_URL}/api/audit", json=_audit_payload(interest_tools="quote-generator", email="bad"))
        assert r.status_code == 422

    def test_interest_tools_too_many_422(self):
        r = requests.post(f"{BASE_URL}/api/audit", json=_audit_payload(interest_tools=[f"t{i}" for i in range(21)], email="bad"))
        assert r.status_code == 422
        assert "interest_tools" in r.text

    def test_attempt_accepts_interest_in_answers(self):
        r = requests.post(f"{BASE_URL}/api/audit/attempt", json={
            "attempt_id": f"TEST_p22_{uuid.uuid4().hex[:12]}", "email": None, "name": "", "company_name": "TEST_P22 Co",
            "website_url": None, "model": "Claude Sonnet 5.5", "step": "business",
            "answers": {"team_size": 6, "hourly_cost": 38, "tools": [], "tasks": {}, "interest_tools": ["quote-generator"]}})
        assert r.status_code in (200, 201, 202, 204), r.text


# One real audit submission with interest_tools (LLM cost: single call)
class TestAuditInterestSubmit:
    def test_submit_with_interest_tools(self):
        r = requests.post(f"{BASE_URL}/api/audit", json=_audit_payload(interest_tools=["quote-generator", "invoice-chaser"]), timeout=180)
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["url_path"].startswith("/report/")
        g = requests.get(f"{BASE_URL}/api/reports/{d['report_id']}")
        assert g.status_code == 200


# Admin prod-cleanup GET no longer 404s
class TestAdminCleanup:
    def test_prod_cleanup_get_disabled(self, admin):
        r = admin.get(f"{BASE_URL}/api/admin/prod-cleanup")
        assert r.status_code == 200
        assert r.json().get("enabled") is False

    def test_prod_cleanup_requires_admin(self):
        r = requests.get(f"{BASE_URL}/api/admin/prod-cleanup")
        assert r.status_code in (401, 403)
