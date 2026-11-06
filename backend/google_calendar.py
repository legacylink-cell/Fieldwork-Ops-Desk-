"""Connect Google Calendar: read-only OAuth with the owner's own Google Cloud app. Hidden until both credentials are set."""
import base64
import hashlib
import json
import logging
import os
import secrets
from datetime import datetime, timedelta, timezone
from typing import List, Optional
from urllib.parse import urlencode, quote

import httpx
from cryptography.fernet import Fernet, InvalidToken
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field

from appointments import appt_client, apply_events, settings_of, EMAIL_IN, name_from_title, HORIZON
from business import PUBLIC_BASE, profile_of
from core import db, now_iso, EMAIL_RE

logger = logging.getLogger("fieldwork.google_calendar")
router = APIRouter(prefix="/api/portal/appointments/google", tags=["appointments"])
public = APIRouter(prefix="/api/google-calendar", tags=["public"])
AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
REVOKE_URL = "https://oauth2.googleapis.com/revoke"
USERINFO_URL = "https://openidconnect.googleapis.com/v1/userinfo"
API = "https://www.googleapis.com/calendar/v3"
SCOPES = "openid https://www.googleapis.com/auth/userinfo.email https://www.googleapis.com/auth/calendar.readonly"
TRANSPORT: Optional[httpx.AsyncBaseTransport] = None  # tests swap in a mock Google


def creds() -> Optional[tuple]:
    cid, sec = os.environ.get("GOOGLE_CALENDAR_CLIENT_ID", "").strip(), os.environ.get("GOOGLE_CALENDAR_CLIENT_SECRET", "").strip()
    return (cid, sec) if cid and sec else None


def redirect_uri() -> str:
    return f"{PUBLIC_BASE}/api/google-calendar/callback"


def _fernet() -> Fernet:
    key = hashlib.sha256(("fieldwork-google-calendar-tokens:" + os.environ["JWT_SECRET"]).encode()).digest()
    return Fernet(base64.urlsafe_b64encode(key))


def seal(tokens: dict) -> str:
    return _fernet().encrypt(json.dumps(tokens).encode()).decode()


def unseal(blob: str) -> dict:
    return json.loads(_fernet().decrypt(blob.encode()))


def _client() -> httpx.AsyncClient:
    return httpx.AsyncClient(timeout=20, transport=TRANSPORT)


class GoogleError(Exception):
    pass


class GoogleAuthError(GoogleError):
    """Google refused to refresh access: expired, revoked or password change. Only a new sign-in fixes it."""


def _need():
    if not creds():
        raise HTTPException(404, "Google Calendar sign-in isn't available yet.")


async def _token(cid: str) -> str:
    g = await db.google_calendar.find_one({"_id": cid})
    if not g:
        raise GoogleError("Not connected")
    t = unseal(g["tokens"])
    if t.get("access_token") and t.get("expires_at", 0) > datetime.now(timezone.utc).timestamp() + 60:
        return t["access_token"]
    cid_, sec = creds()
    async with _client() as hc:
        r = await hc.post(TOKEN_URL, data={"client_id": cid_, "client_secret": sec, "refresh_token": t.get("refresh_token", ""), "grant_type": "refresh_token"})
    if r.status_code in (400, 401, 403):
        raise GoogleAuthError("Google access was removed or expired. Connect Google Calendar again.")
    if r.status_code != 200:
        raise GoogleError(f"Google sign-in service said {r.status_code}")
    d = r.json()
    t.update(access_token=d["access_token"], expires_at=datetime.now(timezone.utc).timestamp() + int(d.get("expires_in", 3600)))
    await db.google_calendar.update_one({"_id": cid}, {"$set": {"tokens": seal(t)}})
    return t["access_token"]


async def _get(cid: str, path: str, params: Optional[dict] = None) -> dict:
    tok = await _token(cid)
    async with _client() as hc:
        r = await hc.get(f"{API}{path}", params=params or {}, headers={"Authorization": f"Bearer {tok}"})
    if r.status_code != 200:
        raise GoogleError(f"Google Calendar said {r.status_code}")
    return r.json()


