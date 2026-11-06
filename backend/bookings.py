"""Cal.com and Calendly booking webhooks: each client gets a private URL and signing secret. Bookings become appointments with reminders."""
import hashlib
import hmac
import json
import logging
import secrets
import time
from datetime import datetime, timezone
from typing import Literal, Optional

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from appointments import appt_client, _insert, booking_twin, schedule, stop, aware, clean_email, name_from_title
from business import PUBLIC_BASE
from core import db, now_iso

logger = logging.getLogger("fieldwork.bookings")
router = APIRouter(prefix="/api/portal/appointments/bookings", tags=["appointments"])
hooks = APIRouter(prefix="/api/hooks/bookings", tags=["public"])
Provider = Literal["calcom", "calendly"]
LABEL = {"calcom": "Cal.com", "calendly": "Calendly"}
CALENDLY_TOLERANCE = 300


class ConnectIn(BaseModel):
    confirm: bool = False


def hook_url(token: str, provider: str) -> str:
    return f"{PUBLIC_BASE}/api/hooks/bookings/{token}/{provider}"


async def _cfg(cid: str) -> dict:
    return (await db.appt_settings.find_one({"_id": cid}, {"bookings": 1}) or {}).get("bookings") or {}


def _out(cfg: dict) -> dict:
    out = {}
    for p in LABEL:
        c = cfg.get(p) or {}
        out[p] = {"connected": bool(c.get("token")), "url": hook_url(c["token"], p) if c.get("token") else None, "secret": c.get("secret"),
                  "last_event_at": c.get("last_event_at"), "events": c.get("events", 0),
                  "managed": bool(c.get("api_token")), "account_email": c.get("account_email")}
        if c.get("api_token"):
            out[p]["secret"] = None  # Calendly holds the signing key; nothing for the client to copy
    return out


@router.get("")
async def get_bookings(doc: dict = Depends(appt_client)):
    return _out(await _cfg(doc["_id"]))


# ---------- Calendly easy setup: the client pastes a personal access token, we create the webhook ----------
CALENDLY_API = "https://api.calendly.com"
TRANSPORT = None  # tests swap in a mock Calendly
MSG_PLAN = "Calendly says this account's plan can't send bookings to other apps. Your bookings still reach us through your connected calendar."
MSG_SCOPE = "That token can't create webhooks. Generate a new personal access token in Calendly and paste it here."
MSG_BAD = "Calendly didn't accept that token. Check you copied all of it, or generate a new one."


class TokenIn(BaseModel):
    token: str = Field(min_length=20, max_length=4000)
    confirm: bool = False


def _calendly(tok: str) -> httpx.AsyncClient:
    return httpx.AsyncClient(base_url=CALENDLY_API, timeout=20, transport=TRANSPORT, headers={"Authorization": f"Bearer {tok}"})


@router.post("/calendly/token")
async def calendly_token(body: TokenIn, doc: dict = Depends(appt_client)):
    if not body.confirm:
        raise HTTPException(422, "Confirm that reminders go out automatically for new bookings.")
    from google_calendar import seal
    tok = body.token.strip()
    old = (await _cfg(doc["_id"])).get("calendly") or {}
    hook_token, signing = secrets.token_urlsafe(24), secrets.token_hex(24)
    try:
        async with _calendly(tok) as hc:
            me = await hc.get("/users/me")
            if me.status_code in (401, 403):
                raise HTTPException(422, MSG_BAD)
            me.raise_for_status()
            user = me.json()["resource"]
            r = await hc.post("/webhook_subscriptions", json={"url": hook_url(hook_token, "calendly"), "events": ["invitee.created", "invitee.canceled"],
                                                               "organization": user["current_organization"], "user": user["uri"], "scope": "user", "signing_key": signing})
    except httpx.HTTPError as e:
        logger.warning("Calendly connect failed: %s", e)
        raise HTTPException(502, "We couldn't reach Calendly. Try again in a minute.")
    if r.status_code == 403:
        text = r.text.lower()
        raise HTTPException(422, MSG_PLAN if "upgrade" in text or "paid" in text else MSG_SCOPE)
    if r.status_code == 401:
        raise HTTPException(422, MSG_SCOPE)
    if r.status_code not in (200, 201):
        logger.warning("Calendly webhook create returned %s", r.status_code)
        raise HTTPException(502, "Calendly didn't create the connection. Try again in a minute.")
    if old.get("api_token") and old.get("webhook_uri"):
        await _drop_calendly_hook(old)
    await db.appt_settings.update_one({"_id": doc["_id"]}, {"$set": {"bookings.calendly": {
        "token": hook_token, "secret": signing, "ack_at": now_iso(), "events": old.get("events", 0), "api_token": seal({"t": tok}),
        "webhook_uri": r.json()["resource"]["uri"], "account_email": user.get("email", ""), "connected_at": now_iso()}}}, upsert=True)
    return _out(await _cfg(doc["_id"]))


