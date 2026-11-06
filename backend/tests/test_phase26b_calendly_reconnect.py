# Phase 26b: Calendly easy setup and the Google reconnect email, with mocked Calendly and Google. Run serially.
import asyncio
import hashlib
import hmac
import json
import os
import sys
import time
import uuid
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
import requests
from dotenv import load_dotenv
from fastapi import HTTPException
from pymongo import MongoClient

sys.path.insert(0, "/app/backend")
load_dotenv("/app/backend/.env")
load_dotenv("/app/frontend/.env")
SITE = os.environ["REACT_APP_BACKEND_URL"].rstrip("/")
B = SITE + "/api"
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
EMAIL, PW = "maya@northsidedental.co", "Northside-Demo-2026"
TAG = f"p26b{uuid.uuid4().hex[:6]}"
LOOP = asyncio.new_event_loop()
FAKE_TOKEN = "eyJ" + "x" * 60


def run(coro):
    return LOOP.run_until_complete(coro)


@pytest.fixture(scope="module")
def doc():
    u = db.users.find_one({"email": EMAIL})
    saved = (db.appt_settings.find_one({"_id": u["_id"]}) or {}).get("bookings")
    g_saved = db.google_calendar.find_one({"_id": u["_id"]})
    yield u
    aids = [a["_id"] for a in db.appointments.find({"client_id": u["_id"], "customer_email": {"$regex": TAG}})]
    db.appt_sends.delete_many({"appt_id": {"$in": aids}})
    db.appointments.delete_many({"_id": {"$in": aids}})
    db.google_reconnect.delete_many({"client_id": u["_id"]})
    db.google_calendar.delete_one({"_id": u["_id"]})
    if g_saved:
        db.google_calendar.insert_one(g_saved)
    if saved is None:
        db.appt_settings.update_one({"_id": u["_id"]}, {"$unset": {"bookings": ""}})
    else:
        db.appt_settings.update_one({"_id": u["_id"]}, {"$set": {"bookings": saved}})


def calendly_mock(calls, me_status=200, hook_status=201, hook_text=None):
    def handler(req: httpx.Request):
        calls.append((req.method, req.url.path, req.headers.get("authorization"), req.content))
        if req.url.path == "/users/me":
            return httpx.Response(me_status, json={"resource": {"uri": "https://api.calendly.com/users/U1", "email": "design@mozeid.com",
                                                                 "current_organization": "https://api.calendly.com/organizations/O1"}} if me_status == 200 else {"title": "Unauthenticated"})
        if req.method == "POST" and req.url.path == "/webhook_subscriptions":
            if hook_status != 201:
                return httpx.Response(hook_status, text=hook_text or json.dumps({"title": "Permission Denied"}))
            return httpx.Response(201, json={"resource": {"uri": "https://api.calendly.com/webhook_subscriptions/W1"}})
        if req.method == "DELETE" and req.url.path == "/webhook_subscriptions/W1":
            return httpx.Response(204)
        return httpx.Response(404)
    return httpx.MockTransport(handler)


def connect(doc, monkeypatch, calls, **kw):
    import bookings
    monkeypatch.setattr(bookings, "TRANSPORT", calendly_mock(calls, **kw))
    return run(bookings.calendly_token(bookings.TokenIn(token=FAKE_TOKEN, confirm=True), doc))


# ---------- Calendly easy setup ----------
def test_calendly_needs_confirmation(doc):
    import bookings
    with pytest.raises(HTTPException) as e:
        run(bookings.calendly_token(bookings.TokenIn(token=FAKE_TOKEN, confirm=False), doc))
    assert e.value.status_code == 422


def test_calendly_bad_token(doc, monkeypatch):
    import bookings
    with pytest.raises(HTTPException) as e:
        connect(doc, monkeypatch, [], me_status=401)
    assert e.value.detail == bookings.MSG_BAD


def test_calendly_plan_refused_shows_plan_message(doc, monkeypatch):
    import bookings
    with pytest.raises(HTTPException) as e:
        connect(doc, monkeypatch, [], hook_status=403, hook_text=json.dumps({"title": "Permission Denied", "message": "Please upgrade to a paid Calendly account."}))
    assert e.value.detail == bookings.MSG_PLAN == ("Calendly says this account's plan can't send bookings to other apps. "
                                                   "Your bookings still reach us through your connected calendar.")


def test_calendly_token_without_permission(doc, monkeypatch):
    import bookings
    with pytest.raises(HTTPException) as e:
        connect(doc, monkeypatch, [], hook_status=403)
    assert e.value.detail == bookings.MSG_SCOPE
    assert not ((db.appt_settings.find_one({"_id": doc["_id"]}) or {}).get("bookings") or {}).get("calendly", {}).get("api_token")