async def status_of(cid: str) -> dict:
    g = await db.google_calendar.find_one({"_id": cid}) or {}
    return {"available": bool(creds()), "connected": bool(g.get("tokens")), "email": g.get("email"), "calendars": g.get("calendars", []),
            "selected": g.get("selected", []), "last_sync": g.get("last_sync"), "status": g.get("status", ""), "message": g.get("message", "")}


class StartIn(BaseModel):
    confirm: bool = False


class PickIn(BaseModel):
    ids: List[str] = Field(default_factory=list, max_length=20)


@router.get("")
async def google_status(doc: dict = Depends(appt_client)):
    return await status_of(doc["_id"])


@router.post("/start")
async def start(body: StartIn, doc: dict = Depends(appt_client)):
    _need()
    if not body.confirm:
        raise HTTPException(422, "Confirm that reminders go out automatically for new events.")
    return {"url": await auth_url(doc["_id"], doc.get("email", ""))}


async def auth_url(cid: str, hint: str, same_account: Optional[str] = None) -> str:
    state = secrets.token_urlsafe(24)
    await db.google_oauth_states.insert_one({"_id": state, "client_id": cid, "expires_at": datetime.now(timezone.utc) + timedelta(minutes=10),
                                             **({"same_account": same_account.lower()} if same_account else {})})
    q = {"client_id": creds()[0], "redirect_uri": redirect_uri(), "response_type": "code", "scope": SCOPES, "access_type": "offline",
         "prompt": "consent", "include_granted_scopes": "true", "state": state, "login_hint": hint}
    return f"{AUTH_URL}?{urlencode(q)}"


@public.get("/reconnect/{token}")
async def reconnect(token: str):
    """One click from the reconnect email straight into Google's sign-in for that client. No Fieldwork session is created."""
    _need()
    r = await db.google_reconnect.find_one_and_delete({"_id": token})
    if not r or _aware(r["expires_at"]) < datetime.now(timezone.utc):
        return _back("link-expired")
    g = await db.google_calendar.find_one({"_id": r["client_id"]}) or {}
    return RedirectResponse(await auth_url(r["client_id"], g.get("email", ""), same_account=g.get("email")), status_code=302)


def _aware(t: datetime) -> datetime:
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def _back(result: str) -> RedirectResponse:
    return RedirectResponse(f"{PUBLIC_BASE}/portal/appointments?google={result}", status_code=302)


@public.get("/callback")
async def callback(state: str = "", code: str = "", error: str = ""):
    _need()
    st = await db.google_oauth_states.find_one_and_delete({"_id": state}) if state else None
    if not st or _aware(st["expires_at"]) < datetime.now(timezone.utc):
        return _back("expired")
    if error or not code:
        return _back("cancelled")
    cid_, sec = creds()
    async with _client() as hc:
        r = await hc.post(TOKEN_URL, data={"code": code, "client_id": cid_, "client_secret": sec, "redirect_uri": redirect_uri(), "grant_type": "authorization_code"})
        if r.status_code != 200:
            logger.warning("Google token exchange failed: %s", r.status_code)
            return _back("error")
        d = r.json()
        if "calendar.readonly" not in d.get("scope", ""):
            return _back("noscope")
        u = await hc.get(USERINFO_URL, headers={"Authorization": f"Bearer {d['access_token']}"})
    email = (u.json().get("email") if u.status_code == 200 else "") or ""
    if st.get("same_account") and email.lower() != st["same_account"]:
        # A reconnect link only reconnects the same Google account; a different one has to use the portal button while signed in.
        return _back("wrong-account")
    tokens = {"access_token": d["access_token"], "refresh_token": d.get("refresh_token", ""),
              "expires_at": datetime.now(timezone.utc).timestamp() + int(d.get("expires_in", 3600))}
    prev = (await db.google_calendar.find_one({"_id": st["client_id"]}, {"selected": 1}) or {}).get("selected") or []
    await db.google_calendar.update_one({"_id": st["client_id"]}, {"$set": {"tokens": seal(tokens), "email": email.lower(), "connected_at": now_iso(),
                                                                            "status": "ok", "message": "", "ack_at": now_iso()},
                                                                   "$unset": {"reconnect_since": "", "reconnect_emails": "", "reconnect_emailed_at": ""}}, upsert=True)
    await db.google_reconnect.delete_many({"client_id": st["client_id"]})
    try:
        cals = (await _get(st["client_id"], "/users/me/calendarList", {"minAccessRole": "reader"})).get("items", [])
        listed = [{"id": c["id"], "summary": c.get("summaryOverride") or c.get("summary") or c["id"], "primary": bool(c.get("primary"))} for c in cals]
        keep = [i for i in prev if i in {c["id"] for c in listed}]
        await db.google_calendar.update_one({"_id": st["client_id"]}, {"$set": {"calendars": listed,
                                                                                "selected": keep or [c["id"] for c in listed if c["primary"]][:1]}})
    except GoogleError as e:
        logger.warning("Google calendar list failed: %s", e)
    return _back("connected")