async def _drop_calendly_hook(c: dict) -> bool:
    from google_calendar import unseal
    try:
        tok = unseal(c["api_token"])["t"]
        async with _calendly(tok) as hc:
            r = await hc.delete(c["webhook_uri"].replace(CALENDLY_API, ""))
        return r.status_code in (200, 204, 404)
    except Exception as e:
        logger.info("Calendly webhook delete skipped: %s", e)
        return False


@router.post("/{provider}")
async def connect(provider: Provider, body: ConnectIn, doc: dict = Depends(appt_client)):
    """One-time confirmation: the client agrees reminders go out automatically for new bookings."""
    if not body.confirm:
        raise HTTPException(422, "Confirm that reminders go out automatically for new bookings.")
    cfg = await _cfg(doc["_id"])
    if not (cfg.get(provider) or {}).get("token"):
        await db.appt_settings.update_one({"_id": doc["_id"]}, {"$set": {f"bookings.{provider}": {
            "token": secrets.token_urlsafe(24), "secret": secrets.token_hex(24), "ack_at": now_iso(), "events": 0}}}, upsert=True)
    return _out(await _cfg(doc["_id"]))


@router.delete("/{provider}")
async def disconnect(provider: Provider, doc: dict = Depends(appt_client)):
    c = (await _cfg(doc["_id"])).get(provider) or {}
    removed = await _drop_calendly_hook(c) if c.get("api_token") and c.get("webhook_uri") else None
    await db.appt_settings.update_one({"_id": doc["_id"]}, {"$unset": {f"bookings.{provider}": ""}})
    return {**_out(await _cfg(doc["_id"])), "removed_at_provider": removed}


# ---------- signatures ----------
def calcom_ok(secret: str, raw: bytes, sig: Optional[str]) -> bool:
    want = hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    return bool(sig) and hmac.compare_digest(want, sig.strip().lower())


def calendly_ok(secret: str, raw: bytes, header: Optional[str], now: Optional[float] = None) -> bool:
    try:
        parts = dict(p.split("=", 1) for p in (header or "").split(","))
        t, v1 = parts["t"], parts["v1"]
    except (ValueError, KeyError):
        return False
    if abs((now or time.time()) - int(t)) > CALENDLY_TOLERANCE:
        return False
    want = hmac.new(secret.encode(), f"{t}.".encode() + raw, hashlib.sha256).hexdigest()
    return hmac.compare_digest(want, v1)


