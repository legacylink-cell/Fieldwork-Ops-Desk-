# Phase 26: live Cal.com webhook against public URL (requires maya to have Cal.com connected; connects it itself if not)
import hashlib, hmac, json, os, uuid
from datetime import datetime, timedelta, timezone
import pytest, requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
CREATED = []


@pytest.fixture(scope="module")
def s():
    ses = requests.Session()
    r = ses.post(f"{BASE_URL}/api/auth/login", json={"email": "maya@northsidedental.co", "password": "Northside-Demo-2026"})
    if r.status_code != 200:
        pytest.skip("login failed")
    ses.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
    yield ses
    for i in CREATED:
        ses.delete(f"{BASE_URL}/api/portal/appointments/{i}")
    ses.delete(f"{BASE_URL}/api/portal/appointments/bookings/calcom")


@pytest.fixture(scope="module")
def cfg(s):
    r = s.post(f"{BASE_URL}/api/portal/appointments/bookings/calcom", json={"confirm": True})
    assert r.status_code == 200
    c = r.json()["calcom"]
    path = c["url"].split("/api/", 1)[1]
    return {"url": f"{BASE_URL}/api/{path}", "secret": c["secret"]}


def _body(uid, start):
    return json.dumps({"triggerEvent": "BOOKING_CREATED", "payload": {"uid": uid, "title": "TEST_Cal cleaning", "startTime": start.isoformat(),
        "endTime": (start + timedelta(minutes=45)).isoformat(), "attendees": [{"name": "TEST_CalUser", "email": "test_caluser@example.com"}]}}).encode()


def test_confirm_required(s):
    r = s.post(f"{BASE_URL}/api/portal/appointments/bookings/calcom", json={"confirm": False})
    assert r.status_code == 422


def test_bad_signature_401(s, cfg):
    uid = "TEST_" + uuid.uuid4().hex
    raw = _body(uid, datetime.now(timezone.utc).replace(microsecond=0) + timedelta(days=6))
    r = requests.post(cfg["url"], data=raw, headers={"Content-Type": "application/json", "X-Cal-Signature-256": "deadbeef"})
    assert r.status_code == 401
    rows = s.get(f"{BASE_URL}/api/portal/appointments").json()
    assert not [a for a in rows if a.get("customer_email") == "test_caluser@example.com"]


def test_created_signed(s, cfg):
    uid = "TEST_" + uuid.uuid4().hex
    raw = _body(uid, datetime.now(timezone.utc).replace(microsecond=0, second=0, minute=0) + timedelta(days=6))
    sig = hmac.new(cfg["secret"].encode(), raw, hashlib.sha256).hexdigest()
    r = requests.post(cfg["url"], data=raw, headers={"Content-Type": "application/json", "X-Cal-Signature-256": sig})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["action"] == "created"
    CREATED.append(d["id"])
    rows = s.get(f"{BASE_URL}/api/portal/appointments").json()
    a = next(x for x in rows if x["id"] == d["id"])
    assert a["customer_email"] == "test_caluser@example.com"
    assert a["duration_min"] == 45
    assert any(r["status"] == "Scheduled" for r in a["reminders"])
    # replay is idempotent
    r2 = requests.post(cfg["url"], data=raw, headers={"Content-Type": "application/json", "X-Cal-Signature-256": sig})
    assert r2.json()["action"] in ("updated", "linked")
    b = s.get(f"{BASE_URL}/api/portal/appointments/bookings").json()["calcom"]
    assert b["events"] >= 1 and b["last_event_at"]


def test_unknown_token_404():
    r = requests.post(f"{BASE_URL}/api/hooks/bookings/{'x'*32}/calcom", data=b"{}", headers={"X-Cal-Signature-256": "a"})
    assert r.status_code == 404