@router.put("/calendars")
async def pick(body: PickIn, doc: dict = Depends(appt_client)):
    _need()
    g = await db.google_calendar.find_one({"_id": doc["_id"]})
    if not g:
        raise HTTPException(409, "Connect Google Calendar first.")
    known = {c["id"] for c in g.get("calendars", [])}
    await db.google_calendar.update_one({"_id": doc["_id"]}, {"$set": {"selected": [i for i in body.ids if i in known]}})
    await sync_google(doc)
    return await status_of(doc["_id"])


@router.post("/sync")
async def sync_now(doc: dict = Depends(appt_client)):
    _need()
    return {**await sync_google(doc), **await status_of(doc["_id"])}


@router.delete("")
async def disconnect(doc: dict = Depends(appt_client)):
    g = await db.google_calendar.find_one({"_id": doc["_id"]})
    if g and g.get("tokens"):
        try:
            t = unseal(g["tokens"])
            async with _client() as hc:
                await hc.post(REVOKE_URL, data={"token": t.get("refresh_token") or t.get("access_token", "")})
        except (InvalidToken, httpx.HTTPError) as e:
            logger.info("Google revoke skipped: %s", e)
    await db.google_calendar.delete_one({"_id": doc["_id"]})
    return await status_of(doc["_id"])


