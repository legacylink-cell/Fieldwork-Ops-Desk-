# Phase 26: Appointment Reminders status, booking webhooks and Google Calendar. Run serially.
import asyncio
import hashlib
import hmac
import json
import os
import re
import sys
import time
import uuid
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
import requests
from dotenv import load_dotenv
from pymongo import MongoClient

sys.path.insert(0, "/app/backend")
load_dotenv("/app/backend/.env")
load_dotenv("/app/frontend/.env")
SITE = os.environ["REACT_APP_BACKEND_URL"].rstrip("/")
B = SITE + "/api"
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
EMAIL, PW = "maya@northsidedental.co", "Northside-Demo-2026"
TAG = f"p26{uuid.uuid4().hex[:6]}"
LOOP = asyncio.new_event_loop()


def run(coro):
    return LOOP.run_until_complete(coro)


@pytest.fixture(scope="module")
def s():
    u = db.users.find_one({"email": EMAIL})
    saved = (db.appt_settings.find_one({"_id": u["_id"]}) or {}).get("bookings")
    sess = requests.Session()
    assert sess.post(f"{B}/auth/login", json={"email": EMAIL, "password": PW}).status_code == 200
    sess.cid = u["_id"]
    yield sess
    aids = [a["_id"] for a in db.appointments.find({"client_id": u["_id"], "$or": [{"customer_name": {"$regex": TAG}}, {"customer_email": {"$regex": TAG}}]})]
    db.appt_sends.delete_many({"appt_id": {"$in": aids}})
    db.appointments.delete_many({"_id": {"$in": aids}})
    db.google_calendar.delete_one({"_id": u["_id"]})
    if saved is None:
        db.appt_settings.update_one({"_id": u["_id"]}, {"$unset": {"bookings": ""}})
    else:
        db.appt_settings.update_one({"_id": u["_id"]}, {"$set": {"bookings": saved}})


def iso(hours):
    return (datetime.now(timezone.utc) + timedelta(hours=hours)).replace(microsecond=0).strftime("%Y-%m-%dT%H:%M:%SZ")


def connect(s, provider):
    assert s.post(f"{B}/portal/appointments/bookings/{provider}", json={"confirm": False}).status_code == 422
    r = s.post(f"{B}/portal/appointments/bookings/{provider}", json={"confirm": True})
    assert r.status_code == 200, r.text
    c = r.json()[provider]
    assert c["connected"] and c["url"].endswith(f"/{provider}") and len(c["secret"]) >= 32
    return c


def calcom_post(c, body, secret=None):
    raw = json.dumps(body).encode()
    sig = hmac.new((secret or c["secret"]).encode(), raw, hashlib.sha256).hexdigest()
    return requests.post(c["url"].replace(os.environ["PUBLIC_BASE_URL"].rstrip("/"), SITE), data=raw,
                         headers={"Content-Type": "application/json", "X-Cal-Signature-256": sig})


def calendly_post(c, body, secret=None, t=None):
    raw = json.dumps(body).encode()
    t = str(t or int(time.time()))
    sig = hmac.new((secret or c["secret"]).encode(), f"{t}.".encode() + raw, hashlib.sha256).hexdigest()
    return requests.post(c["url"].replace(os.environ["PUBLIC_BASE_URL"].rstrip("/"), SITE), data=raw,
                         headers={"Content-Type": "application/json", "Calendly-Webhook-Signature": f"t={t},v1={sig}"})


def cal_body(trigger, uid, start, email, reschedule_uid=None):
    p = {"uid": uid, "title": "Cleaning", "startTime": start, "endTime": start.replace("Z", "Z"), "attendees": [{"name": "Lee Park", "email": email}], "location": "Office"}
    if reschedule_uid:
        p["rescheduleUid"] = reschedule_uid
    return {"triggerEvent": trigger, "payload": p}


def appt_by_uid(cid, uid):
    return db.appointments.find_one({"client_id": cid, "booking_uid": uid})


def scheduled(aid):
    return db.appt_sends.count_documents({"appt_id": aid, "status": "Scheduled"})


# JRN-330: status data for the bar, badge and plan
def test_jrn330_list_has_what_the_status_bar_needs(s):
    for n, email in (("a", f"{TAG}-a@example.com"), ("b", f"{TAG}-b@example.com"), ("c", "")):
        r = s.post(f"{B}/portal/appointments", json={"customer_name": f"{TAG} {n}", "customer_email": email, "start": iso(72 + ord(n))})
        assert r.status_code == 201, r.text
    rows = [a for a in s.get(f"{B}/portal/appointments").json() if TAG in a["customer_name"]]
    assert len(rows) == 3
    no_email = [a for a in rows if not a["customer_email"]]
    assert len(no_email) == 1 and not [r for r in no_email[0]["reminders"] if r["status"] == "Scheduled"]
    assert all(any(r["status"] == "Scheduled" and r["due_at"] for r in a["reminders"]) for a in rows if a["customer_email"])
    assert s.get(f"{B}/portal/appointments/settings").json()["timezone"]


