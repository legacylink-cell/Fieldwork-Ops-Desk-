# Fieldwork Phase 1 API regression tests (audit, reports, contact, leads, config, openapi)
import os
import re
import time
import pytest
import requests
from decimal import Decimal, ROUND_HALF_UP

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
API = f"{BASE_URL}/api"
URL_NOTE = "We couldn't read your website, so this report is based on your answers."
EMAIL_ERROR = "Enter a valid email so we can save your report"
PCT = {"leads": .60, "invoices": .70, "support_emails": .50, "scheduling": .75, "data_entry": .80, "reporting": .65}
BANNED = re.compile(r"as an ai|language model|i am an ai|as an assistant", re.I)

TASKS = {
    "leads": {"volume": 20, "minutes": 15},
    "invoices": {"volume": 40, "minutes": 10},
    "support_emails": {"volume": 30, "minutes": 6},
    "scheduling": {"volume": 0, "minutes": 0},
    "data_entry": {"volume": 50, "minutes": 3},
    "reporting": {"volume": 1, "minutes": 60},
}


_ADMIN = {}


def admin_h():
    # Phase 2: GET /api/leads is admin-only
    if "h" not in _ADMIN:
        r = requests.post(f"{API}/auth/login", json={"email": "admin@fieldwork.co", "password": "Fieldwork-Admin-2026"})
        _ADMIN["h"] = {"Authorization": f"Bearer {r.json()['access_token']}"}
    return _ADMIN["h"]


def payload(model, url=None, email="TEST_audit@example.com"):
    return {"email": email, "name": "TEST User", "company_name": "TEST Bakery", "industry": "Wholesale bakery",
            "website_url": url, "team_size": 5, "hourly_cost": 30, "tools": ["QuickBooks", "Gmail"],
            "tasks": TASKS, "model": model}


def verify_math(rep):
    hourly = rep["hourly_cost"]
    for o in rep["opportunities"]:
        ms = Decimal(str(o["volume"])) * Decimal(str(o["minutes"])) * Decimal(str(PCT[o["task_key"]]))
        assert o["automation_pct"] == PCT[o["task_key"]]
        assert o["hours_week"] == float((ms / 60).quantize(Decimal("0.01"), ROUND_HALF_UP)), o
        assert o["annual_usd"] == int((ms * 52 * Decimal(str(hourly)) / 60).quantize(Decimal("1"), ROUND_HALF_UP)), o
    assert abs(rep["totals"]["hours_week"] - sum(o["hours_week"] for o in rep["opportunities"])) < 0.005
    assert rep["totals"]["annual_usd"] == sum(o["annual_usd"] for o in rep["opportunities"])
    chosen = {o["task_key"] for o in rep["opportunities"]}
    rest = {o["task_key"] for o in rep["not_prioritised"]}
    assert not (chosen & rest)
    # zero-volume task (scheduling) must not appear anywhere
    assert "scheduling" not in chosen | rest
    assert chosen | rest == {"leads", "invoices", "support_emails", "data_entry", "reporting"}
    for stage in ("day_30", "day_60", "day_90"):
        assert len(rep["roadmap"][stage]) >= 1
    blob = " ".join([rep["headline"], rep["summary"], rep["pull_quote"]] +
                    [o["rationale"] + o["approach"] + o["title"] for o in rep["opportunities"]] +
                    [i["title"] + i["detail"] for s in rep["roadmap"].values() for i in s])
    assert not BANNED.search(blob)


class TestBasics:
    def test_health(self):
        r = requests.get(f"{API}/health")
        assert r.status_code == 200 and r.json()["status"] == "ok"

    def test_openapi(self):
        r = requests.get(f"{API}/openapi.json")
        assert r.status_code == 200
        assert "/api/audit" in r.json()["paths"]

    def test_config(self):
        d = requests.get(f"{API}/audit/config").json()
        assert d["models"] == ["Claude Sonnet 5.5", "GPT 5.5", "Gemini 3.1 Pro"]
        assert {t["key"]: t["automation_pct"] for t in d["task_types"]} == PCT
        assert d["messages"]["url_note"] == URL_NOTE

    def test_sample_report(self):
        r = requests.get(f"{API}/reports/sample")
        assert r.status_code == 200
        rid = r.json()["report_id"]
        rep = requests.get(f"{API}/reports/{rid}").json()
        assert rep["sample"] is True and rep["opportunities"]

    def test_report_404(self):
        assert requests.get(f"{API}/reports/doesnotexist1").status_code == 404


class TestAuditValidation:
    @pytest.mark.parametrize("email", ["", "bad", "a@b", "x @y.com"])
    def test_invalid_email_422(self, email):
        r = requests.post(f"{API}/audit", json=payload("GPT 5.5", email=email))
        assert r.status_code == 422
        assert r.json()["detail"] == EMAIL_ERROR

    def test_no_tasks_422(self):
        p = payload("GPT 5.5")
        p["tasks"] = {k: {"volume": 0, "minutes": 0} for k in PCT}
        r = requests.post(f"{API}/audit", json=p)
        assert r.status_code == 422

    def test_bad_model_422(self):
        r = requests.post(f"{API}/audit", json=payload("GPT 4"))
        assert r.status_code == 422


@pytest.mark.parametrize("model,url,expect_note", [
    ("Claude Sonnet 5.5", "https://example.com", None),
    ("GPT 5.5", "https://nonexistent-domain-xyz123.com", URL_NOTE),
    ("Gemini 3.1 Pro", None, None),
])
def test_audit_real_llm(model, url, expect_note):
    t0 = time.time()
    r = requests.post(f"{API}/audit", json=payload(model, url), timeout=120)
    elapsed = time.time() - t0
    print(f"{model} took {elapsed:.1f}s")
    assert r.status_code == 200, r.text
    d = r.json()
    rid = d["report_id"]
    assert len(rid) == 12 and d["url_path"] == f"/report/{rid}"
    assert elapsed < 60
    rep = requests.get(f"{API}/reports/{rid}").json()
    assert rep["model_label"] == model
    assert rep["website"]["note"] == expect_note
    if url is None:
        assert rep["website"]["url"] is None
    verify_math(rep)
    leads = requests.get(f"{API}/leads", headers=admin_h(), params={"source": "audit"}).json()
    assert any(l.get("report_id") == rid for l in leads)


class TestContact:
    def test_contact_success_and_listed(self):
        r = requests.post(f"{API}/contact", json={"name": "TEST Contact", "email": "TEST_c@example.com",
                                                  "company": "TEST Co", "message": "Invoices take ages"})
        assert r.status_code == 201
        lid = r.json()["id"]
        leads = requests.get(f"{API}/leads", headers=admin_h(), params={"source": "contact"}).json()
        match = [l for l in leads if l["id"] == lid]
        assert match and match[0]["email"] == "test_c@example.com" and match[0]["source"] == "contact"

    def test_contact_empty_422(self):
        before = len(requests.get(f"{API}/leads", headers=admin_h(), params={"source": "contact", "limit": 500}).json())
        r = requests.post(f"{API}/contact", json={})
        assert r.status_code == 422
        errs = r.json()["detail"]["errors"]
        assert set(errs) >= {"name", "email", "message"}
        after = len(requests.get(f"{API}/leads", headers=admin_h(), params={"source": "contact", "limit": 500}).json())
        assert before == after