# ---------- normalizing ----------
def _dt(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(timezone.utc)


def from_calcom(body: dict) -> Optional[dict]:
    kind = {"BOOKING_CREATED": "created", "BOOKING_RESCHEDULED": "rescheduled", "BOOKING_CANCELLED": "cancelled"}.get(body.get("triggerEvent"))
    p = body.get("payload") or {}
    if not kind or not p.get("uid") or not p.get("startTime"):
        return None
    att = (p.get("attendees") or [{}])[0]
    start, end = _dt(p["startTime"]), _dt(p.get("endTime") or p["startTime"])
    orig = p.get("originalRescheduledBooking") if isinstance(p.get("originalRescheduledBooking"), dict) else {}
    return {"kind": kind, "uid": p["uid"], "old_uid": p.get("rescheduleUid") or p.get("fromReschedule") or orig.get("uid"),
            "name": att.get("name") or "", "email": att.get("email") or "", "title": p.get("title") or "", "start": start,
            "duration": max(5, min(int((end - start).total_seconds() // 60) or 30, 1440)), "location": str(p.get("location") or "")[:300]}


def from_calendly(body: dict) -> Optional[dict]:
    ev = body.get("event")
    p = body.get("payload") or {}
    se = p.get("scheduled_event") or {}
    if ev not in ("invitee.created", "invitee.canceled") or not p.get("uri") or not se.get("start_time"):
        return None
    if ev == "invitee.canceled" and p.get("rescheduled"):
        return {"kind": "ignore"}  # the matching invitee.created moves the appointment
    start, end = _dt(se["start_time"]), _dt(se.get("end_time") or se["start_time"])
    loc = se.get("location") or {}
    return {"kind": "cancelled" if ev == "invitee.canceled" else "rescheduled" if p.get("old_invitee") else "created",
            "uid": p["uri"], "old_uid": p.get("old_invitee"), "name": p.get("name") or "", "email": p.get("email") or "",
            "title": se.get("name") or "", "start": start, "duration": max(5, min(int((end - start).total_seconds() // 60) or 30, 1440)),
            "location": str(loc.get("location") or loc.get("join_url") or "")[:300] if isinstance(loc, dict) else ""}


# ---------- applying ----------
async def apply_booking(doc: dict, provider: str, b: dict) -> dict:
    cid = doc["_id"]
    if b["kind"] == "ignore":
        return {"action": "ignored"}
    uids = [u for u in (b["uid"], b.get("old_uid")) if u]
    cur = await db.appointments.find_one({"client_id": cid, "booking_uid": {"$in": uids}})
    try:
        email = clean_email(b["email"])
    except HTTPException:
        email = ""
    if b["kind"] == "cancelled":
        if cur and cur["status"] != "Cancelled":
            await db.appointments.update_one({"_id": cur["_id"]}, {"$set": {"status": "Cancelled", "cancelled_at": now_iso(), "cancelled_by": provider}})
            await stop(cur["_id"], "Cancelled")
        return {"action": "cancelled" if cur else "ignored", "id": str(cur["_id"]) if cur else None}
    if cur:
        upd = {"booking_uid": b["uid"], "title": b["title"], "duration_min": b["duration"], "location": b["location"]}
        moved = abs((aware(cur["start"]) - b["start"]).total_seconds()) >= 60
        if moved:
            upd["start"] = b["start"]
        if cur["status"] == "Cancelled" and cur.get("cancelled_by") == provider:
            upd["status"] = "Scheduled"
        await db.appointments.update_one({"_id": cur["_id"]}, {"$set": upd})
        if moved or "status" in upd:
            await db.appt_sends.delete_many({"appt_id": cur["_id"], "status": {"$nin": ["Sending", "Sent"]}})
            await schedule(await db.appointments.find_one({"_id": cur["_id"]}), doc)
        return {"action": "moved" if moved else "updated", "id": str(cur["_id"])}
    twin = await booking_twin(cid, email, b["start"])
    if twin:
        # Already synced from the calendar: adopt it so there is one appointment and one set of reminders.
        await db.appointments.update_one({"_id": twin["_id"]}, {"$set": {"booking_uid": b["uid"], "booking_source": provider}})
        return {"action": "linked", "id": str(twin["_id"])}
    a = await _insert(doc, provider, booking_uid=b["uid"], key=b["uid"], title=b["title"], customer_name=(b["name"] or name_from_title(b["title"]))[:160],
                      customer_email=email, start=b["start"], duration_min=b["duration"], location=b["location"])
    return {"action": "created", "id": str(a["_id"])}


@hooks.post("/{token}/{provider}")
async def receive(token: str, provider: Provider, request: Request):
    raw = await request.body()
    st = await db.appt_settings.find_one({f"bookings.{provider}.token": token})
    cfg = ((st or {}).get("bookings") or {}).get(provider) or {}
    if not st or len(token) < 20:
        raise HTTPException(404, "Not found")
    ok = calcom_ok(cfg["secret"], raw, request.headers.get("x-cal-signature-256")) if provider == "calcom" \
        else calendly_ok(cfg["secret"], raw, request.headers.get("calendly-webhook-signature"))
    if not ok:
        logger.info("Booking webhook signature rejected for %s (%s)", st["_id"], provider)
        raise HTTPException(401, "Bad signature")
    try:
        body = json.loads(raw or b"{}")
    except ValueError:
        raise HTTPException(422, "Not JSON")
    if provider == "calcom" and body.get("triggerEvent") == "PING":
        return {"action": "ping"}
    b = from_calcom(body) if provider == "calcom" else from_calendly(body)
    if not b:
        return {"action": "ignored"}
    doc = await db.users.find_one({"_id": st["_id"]})
    from tool_catalog import tool_active
    if not doc or not tool_active(doc, "appointment-reminders"):
        return {"action": "ignored", "reason": "tool not active"}
    res = await apply_booking(doc, provider, b)
    await db.appt_settings.update_one({"_id": st["_id"]}, {"$set": {f"bookings.{provider}.last_event_at": now_iso()}, "$inc": {f"bookings.{provider}.events": 1}})
    return res


async def ensure_booking_indexes():
    await db.appointments.create_index([("client_id", 1), ("booking_uid", 1)], sparse=True)
    await db.appt_settings.create_index("bookings.calcom.token", sparse=True)
    await db.appt_settings.create_index("bookings.calendly.token", sparse=True)