def test_calendly_connect_creates_webhook_and_receives_bookings(doc, monkeypatch):
    import bookings
    calls = []
    out = connect(doc, monkeypatch, calls)
    c = out["calendly"]
    assert c["connected"] and c["managed"] and c["account_email"] == "design@mozeid.com" and c["secret"] is None
    method, path, auth, body = next(x for x in calls if x[1] == "/webhook_subscriptions")
    sent = json.loads(body)
    stored = db.appt_settings.find_one({"_id": doc["_id"]})["bookings"]["calendly"]
    assert auth == f"Bearer {FAKE_TOKEN}"
    assert sent["scope"] == "user" and sorted(sent["events"]) == ["invitee.canceled", "invitee.created"]
    assert sent["user"].endswith("/users/U1") and sent["organization"].endswith("/organizations/O1")
    assert sent["url"] == bookings.hook_url(stored["token"], "calendly") and sent["signing_key"] == stored["secret"]
    assert FAKE_TOKEN not in json.dumps(stored, default=str)
    from google_calendar import unseal
    assert unseal(stored["api_token"])["t"] == FAKE_TOKEN
    # A real signed delivery to the live server lands as an appointment.
    email = f"{TAG}-cly@example.com"
    start = (datetime.now(timezone.utc) + timedelta(days=4)).strftime("%Y-%m-%dT%H:%M:%SZ")
    raw = json.dumps({"event": "invitee.created", "payload": {"uri": f"https://api.calendly.com/x/{TAG}", "email": email, "name": "Ana Diaz",
                                                              "scheduled_event": {"start_time": start, "end_time": start, "name": "Consult"}}}).encode()
    t = str(int(time.time()))
    sig = hmac.new(stored["secret"].encode(), f"{t}.".encode() + raw, hashlib.sha256).hexdigest()
    r = requests.post(f"{B}/hooks/bookings/{stored['token']}/calendly", data=raw, headers={"Content-Type": "application/json", "Calendly-Webhook-Signature": f"t={t},v1={sig}"})
    assert r.status_code == 200 and r.json()["action"] == "created", r.text
    assert db.appointments.find_one({"client_id": doc["_id"], "customer_email": email})


def test_calendly_disconnect_deletes_webhook_and_token(doc, monkeypatch):
    import bookings
    calls = []
    connect(doc, monkeypatch, calls)
    out = run(bookings.disconnect("calendly", doc))
    assert ("DELETE", "/webhook_subscriptions/W1") in [(m, p) for m, p, *_ in calls]
    assert out["removed_at_provider"] is True and out["calendly"]["connected"] is False
    assert "calendly" not in ((db.appt_settings.find_one({"_id": doc["_id"]}) or {}).get("bookings") or {})


# ---------- Google reconnect email ----------
@pytest.fixture()
def gc(monkeypatch, doc):
    monkeypatch.setenv("GOOGLE_CALENDAR_CLIENT_ID", "test-client.apps.googleusercontent.com")
    monkeypatch.setenv("GOOGLE_CALENDAR_CLIENT_SECRET", "test-secret")
    import google_calendar as g
    import mailer
    sent = []

    async def fake_send(**kw):
        sent.append(kw)
        return "mid-1"
    monkeypatch.setattr(mailer, "send_email", fake_send)
    state = {"refresh": 400}

    def handler(req):
        if str(req.url).startswith(g.TOKEN_URL):
            form = parse_qs(req.content.decode())
            if form.get("grant_type") == ["refresh_token"] and state["refresh"] != 200:
                return httpx.Response(state["refresh"], json={"error": "invalid_grant"})
            return httpx.Response(200, json={"access_token": "at-2", "refresh_token": "rt-2", "expires_in": 3600, "scope": g.SCOPES})
        if str(req.url).startswith(g.USERINFO_URL):
            return httpx.Response(200, json={"email": state.get("email", "design@mozeid.com")})
        if "/users/me/calendarList" in str(req.url):
            return httpx.Response(200, json={"items": [{"id": "design@mozeid.com", "summary": "Design", "primary": True}, {"id": "team@x", "summary": "Team"}]})
        if "/events" in str(req.url):
            return httpx.Response(200, json={"items": []})
        return httpx.Response(404)
    monkeypatch.setattr(g, "TRANSPORT", httpx.MockTransport(handler))
    db.google_calendar.replace_one({"_id": doc["_id"]}, {"_id": doc["_id"], "email": "design@mozeid.com", "status": "ok", "selected": ["design@mozeid.com", "team@x"],
                                                         "calendars": [], "last_sync": datetime.now(timezone.utc).isoformat(),
                                                         "tokens": g.seal({"access_token": "old", "refresh_token": "rt-1", "expires_at": 0})}, upsert=True)
    db.google_reconnect.delete_many({"client_id": doc["_id"]})
    g.sent, g.state = sent, state
    return g