# JRN-331: Cal.com created, rescheduled, cancelled
def test_jrn331_calcom_lifecycle(s):
    c = connect(s, "calcom")
    uid, email = f"{TAG}-cal1", f"{TAG}-cal@example.com"
    r = calcom_post(c, cal_body("BOOKING_CREATED", uid, iso(96), email))
    assert r.status_code == 200 and r.json()["action"] == "created", r.text
    a = appt_by_uid(s.cid, uid)
    assert a["customer_email"] == email and a["customer_name"] == "Lee Park" and a["source"] == "calcom" and scheduled(a["_id"]) >= 1
    assert calcom_post(c, cal_body("BOOKING_CREATED", uid, iso(96), email)).json()["action"] in ("updated", "moved")
    assert db.appointments.count_documents({"client_id": s.cid, "booking_uid": uid}) == 1
    new_uid = f"{TAG}-cal2"
    r = calcom_post(c, cal_body("BOOKING_RESCHEDULED", new_uid, iso(120), email, reschedule_uid=uid))
    assert r.json()["action"] == "moved"
    moved = db.appointments.find_one({"_id": a["_id"]})
    assert moved["booking_uid"] == new_uid and abs((moved["start"].replace(tzinfo=timezone.utc) - datetime.now(timezone.utc)).total_seconds() / 3600 - 120) < 1
    assert scheduled(a["_id"]) >= 1
    assert calcom_post(c, cal_body("BOOKING_CANCELLED", new_uid, iso(120), email)).json()["action"] == "cancelled"
    assert db.appointments.find_one({"_id": a["_id"]})["status"] == "Cancelled" and scheduled(a["_id"]) == 0
    assert calcom_post(c, {"triggerEvent": "PING", "payload": {}}).json()["action"] == "ping"


# JRN-332: bad signature
def test_jrn332_bad_signature_rejected(s):
    c = connect(s, "calcom")
    uid = f"{TAG}-bad"
    assert calcom_post(c, cal_body("BOOKING_CREATED", uid, iso(80), f"{TAG}-bad@example.com"), secret="wrong").status_code == 401
    raw = json.dumps(cal_body("BOOKING_CREATED", uid, iso(80), f"{TAG}-bad@example.com")).encode()
    assert requests.post(c["url"].replace(os.environ["PUBLIC_BASE_URL"].rstrip("/"), SITE), data=raw).status_code == 401
    assert requests.post(f"{B}/hooks/bookings/{'x' * 32}/calcom", data=raw).status_code == 404
    k = connect(s, "calendly")
    body = {"event": "invitee.created", "payload": {"uri": f"https://api.calendly.com/x/{uid}", "email": f"{TAG}-bad@example.com", "name": "X",
                                                    "scheduled_event": {"start_time": iso(80), "end_time": iso(81), "name": "Visit"}}}
    assert calendly_post(k, body, secret="wrong").status_code == 401
    assert calendly_post(k, body, t=int(time.time()) - 3600).status_code == 401
    assert appt_by_uid(s.cid, uid) is None and appt_by_uid(s.cid, body["payload"]["uri"]) is None


