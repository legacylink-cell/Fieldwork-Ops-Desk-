# Phase 26b: Calendly token connect (real Calendly rejects fake token), Cal.com connect/disconnect, Google reconnect link redirect, KPI google_reconnect
import os
import secrets
import requests
import pytest

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
B = f"{BASE_URL}/api/portal/appointments/bookings"


def _login(email, pw):
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/login", json={"email": email, "password": pw})
    if r.status_code != 200:
        pytest.skip(f"login failed {email}: {r.status_code}")
    return s


@pytest.fixture(scope="module")
def maya():
    return _login("maya@northsidedental.co", "Northside-Demo-2026")


@pytest.fixture(scope="module")
def admin():
    return _login("admin@fieldwork.co", "Fieldwork-Admin-2026")


# Calendly
class TestCalendly:
    def test_get_bookings_shape(self, maya):
        r = maya.get(B)
        assert r.status_code == 200
        d = r.json()
        assert d["calendly"]["connected"] is False
        assert "managed" in d["calendly"] and "account_email" in d["calendly"]

    def test_token_requires_confirm(self, maya):
        r = maya.post(f"{B}/calendly/token", json={"token": "x" * 40})
        assert r.status_code == 422

    def test_token_too_short(self, maya):
        r = maya.post(f"{B}/calendly/token", json={"token": "short", "confirm": True})
        assert r.status_code == 422

    def test_fake_token_rejected_by_real_calendly(self, maya):
        r = maya.post(f"{B}/calendly/token", json={"token": "TEST_" + secrets.token_urlsafe(40), "confirm": True})
        assert r.status_code == 422, r.text
        assert r.json()["detail"] == "Calendly didn't accept that token. Check you copied all of it, or generate a new one."
        assert maya.get(B).json()["calendly"]["connected"] is False

    def test_unauth(self):
        assert requests.get(B).status_code in (401, 403)
        assert requests.post(f"{B}/calendly/token", json={"token": "x" * 40, "confirm": True}).status_code in (401, 403)


# Cal.com
class TestCalcom:
    def test_connect_disconnect(self, maya):
        r = maya.post(f"{B}/calcom", json={"confirm": True})
        assert r.status_code == 200
        c = r.json()["calcom"]
        try:
            assert c["connected"] and "/api/hooks/bookings/" in c["url"] and c["url"].endswith("/calcom")
            assert c["secret"] and len(c["secret"]) == 48
            assert maya.get(B).json()["calcom"]["connected"] is True
        finally:
            d = maya.delete(f"{B}/calcom")
        assert d.status_code == 200
        assert d.json()["calcom"]["connected"] is False
        assert d.json()["removed_at_provider"] is None


# Google reconnect link
class TestGoogleReconnect:
    def test_random_token_redirects_link_expired(self):
        r = requests.get(f"{BASE_URL}/api/google-calendar/reconnect/{secrets.token_urlsafe(24)}", allow_redirects=False)
        assert r.status_code == 302
        assert r.headers["location"].endswith("/portal/appointments?google=link-expired")

    def test_google_status_has_status(self, maya):
        r = maya.get(f"{BASE_URL}/api/portal/appointments/google")
        assert r.status_code == 200
        assert "status" in r.json() and "available" in r.json()


# KPI health
class TestKpi:
    def test_kpi_google_reconnect(self, admin):
        r = admin.get(f"{BASE_URL}/api/admin/kpis")
        assert r.status_code == 200, r.text
        txt = r.text
        assert "google_reconnect" in txt and "Google Calendar needs reconnecting" in txt
