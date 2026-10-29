# Iteration 4 retest: XFF spoof-proof rate limits, widget-test 404, quick regressions
import os
import subprocess
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
API = f"{BASE_URL}/api"
ADMIN = ("admin@fieldwork.co", "Fieldwork-Admin-2026")
TOM = ("tom@haldenandsons.co", "Halden-Demo-2026")
NORTHSIDE = "bot_KORfz9Qwe9HQdw"
BRIGHTLINE = "bot_rPAafF8r3pe8rw"


def mongo(js):
    subprocess.run(["mongosh", "--quiet", "test_database", "--eval", js], check=True, capture_output=True)


def login(creds):
    s = requests.Session()
    r = s.post(f"{API}/auth/login", json={"email": creds[0], "password": creds[1]})
    if r.status_code != 200:
        pytest.skip(f"login failed {r.status_code}")
    s.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
    return s


# Demo rate limit: spoofed XFF must not bypass
class TestDemoRateLimit:
    def test_spoofed_xff_cannot_bypass(self):
        mongo("db.demo_runs.deleteMany({})")
        try:
            for i in range(5):
                r = requests.post(f"{API}/demo", json={"url": "zzz-nohost.invalid"},
                                  headers={"X-Forwarded-For": f"10.0.0.{i+1}, 203.0.113.{i+1}"}, timeout=60)
                assert r.status_code != 429, f"call {i+1} hit 429 early"
            r = requests.post(f"{API}/demo", json={"url": "zzz-nohost.invalid"},
                              headers={"X-Forwarded-For": "198.51.100.77"}, timeout=60)
            assert r.status_code == 429
            assert "You've hit the demo limit" in r.json()["detail"]
            assert "discovery call" in r.json()["detail"].lower()
        finally:
            mongo("db.demo_runs.deleteMany({})")


# Login brute-force lockout per IP+email; XFF spoof can't bypass
class TestLoginLockout:
    def test_lockout_and_no_spoof_bypass(self):
        mongo("db.login_attempts.deleteMany({})")
        try:
            codes = []
            for i in range(5):
                r = requests.post(f"{API}/auth/login", json={"email": TOM[0], "password": "wrong-pass"},
                                  headers={"X-Forwarded-For": f"1.2.3.{i}"})
                codes.append(r.status_code)
            assert all(c == 401 for c in codes), codes
            r = requests.post(f"{API}/auth/login", json={"email": TOM[0], "password": "wrong-pass"},
                              headers={"X-Forwarded-For": "5.6.7.8"})
            assert r.status_code == 429
            # even correct password blocked during lockout, spoofed or not
            r = requests.post(f"{API}/auth/login", json={"email": TOM[0], "password": TOM[1]},
                              headers={"X-Forwarded-For": "99.99.99.99"})
            assert r.status_code == 429
        finally:
            mongo("db.login_attempts.deleteMany({})")
        r = requests.post(f"{API}/auth/login", json={"email": TOM[0], "password": TOM[1]})
        assert r.status_code == 200


# widget-test path validation
class TestWidgetTestPage:
    @pytest.mark.parametrize("pid", ["<script>", "%3Cscript%3Ealert(1)%3C%2Fscript%3E", "abc", "demo_x", "bot_<b>"])
    def test_non_bot_ids_404(self, pid):
        r = requests.get(f"{API}/widget-test/{pid}")
        assert r.status_code == 404

    def test_valid_page(self):
        r = requests.get(f"{API}/widget-test/{NORTHSIDE}")
        assert r.status_code == 200
        assert f"/api/widget/{NORTHSIDE}.js" in r.text


# Quick regressions
class TestRegression:
    def test_openapi(self):
        assert requests.get(f"{API}/openapi.json").status_code == 200

    def test_report_sample_redirect(self):
        r = requests.get(f"{BASE_URL}/report/sample")
        assert r.status_code == 200
        r2 = requests.get(f"{API}/reports/sample")
        assert r2.status_code == 200

    def test_widget_config_evil_origin_403(self):
        r = requests.get(f"{API}/widget/{NORTHSIDE}/config", headers={"Origin": "https://evil.example"})
        assert r.status_code == 403

    def test_widget_config_own_origin_ok(self):
        r = requests.get(f"{API}/widget/{NORTHSIDE}/config", headers={"Origin": BASE_URL})
        assert r.status_code == 200
        assert r.json()["name"] == "Robin"

    def test_brightline_resting_429(self):
        r = requests.post(f"{API}/widget/{BRIGHTLINE}/chat", headers={"Origin": BASE_URL, "Content-Type": "text/plain"},
                          data='{"message":"hi","visitor_id":"TEST_v_iter4"}')
        assert r.status_code == 429

    def test_admin_clients_have_plan_keys(self):
        s = login(ADMIN)
        r = s.get(f"{API}/admin/clients")
        assert r.status_code == 200
        rows = r.json()
        rows = rows if isinstance(rows, list) else rows.get("clients", [])
        plans = {row["user"]["email"]: (row["user"].get("plan"), row["user"].get("plan_status")) for row in rows}
        assert plans.get("maya@northsidedental.co", (None,))[0] == "growth"

    def test_tom_checkout_session(self):
        s = login(TOM)
        b = s.get(f"{API}/billing").json()
        assert not b.get("active"), f"Tom should have no plan: {b}"