# JRN-333: same booking via webhook and calendar feed
def test_jrn333_dedupe_webhook_and_feed(s):
    from appointments import apply_events
    c = connect(s, "calcom")
    doc = db.users.find_one({"_id": s.cid})
    start_s = iso(100)
    start = datetime.fromisoformat(start_s.replace("Z", "+00:00"))
    email = f"{TAG}-dup@example.com"
    calcom_post(c, cal_body("BOOKING_CREATED", f"{TAG}-dup", start_s, email))
    ev = {"key": f"{TAG}-ics-1", "title": "Cleaning", "customer_name": "Lee Park", "customer_email": email, "start": start, "duration_min": 30, "location": ""}
    run(apply_events(doc, [ev], "feed"))
    assert db.appointments.count_documents({"client_id": s.cid, "customer_email": email, "status": {"$ne": "Cancelled"}}) == 1
    # Reverse order: the calendar had it first, then the booking webhook adopts it.
    email2 = f"{TAG}-dup2@example.com"
    ev2 = {**ev, "key": f"{TAG}-ics-2", "customer_email": email2, "start": start + timedelta(hours=2)}
    run(apply_events(doc, [ev, ev2], "feed"))
    r = calcom_post(c, cal_body("BOOKING_CREATED", f"{TAG}-dup2", (start + timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M:%SZ"), email2))
    assert r.json()["action"] == "linked"
    assert db.appointments.count_documents({"client_id": s.cid, "customer_email": email2}) == 1
    a = db.appointments.find_one({"client_id": s.cid, "customer_email": email2})
    assert db.appt_sends.count_documents({"appt_id": a["_id"], "status": "Scheduled"}) == scheduled(a["_id"])


# JRN-334: Calendly lifecycle
def test_jrn334_calendly_lifecycle(s):
    k = connect(s, "calendly")
    email = f"{TAG}-cly@example.com"
    inv1 = f"https://api.calendly.com/scheduled_events/E1/invitees/{TAG}1"

    def body(event, uri, start, **extra):
        return {"event": event, "payload": {"uri": uri, "email": email, "name": "Sam Ortiz", "status": "active",
                                             "scheduled_event": {"start_time": start, "end_time": start, "name": "Consult", "location": {"location": "Zoom"}}, **extra}}
    assert calendly_post(k, body("invitee.created", inv1, iso(90))).json()["action"] == "created"
    a = appt_by_uid(s.cid, inv1)
    assert a["source"] == "calendly" and a["customer_name"] == "Sam Ortiz" and scheduled(a["_id"]) >= 1
    inv2 = f"https://api.calendly.com/scheduled_events/E2/invitees/{TAG}2"
    assert calendly_post(k, body("invitee.canceled", inv1, iso(90), rescheduled=True)).json()["action"] == "ignored"
    assert db.appointments.find_one({"_id": a["_id"]})["status"] != "Cancelled"
    assert calendly_post(k, body("invitee.created", inv2, iso(110), old_invitee=inv1)).json()["action"] == "moved"
    assert db.appointments.count_documents({"client_id": s.cid, "customer_email": email}) == 1
    assert calendly_post(k, body("invitee.canceled", inv2, iso(110))).json()["action"] == "cancelled"
    assert db.appointments.find_one({"_id": a["_id"]})["status"] == "Cancelled" and scheduled(a["_id"]) == 0


def test_booking_disconnect_kills_url(s):
    c = connect(s, "calcom")
    s.delete(f"{B}/portal/appointments/bookings/calcom")
    assert calcom_post(c, cal_body("BOOKING_CREATED", f"{TAG}-gone", iso(80), f"{TAG}-g@example.com")).status_code == 404


# JRN-335: the Google button is hidden without credentials, and builds a correct URL with them
def test_jrn335_google_visibility_follows_credentials(s):
    g = s.get(f"{B}/portal/appointments/google").json()
    has = bool(os.environ.get("GOOGLE_CALENDAR_CLIENT_ID", "").strip() and os.environ.get("GOOGLE_CALENDAR_CLIENT_SECRET", "").strip())
    assert g["available"] is has and g["connected"] is False
    r = s.post(f"{B}/portal/appointments/google/start", json={"confirm": True})
    if not has:
        assert r.status_code == 404
    else:
        q = parse_qs(urlparse(r.json()["url"]).query)
        assert q["client_id"] == [os.environ["GOOGLE_CALENDAR_CLIENT_ID"].strip()]
        assert q["scope"] == ["openid https://www.googleapis.com/auth/userinfo.email https://www.googleapis.com/auth/calendar.readonly"]
        assert q["redirect_uri"] == [os.environ["PUBLIC_BASE_URL"].rstrip("/") + "/api/google-calendar/callback"]
        assert os.environ["GOOGLE_CALENDAR_CLIENT_SECRET"].strip() not in r.json()["url"]
        db.google_oauth_states.delete_one({"_id": q["state"][0]})
    assert s.get(f"{B}/portal/appointments/settings").status_code == 200


def test_link_help_embed_url_rejected(s):
    r = s.post(f"{B}/portal/appointments/feed", json={"url": "https://calendar.google.com/calendar/embed?src=design%40mozeid.com&ctz=America%2FChicago", "confirm": True})
    assert r.status_code == 422 and "embed" in r.json()["detail"] and "Secret address in iCal format" in r.json()["detail"]


# JRN-336: Google OAuth with a mocked Google, in process
def test_jrn336_google_oauth_mocked(s, monkeypatch):
    monkeypatch.setenv("GOOGLE_CALENDAR_CLIENT_ID", "test-client.apps.googleusercontent.com")
    monkeypatch.setenv("GOOGLE_CALENDAR_CLIENT_SECRET", "test-secret")
    import google_calendar as gc
    calls = []
    start = (datetime.now(timezone.utc) + timedelta(days=3)).replace(microsecond=0)

    def handler(req: httpx.Request):
        calls.append(str(req.url))
        u = str(req.url)
        if u.startswith(gc.TOKEN_URL):
            form = parse_qs(req.content.decode())
            assert form["client_secret"] == ["test-secret"]
            return httpx.Response(200, json={"access_token": "at-1", "refresh_token": "rt-1", "expires_in": 3600, "scope": f"openid email {gc.SCOPES}"})
        if u.startswith(gc.USERINFO_URL):
            return httpx.Response(200, json={"email": "design@mozeid.com"})
        if "/users/me/calendarList" in u:
            return httpx.Response(200, json={"items": [{"id": "design@mozeid.com", "summary": "Design", "primary": True}, {"id": "team@group.calendar.google.com", "summary": "Team"}]})
        if "/events" in u:
            ev = lambda i, **kw: {"id": f"{TAG}{i}", "status": "confirmed", "summary": f"Visit {TAG}", "start": {"dateTime": (start + timedelta(hours=i)).isoformat()},  # noqa: E731
                                  "end": {"dateTime": (start + timedelta(hours=i, minutes=45)).isoformat()}, **kw}
            return httpx.Response(200, json={"items": [
                ev(1, attendees=[{"email": "design@mozeid.com", "self": True}, {"email": f"{TAG}-g1@example.com", "displayName": "Ana Diaz"}]),
                ev(2, description=f"Customer: {TAG}-g2@example.com"),
                {"id": f"{TAG}allday", "status": "confirmed", "summary": "Holiday", "start": {"date": start.date().isoformat()}, "end": {"date": start.date().isoformat()}},
                ev(3, attendees=[{"email": "design@mozeid.com", "self": True, "responseStatus": "declined"}, {"email": f"{TAG}-g3@example.com"}]),
            ]})
        if u.startswith(gc.REVOKE_URL):
            return httpx.Response(200)
        return httpx.Response(404)
    monkeypatch.setattr(gc, "TRANSPORT", httpx.MockTransport(handler))
    doc = db.users.find_one({"_id": s.cid})
    url = run(gc.start(gc.StartIn(confirm=True), doc))["url"]
    q = parse_qs(urlparse(url).query)
    assert q["scope"] == [gc.SCOPES] and "calendar.readonly" in q["scope"][0] and "calendar.events" not in q["scope"][0].replace("calendar.readonly", "")
    assert q["access_type"] == ["offline"] and q["redirect_uri"] == [gc.redirect_uri()]
    resp = run(gc.callback(state=q["state"][0], code="code-1"))
    assert resp.headers["location"].endswith("google=connected")
    g = db.google_calendar.find_one({"_id": s.cid})
    assert g["email"] == "design@mozeid.com" and g["selected"] == ["design@mozeid.com"] and len(g["calendars"]) == 2
    assert "rt-1" not in g["tokens"] and "at-1" not in g["tokens"] and gc.unseal(g["tokens"])["refresh_token"] == "rt-1"
    assert run(gc.callback(state=q["state"][0], code="code-1")).headers["location"].endswith("google=expired")
    out = run(gc.pick(gc.PickIn(ids=["design@mozeid.com", "not-mine"]), doc))
    assert out["selected"] == ["design@mozeid.com"]
    rows = list(db.appointments.find({"client_id": s.cid, "source": "google"}))
    emails = sorted(a["customer_email"] for a in rows if TAG in a.get("title", ""))
    assert emails == [f"{TAG}-g1@example.com", f"{TAG}-g2@example.com"]
    ana = next(a for a in rows if a["customer_email"] == f"{TAG}-g1@example.com")
    assert ana["customer_name"] == "Ana Diaz" and ana["duration_min"] == 45 and scheduled(ana["_id"]) >= 1
    run(gc.sync_google(doc))
    assert db.appointments.count_documents({"client_id": s.cid, "source": "google", "title": {"$regex": TAG}}) == 2
    out = run(gc.disconnect(doc))
    assert out["connected"] is False and db.google_calendar.find_one({"_id": s.cid}) is None
    assert any(c.startswith(gc.REVOKE_URL) for c in calls)
    for a in db.appointments.find({"client_id": s.cid, "source": "google", "title": {"$regex": TAG}}):
        db.appt_sends.delete_many({"appt_id": a["_id"]})
        db.appointments.delete_one({"_id": a["_id"]})


# Shared: FAQ claims
def test_faq_calendar_claims():
    text = re.sub(r"<script.*?</script>", "", requests.get(f"{SITE}/faq").text, flags=re.S)
    assert "Cal.com and Calendly bookings can also come in directly, on any Calendly plan." in text
    assert "only on its paid plans" not in text
    assert "If your portal shows a Connect Google Calendar button" in text
    assert "We never sign in to your calendar" not in text
    assert "admin.google.com" in text and "\u2014" not in text and "\u2013" not in text