def test_reconnect_marked_emailed_once_and_reminder_after_3_days(gc, doc):
    a_id = uuid.uuid4().hex
    db.appointments.insert_one({"_id": a_id, "client_id": doc["_id"], "source": "google", "key": f"x|{TAG}", "status": "Scheduled", "customer_name": "Kept",
                                "customer_email": f"{TAG}-kept@example.com", "start": datetime.now(timezone.utc) + timedelta(days=2), "token": TAG, "created_at": "x"})
    db.appt_sends.insert_one({"_id": f"{a_id}-1", "appt_id": a_id, "client_id": doc["_id"], "offset": 1440, "status": "Scheduled", "due_at": datetime.now(timezone.utc) + timedelta(days=1)})
    res = run(gc.sync_google(doc))
    assert res["error"] == gc.RECONNECT_MSG
    g = db.google_calendar.find_one({"_id": doc["_id"]})
    assert g["status"] == "reconnect" and g["reconnect_emails"] == 1 and g["tokens"]
    assert len(gc.sent) == 1 and gc.sent[0]["to"] == doc["email"]
    body = gc.sent[0]["text"]
    assert "keep sending" in body and "won't reach us" in body and "/api/google-calendar/reconnect/" in body
    assert "\u2014" not in body and "\u2013" not in body
    # Existing appointments and their reminders are untouched.
    assert db.appointments.find_one({"_id": a_id})["status"] == "Scheduled" and db.appt_sends.find_one({"_id": f"{a_id}-1"})["status"] == "Scheduled"
    run(gc.sync_google(doc))
    assert len(gc.sent) == 1
    db.google_calendar.update_one({"_id": doc["_id"]}, {"$set": {"reconnect_emailed_at": (datetime.now(timezone.utc) - timedelta(days=4)).isoformat()}})
    run(gc.sync_google(doc))
    assert len(gc.sent) == 2 and "Reminder" in gc.sent[1]["html"]
    db.google_calendar.update_one({"_id": doc["_id"]}, {"$set": {"reconnect_emailed_at": (datetime.now(timezone.utc) - timedelta(days=10)).isoformat()}})
    run(gc.sync_google(doc))
    assert len(gc.sent) == 2
    status = run(gc.status_of(doc["_id"]))
    assert status["status"] == "reconnect" and status["message"].startswith("Needs reconnecting")
    db.appt_sends.delete_one({"_id": f"{a_id}-1"})
    db.appointments.delete_one({"_id": a_id})


def test_reconnect_link_starts_google_and_clears_state(gc, doc):
    run(gc.sync_google(doc))
    token = db.google_reconnect.find_one({"client_id": doc["_id"]})["_id"]
    resp = run(gc.reconnect(token))
    loc = urlparse(resp.headers["location"])
    q = parse_qs(loc.query)
    assert resp.status_code == 302 and loc.netloc == "accounts.google.com" and q["login_hint"] == ["design@mozeid.com"]
    assert "calendar.readonly" in q["scope"][0]
    gc.state["refresh"] = 200
    back = run(gc.callback(state=q["state"][0], code="code-2"))
    assert back.headers["location"].endswith("google=connected")
    g = db.google_calendar.find_one({"_id": doc["_id"]})
    assert g["status"] == "ok" and "reconnect_emails" not in g and "reconnect_since" not in g
    assert g["selected"] == ["design@mozeid.com", "team@x"]
    assert db.google_reconnect.count_documents({"client_id": doc["_id"]}) == 0
    assert run(gc.reconnect(token)).headers["location"].endswith("google=link-expired")
    assert run(gc.reconnect("nope" * 8)).headers["location"].endswith("google=link-expired")


def test_reconnect_link_is_single_use_and_same_account_only(gc, doc):
    run(gc.sync_google(doc))
    token = db.google_reconnect.find_one({"client_id": doc["_id"]})["_id"]
    q = parse_qs(urlparse(run(gc.reconnect(token)).headers["location"]).query)
    assert run(gc.reconnect(token)).headers["location"].endswith("google=link-expired")
    gc.state.update(refresh=200, email="someone-else@example.com")
    assert run(gc.callback(state=q["state"][0], code="code-3")).headers["location"].endswith("google=wrong-account")
    g = db.google_calendar.find_one({"_id": doc["_id"]})
    assert g["status"] == "reconnect" and g["email"] == "design@mozeid.com"


def test_kpi_health_card_lists_reconnects(gc, doc):
    run(gc.sync_google(doc))
    s = requests.Session()
    assert s.post(f"{B}/auth/login", json={"email": "admin@fieldwork.co", "password": "Fieldwork-Admin-2026"}).status_code == 200
    data = s.get(f"{B}/admin/kpis").json()
    flat = json.dumps(data)
    assert "google_reconnect" in flat and "Google Calendar needs reconnecting" in flat


def test_no_paid_calendly_claims_left():
    import re
    text = re.sub(r"<script.*?</script>", "", requests.get(f"{SITE}/faq").text, flags=re.S)
    assert "on any Calendly plan" in text and "only on its paid plans" not in text
    src = open("/app/frontend/src/components/app/AppointmentsAuto.jsx").read()
    assert "only offers webhooks on its paid plans" not in src and "we'll set it up with you" not in src