def _ev(cal_id: str, e: dict, own: set, keyword: str) -> Optional[dict]:
    """Same rules as the link sync: guests first, then the description; all-day, canceled and declined events skipped."""
    s, en = e.get("start") or {}, e.get("end") or {}
    if "dateTime" not in s or e.get("status") == "cancelled":
        return None
    title = e.get("summary") or ""
    if keyword and keyword.lower() not in title.lower():
        return None
    atts = e.get("attendees") or []
    if any(a.get("self") and a.get("responseStatus") == "declined" for a in atts):
        return None
    org = ((e.get("organizer") or {}).get("email") or "").lower()
    cust = [a for a in atts if a.get("email") and not a.get("self") and not a.get("resource") and a["email"].lower() not in own | {org}]
    if cust and all(a.get("responseStatus") == "declined" for a in cust):
        return None
    if cust:
        email, name = cust[0]["email"].lower(), cust[0].get("displayName") or ""
    else:
        m = [x.lower() for x in EMAIL_IN.findall(e.get("description") or "") if x.lower() not in own | {org}]
        email, name = (m[0] if m else ""), ""
    start = datetime.fromisoformat(s["dateTime"].replace("Z", "+00:00")).astimezone(timezone.utc)
    end = datetime.fromisoformat(en["dateTime"].replace("Z", "+00:00")).astimezone(timezone.utc) if "dateTime" in en else start + timedelta(minutes=30)
    return {"key": f"{cal_id}|{e['id']}", "title": title, "customer_name": name or name_from_title(title), "customer_email": email if EMAIL_RE.match(email) else "",
            "start": start, "duration_min": max(5, min(int((end - start).total_seconds() // 60), 1440)), "location": (e.get("location") or "")[:300]}


async def sync_google(doc: dict) -> dict:
    g = await db.google_calendar.find_one({"_id": doc["_id"]})
    if not g or not creds():
        return {"found": 0}
    st = await settings_of(doc["_id"])
    own = {x.lower() for x in (doc.get("email"), profile_of(doc).email, g.get("email")) if x}
    now = datetime.now(timezone.utc)
    events = []
    try:
        for cal in g.get("selected", []):
            page = None
            while True:
                q = {"timeMin": now.isoformat(), "timeMax": (now + HORIZON).isoformat(), "singleEvents": "true", "orderBy": "startTime", "maxResults": 250}
                if page:
                    q["pageToken"] = page
                d = await _get(doc["_id"], f"/calendars/{quote(cal, safe='')}/events", q)
                events += [x for x in (_ev(cal, e, own, st["keyword"]) for e in d.get("items", [])) if x]
                page = d.get("nextPageToken")
                if not page:
                    break
    except GoogleAuthError:
        await needs_reconnect(doc, g)
        return {"found": 0, "error": RECONNECT_MSG}
    except GoogleError as e:
        await db.google_calendar.update_one({"_id": doc["_id"]}, {"$set": {"status": "error", "message": str(e), "last_sync": now_iso()}})
        return {"found": 0, "error": str(e)}
    gone = await apply_events(doc, events, "google")
    msg = f"Connected, {len(events)} upcoming appointment{'' if len(events) == 1 else 's'} found"
    await db.google_calendar.update_one({"_id": doc["_id"]}, {"$set": {"status": "ok", "message": msg, "last_sync": now_iso()}})
    return {"found": len(events), "cancelled": gone}


RECONNECT_MSG = ("Needs reconnecting: Google stopped letting us read your calendar. Appointments we already have keep their reminders; "
                 "new events won't come in until you reconnect.")
REMIND_AFTER = timedelta(days=3)


async def needs_reconnect(doc: dict, g: dict):
    """Mark the connection, then email the client once, plus at most one reminder after 3 days."""
    now = datetime.now(timezone.utc)
    await db.google_calendar.update_one({"_id": doc["_id"]}, {"$set": {"status": "reconnect", "message": RECONNECT_MSG, "last_sync": now_iso(),
                                                                       "reconnect_since": g.get("reconnect_since") or now_iso()}})
    sent, last = g.get("reconnect_emails", 0), g.get("reconnect_emailed_at")
    if sent >= 2 or (sent == 1 and last and datetime.fromisoformat(last) > now - REMIND_AFTER):
        return
    claim = await db.google_calendar.update_one({"_id": doc["_id"], "reconnect_emails": {"$in": [sent, None]} if sent == 0 else sent},
                                                {"$set": {"reconnect_emails": sent + 1, "reconnect_emailed_at": now_iso()}})
    if not claim.modified_count:
        return  # another sync run already sent this one
    token = secrets.token_urlsafe(24)
    await db.google_reconnect.insert_one({"_id": token, "client_id": doc["_id"], "expires_at": now + timedelta(days=7)})
    from trial import branded_email
    from mailer import send_email, MailError
    paras = [f"Google stopped letting Fieldwork read {g.get('email') or 'your Google Calendar'}. This usually happens after a password change, "
             "when access is removed in your Google account, or when Google's access expires.",
             "Reminders for appointments we already have keep sending as normal. New events you add in Google Calendar won't reach us, "
             "and won't get reminders, until you reconnect.",
             "Reconnecting takes one click and a Google sign-in. Your calendar choices stay the same."]
    html, text = branded_email("Appointment Reminders", "Reconnect Google Calendar" if sent == 0 else "Reminder: reconnect Google Calendar",
                               doc.get("name") or "", paras, ("Reconnect Google Calendar", f"{PUBLIC_BASE}/api/google-calendar/reconnect/{token}"))
    try:
        await send_email(to=doc["email"], subject="Reconnect Google Calendar to keep new appointments coming in", html=html, text=text)
    except MailError as e:
        logger.warning("Reconnect email not sent: %s", e)


async def sync_due():
    if not creds():
        return
    from tool_catalog import tool_active
    for g in await db.google_calendar.find({"tokens": {"$exists": True}}, {"_id": 1, "last_sync": 1}).to_list(5000):
        doc = await db.users.find_one({"_id": g["_id"]})
        if not doc or not tool_active(doc, "appointment-reminders"):
            continue
        gap = timedelta(minutes=1 if doc.get("test_timing") else 15)
        if g.get("last_sync") and datetime.fromisoformat(g["last_sync"]) > datetime.now(timezone.utc) - gap:
            continue
        await sync_google(doc)


async def ensure_google_indexes():
    await db.google_oauth_states.create_index("expires_at", expireAfterSeconds=0)
    await db.google_reconnect.create_index("expires_at", expireAfterSeconds=0)
    await db.google_reconnect.create_index("client_id")
