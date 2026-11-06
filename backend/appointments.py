import csv
import io
import json
import logging
import re
import secrets
import uuid
from datetime import datetime, timezone, timedelta
from typing import List, Optional
from zoneinfo import ZoneInfo

import httpx
import icalendar
import recurring_ical_events
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field

from auth import require_admin
from billing import cap_msg
from business import profile_of, customer_email, PUBLIC_BASE
from core import db, now_iso, EMAIL_RE, undash, current_month
from mailer import send_email, MailError
from quotes import notify, NOINDEX, _spawn
from tool_catalog import BY_SLUG, TRIAL_CAPS, in_trial
from tools import tool_client, llm, model_of, voice_of, voiced_json, SELF_REF

logger = logging.getLogger("fieldwork.appointments")
router = APIRouter(prefix="/api/portal/appointments", tags=["appointments"])
public = APIRouter(prefix="/api/public/appointments", tags=["public"])
test_feeds = APIRouter(prefix="/api/test-feeds", tags=["test"])
appt_client = tool_client("appointment-reminders")

MSG_NOT_FEED = "That link isn't a calendar feed. Use your calendar's private iCal address."
MSG_CONFIRMED = "Thanks, you're confirmed. See you then."
DEFAULT_OFFSETS = [1440, 120]
PLACEHOLDERS = ["customer_name", "date", "time", "location", "business"]
DEFAULT_SUBJECT = "Reminder: your appointment with {business} on {date}"
DEFAULT_BODY = ("Hi {customer_name},\n\nThis is a reminder of your appointment with {business} on {date} at {time}.\n\n"
                "Where: {location}\n\nPlease confirm below, or let us know if you need a different time.\n\nSee you soon,")
HORIZON = timedelta(days=60)
LIVE = ("Scheduled", "Sending")
SENDABLE = ("Scheduled", "Reminded", "Confirmed")
EMAIL_IN = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


# ---------- models ----------
class SettingsIn(BaseModel):
    offsets: List[int] = Field(min_length=1, max_length=3)
    subject: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=3000)
    booking_link: str = Field(default="", max_length=1000)
    keyword: str = Field(default="", max_length=80)


class FeedIn(BaseModel):
    url: str = Field(min_length=1, max_length=2000)
    keyword: str = Field(default="", max_length=80)
    confirm: bool = False


class ApptIn(BaseModel):
    customer_name: str = Field(min_length=1, max_length=160)
    customer_email: str = Field(default="", max_length=254)
    start: str = Field(min_length=10, max_length=40)
    duration_min: int = Field(default=30, ge=5, le=1440)
    location: str = Field(default="", max_length=300)
    notes: str = Field(default="", max_length=2000)
    remind: bool = True


class PlanIn(BaseModel):
    customer_email: str = Field(default="", max_length=254)
    start: str = Field(min_length=10, max_length=40)


class EmailIn(BaseModel):
    customer_email: str = Field(max_length=254)


class CsvIn(BaseModel):
    csv: str = Field(min_length=1, max_length=2_000_000)
    remind: bool = True


class ApptOut(BaseModel):
    id: str
    source: str
    customer_name: str
    customer_email: str
    title: str
    start: str
    start_local: str
    duration_min: int
    location: str
    notes: str
    status: str
    reminders: List[dict] = []
    pause_reason: Optional[str] = None
    last_reply: Optional[dict] = None


# ---------- helpers ----------
def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def aware(d: datetime) -> datetime:
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def tz_of(doc: dict) -> ZoneInfo:
    try:
        return ZoneInfo(profile_of(doc).timezone)
    except Exception:
        return ZoneInfo("America/Chicago")


def local_parts(start: datetime, doc: dict) -> tuple:
    loc = aware(start).astimezone(tz_of(doc))
    return loc.strftime("%A, %B %-d, %Y"), loc.strftime("%-I:%M %p").replace("AM", "a.m.").replace("PM", "p.m.") + f" {loc.tzname()}"


async def settings_of(cid: str) -> dict:
    s = await db.appt_settings.find_one({"_id": cid}) or {}
    return {"offsets": s.get("offsets") or DEFAULT_OFFSETS, "subject": s.get("subject") or DEFAULT_SUBJECT, "body": s.get("body") or DEFAULT_BODY,
            "booking_link": s.get("booking_link", ""), "keyword": s.get("keyword", ""), "feed_url": s.get("feed_url", ""),
            "feed_status": s.get("feed_status", ""), "feed_message": s.get("feed_message", ""), "last_sync": s.get("last_sync"),
            "written": s.get("written", False), "feed_ack": bool(s.get("feed_ack_at"))}


def mask_url(u: str) -> str:
    return re.sub(r"(/[^/?#]{6})[^/?#]{6,}", r"\1…", u) if u else ""


async def appt_out(a: dict, doc: dict) -> ApptOut:
    sends = await db.appt_sends.find({"appt_id": a["_id"]}).sort("offset", -1).to_list(10)
    d, t = local_parts(a["start"], doc)
    rem = [{"offset": s["offset"], "status": s["status"], "due_at": aware(s["due_at"]).isoformat() if s.get("due_at") else None,
            "sent_at": aware(s["sent_at"]).isoformat() if s.get("sent_at") else None, "error": s.get("error")} for s in sends]
    return ApptOut(id=a["_id"], source=a["source"], customer_name=a["customer_name"], customer_email=a.get("customer_email", ""), title=a.get("title", ""),
                   start=aware(a["start"]).isoformat(), start_local=f"{d}, {t}", duration_min=a.get("duration_min", 30), location=a.get("location", ""),
                   notes=a.get("notes", ""), status=a["status"], reminders=rem, pause_reason=a.get("pause_reason"), last_reply=a.get("last_reply"))


async def owned(aid: str, cid: str) -> dict:
    a = await db.appointments.find_one({"_id": aid, "client_id": cid})
    if not a:
        raise HTTPException(404, "Appointment not found")
    return a


async def stop(aid: str, why: str):
    await db.appt_sends.update_many({"appt_id": aid, "status": "Scheduled"}, {"$set": {"status": "Stopped", "error": why}})


async def schedule(a: dict, doc: dict):
    """(Re)build pending reminders. Reminders whose time has passed are skipped; nothing is sent for past appointments."""
    if a.get("pause_reason"):
        return
    await db.appt_sends.delete_many({"appt_id": a["_id"], "status": {"$in": ["Scheduled", "Stopped", "Skipped"]}})
    if a["status"] not in SENDABLE or not a.get("customer_email"):
        return
    st = await settings_of(a["client_id"])
    now = utcnow()
    start = aware(a["start"])
    sent = {s["offset"] for s in await db.appt_sends.find({"appt_id": a["_id"], "status": {"$in": ["Sent", "Sending"]}}).to_list(10)}
    for off in sorted(set(st["offsets"]), reverse=True):
        if off in sent:
            continue
        real = start - timedelta(minutes=off)
        rec = {"_id": uuid.uuid4().hex, "client_id": a["client_id"], "appt_id": a["_id"], "offset": off, "attempts": 0}
        if real <= now or start <= now:
            rec |= {"status": "Skipped", "error": "Already past when scheduled"}
        else:
            due = now + (real - now) / 60 if doc.get("test_timing") else real
            rec |= {"status": "Scheduled", "due_at": due}
        await db.appt_sends.insert_one(rec)


def parse_local(s: str, doc: dict) -> datetime:
    s = s.strip().replace(" ", "T", 1) if "T" not in s else s.strip()
    try:
        d = datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        for fmt in ("%m/%d/%YT%H:%M", "%m/%d/%Y %H:%M", "%d/%m/%YT%H:%M"):
            try:
                d = datetime.strptime(s, fmt)
                break
            except ValueError:
                continue
        else:
            raise HTTPException(422, "Use a start date and time like 2026-11-04 14:30")
    if not d.tzinfo:
        d = d.replace(tzinfo=tz_of(doc))
    return d.astimezone(timezone.utc)


def clean_email(e: str) -> str:
    e = (e or "").strip().lower()
    if e and not EMAIL_RE.match(e):
        raise HTTPException(422, "Enter a valid email address.")
    return e


def when_label(t: datetime, doc: dict) -> str:
    lt = aware(t).astimezone(tz_of(doc))
    return lt.strftime("%A, %B %-d at %-I:%M %p").replace("AM", "a.m.").replace("PM", "p.m.") + f" {lt.tzname() or ''}".rstrip()


def ago(m: int) -> str:
    return f"{m // 1440} day" + ("s" if m // 1440 != 1 else "") if m % 1440 == 0 else f"{m // 60} hour" + ("s" if m // 60 != 1 else "") if m % 60 == 0 else f"{m} minutes"


async def plan_for(doc: dict, start: datetime, email: str) -> dict:
    """Which reminders would go out for this appointment and when, in the business timezone. Writes nothing."""
    st = await settings_of(doc["_id"])
    now = utcnow()
    steps, skipped = [], []
    for off in sorted(set(st["offsets"]), reverse=True):
        real = start - timedelta(minutes=off)
        (skipped if real <= now else steps).append({"label": f"{ago(off)} before", "before": ago(off), "when": None if real <= now else when_label(real, doc)})
    if not email:
        msg = "There's no customer email, so no reminders go out until you add one."
    elif not steps:
        msg = "Every reminder time for this appointment has already passed, so no reminder will go out."
    else:
        first = steps[0]
        msg = f"First reminder goes to {email} on {first['when']} ({first['before']} before)."
    if email and skipped:
        msg += " " + ", ".join(s["before"] for s in skipped) + " reminder" + ("s are" if len(skipped) > 1 else " is") + " already past and will be skipped."
    return {"message": msg, "steps": steps if email else [], "count": len(steps) if email else 0}


async def _insert(doc: dict, source: str, remind: bool = True, **f) -> dict:
    a = {"_id": uuid.uuid4().hex, "client_id": doc["_id"], "source": source, "status": "Scheduled", "token": secrets.token_urlsafe(24),
         "created_at": now_iso(), "title": "", "location": "", "notes": "", "duration_min": 30, **f}
    if not remind:
        a["pause_reason"] = "Saved without reminders"
    await db.appointments.insert_one(a)
    await schedule(a, doc)
    return a


# ---------- ICS feed ----------
def _norm_url(u: str) -> str:
    u = u.strip()
    return "https://" + u[len("webcal://"):] if u.lower().startswith("webcal://") else u


MSG_EMBED = ("That's the embed or public web link, which shows a web page, not your appointments. In Google Calendar use "
             "\"Secret address in iCal format\" (it ends in basic.ics). If you don't see it, your Google Workspace admin has turned it off.")


def wrong_link(u: str) -> bool:
    low = u.lower()
    return "calendar.google.com" in low and ("/embed" in low or "cid=" in low or ("/ical/" not in low and not low.endswith(".ics")))


async def fetch_ics(url: str) -> icalendar.Calendar:
    url = _norm_url(url)
    if not re.match(r"^https?://", url, re.I):
        raise ValueError("not http")
    r = await safe_get(url)
    if r.status_code != 200 or len(r.content) > 5_000_000 or b"BEGIN:VCALENDAR" not in r.content[:2000].upper():
        raise ValueError(f"status {r.status_code}")
    return icalendar.Calendar.from_ical(r.content)


def _addr(v) -> str:
    return str(v).replace("mailto:", "").replace("MAILTO:", "").strip().lower()


def name_from_title(title: str) -> str:
    """'Clean: Lee Park' -> 'Lee Park'; 'Lee Park - clean' -> 'Lee Park'."""
    t = title.split(":", 1)[1] if ":" in title else title
    t = re.split(r"\s[-–—|/]\s|\(", t)[0].strip()
    return t or "Customer"


def _private(host: str) -> bool:
    import ipaddress
    import socket
    try:
        infos = socket.getaddrinfo(host, None)
    except OSError:
        return True
    for info in infos:
        ip = ipaddress.ip_address(info[4][0].split("%")[0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast or ip.is_unspecified:
            return True
    return False


async def _guard(request: httpx.Request):
    import asyncio
    if request.url.scheme not in ("http", "https") or await asyncio.to_thread(_private, request.url.host):
        raise httpx.InvalidURL("Blocked address")


async def safe_get(url: str, timeout: float = 20) -> httpx.Response:
    """Fetch a user-supplied URL. Private, loopback and link-local addresses are refused, including after redirects."""
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=True, max_redirects=5, event_hooks={"request": [_guard]},
                                 headers={"User-Agent": "Fieldwork fetch"}) as hc:
        return await hc.get(url)


def feed_events(cal, own: set, keyword: str) -> List[dict]:
    now = utcnow()
    out = []
    rec_uids = {str(c.get("UID", "")) for c in cal.walk("VEVENT") if c.get("RRULE") is not None or c.get("RDATE") is not None or c.get("RECURRENCE-ID") is not None}
    for ev in recurring_ical_events.of(cal).between(now, now + HORIZON):
        if ev.name != "VEVENT":
            continue
        ds = ev.get("DTSTART")
        if ds is None or not isinstance(ds.dt, datetime):
            continue  # all-day
        if str(ev.get("STATUS", "")).upper() == "CANCELLED":
            continue
        title = str(ev.get("SUMMARY", "") or "")
        if keyword and keyword.lower() not in title.lower():
            continue
        atts = ev.get("ATTENDEE") or []
        atts = atts if isinstance(atts, list) else [atts]
        org = _addr(ev.get("ORGANIZER", "")) if ev.get("ORGANIZER") else ""
        mine = own | ({org} if org else set())
        if any(_addr(a) in own and str(a.params.get("PARTSTAT", "")).upper() == "DECLINED" for a in atts):
            continue
        cust = [a for a in atts if _addr(a) and _addr(a) not in mine]
        if cust and all(str(a.params.get("PARTSTAT", "")).upper() == "DECLINED" for a in cust):
            continue
        email, name = "", ""
        if cust:
            email, name = _addr(cust[0]), str(cust[0].params.get("CN", "") or "")
        else:
            m = [x.lower() for x in EMAIL_IN.findall(str(ev.get("DESCRIPTION", "") or "")) if x.lower() not in mine]
            email = m[0] if m else ""
        start = ds.dt if ds.dt.tzinfo else ds.dt.replace(tzinfo=timezone.utc)
        de = ev.get("DTEND")
        dur = int(((de.dt if de.dt.tzinfo else de.dt.replace(tzinfo=timezone.utc)) - start).total_seconds() // 60) if de is not None and isinstance(de.dt, datetime) else 30
        uid = str(ev.get("UID", "") or title)
        rid = ev.get("RECURRENCE-ID")
        key = f"{uid}|{(rid.dt if rid is not None else start).astimezone(timezone.utc).isoformat()}" if uid in rec_uids else uid
        out.append({"key": key, "title": title, "customer_name": name or name_from_title(title), "customer_email": email if EMAIL_RE.match(email or "") else "",
                    "start": start.astimezone(timezone.utc), "duration_min": max(5, min(dur, 1440)), "location": str(ev.get("LOCATION", "") or "")[:300]})
    return out


async def sync_feed(doc: dict) -> dict:
    st = await settings_of(doc["_id"])
    if not st["feed_url"]:
        raise HTTPException(422, "Add your calendar link first.")
    try:
        cal = await fetch_ics(st["feed_url"])
    except Exception as e:
        logger.info("Feed read failed for %s: %s", doc["_id"], e)
        await db.appt_settings.update_one({"_id": doc["_id"]}, {"$set": {"feed_status": "error", "feed_message": MSG_NOT_FEED, "last_sync": now_iso()}})
        raise HTTPException(422, MSG_NOT_FEED)
    prof = profile_of(doc)
    own = {x.lower() for x in (doc.get("email"), prof.email) if x}
    events = feed_events(cal, own, st["keyword"])
    gone = await apply_events(doc, events, "feed")
    msg = f"Connected, {len(events)} upcoming appointment{'' if len(events) == 1 else 's'} found"
    await db.appt_settings.update_one({"_id": doc["_id"]}, {"$set": {"feed_status": "ok", "feed_message": msg, "last_sync": now_iso(), "found": len(events)}}, upsert=True)
    return {"message": msg, "found": len(events), "cancelled": gone}


BOOKING_SOURCES = ("calcom", "calendly")


async def booking_twin(cid: str, email: str, start: datetime) -> Optional[dict]:
    """The same appointment already created by a booking tool (or by a calendar), matched by customer email and start time."""
    if not email:
        return None
    return await db.appointments.find_one({"client_id": cid, "customer_email": email, "status": {"$ne": "Cancelled"},
                                           "start": {"$gte": start - timedelta(seconds=60), "$lte": start + timedelta(seconds=60)}})


async def apply_events(doc: dict, events: List[dict], source: str) -> int:
    """Upsert calendar events for one source (link feed or Google). Returns how many disappeared and were canceled."""
    seen = set()
    for ev in events:
        seen.add(ev["key"])
        cur = await db.appointments.find_one({"client_id": doc["_id"], "source": source, "key": ev["key"]})
        if not cur:
            twin = await booking_twin(doc["_id"], ev["customer_email"], ev["start"])
            if twin and twin["source"] != source:
                continue  # already here from a booking tool or another calendar; one appointment, one set of reminders
            await _insert(doc, source, **ev)
            continue
        upd = {k: ev[k] for k in ("title", "location", "duration_min")}
        if not cur.get("email_manual"):
            upd["customer_email"] = ev["customer_email"] or cur.get("customer_email", "")
            upd["customer_name"] = ev["customer_name"]
        moved = abs((aware(cur["start"]) - ev["start"]).total_seconds()) >= 60
        if moved:
            upd["start"] = ev["start"]
        if cur["status"] == "Cancelled" and cur.get("cancelled_by") == source:
            upd["status"] = "Scheduled"
        await db.appointments.update_one({"_id": cur["_id"]}, {"$set": upd})
        if moved or "status" in upd or upd.get("customer_email") != cur.get("customer_email"):
            if moved:
                await db.appt_sends.delete_many({"appt_id": cur["_id"], "status": {"$nin": ["Sending"]}})
            await schedule(await db.appointments.find_one({"_id": cur["_id"]}), doc)
    now = utcnow()
    gone = await db.appointments.find({"client_id": doc["_id"], "source": source, "status": {"$ne": "Cancelled"}, "start": {"$gt": now},
                                       "key": {"$nin": list(seen)}, "booking_uid": {"$exists": False}}).to_list(5000)
    for a in gone:
        await db.appointments.update_one({"_id": a["_id"]}, {"$set": {"status": "Cancelled", "cancelled_at": now_iso(), "cancelled_by": source}})
        await stop(a["_id"], "Cancelled")
    return len(gone)


# ---------- portal ----------
@router.get("/settings")
async def get_settings(doc: dict = Depends(appt_client)):
    st = await settings_of(doc["_id"])
    return {**st, "feed_url": mask_url(st["feed_url"]), "connected": bool(st["feed_url"]), "placeholders": PLACEHOLDERS,
            "timezone": profile_of(doc).timezone}


@router.put("/settings")
async def put_settings(body: SettingsIn, doc: dict = Depends(appt_client)):
    offs = sorted({int(o) for o in body.offsets}, reverse=True)
    if any(o < 5 or o > 14 * 1440 for o in offs):
        raise HTTPException(422, "Each reminder must be between 5 minutes and 14 days before the appointment.")
    if body.booking_link and not re.match(r"^https?://", body.booking_link):
        raise HTTPException(422, "The booking link must start with https://")
    await db.appt_settings.update_one({"_id": doc["_id"]}, {"$set": {"offsets": offs, "subject": undash(body.subject), "body": undash(body.body),
                                                                      "booking_link": body.booking_link.strip(), "keyword": body.keyword.strip()}}, upsert=True)
    for a in await db.appointments.find({"client_id": doc["_id"], "status": {"$in": list(SENDABLE)}, "start": {"$gt": utcnow()}}).to_list(5000):
        await schedule(a, doc)
    return await get_settings(doc)


@router.post("/feed")
async def connect_feed(body: FeedIn, doc: dict = Depends(appt_client)):
    url = _norm_url(body.url)
    if wrong_link(url):
        raise HTTPException(422, MSG_EMBED)
    try:
        await fetch_ics(url)
    except Exception:
        raise HTTPException(422, MSG_NOT_FEED)
    await db.appt_settings.update_one({"_id": doc["_id"]}, {"$set": {"feed_url": url, "keyword": body.keyword.strip(),
                                                                      **({"feed_ack_at": now_iso()} if body.confirm else {})}}, upsert=True)
    return await sync_feed(doc)


@router.post("/feed/sync")
async def sync_now(doc: dict = Depends(appt_client)):
    return await sync_feed(doc)


@router.delete("/feed")
async def disconnect_feed(doc: dict = Depends(appt_client)):
    await db.appt_settings.update_one({"_id": doc["_id"]}, {"$set": {"feed_url": "", "feed_status": "", "feed_message": ""}})
    return {"ok": True}


@router.post("/settings/write")
async def write_reminder(doc: dict = Depends(appt_client)):
    prof = profile_of(doc)
    system = ("You write appointment reminder emails for a small business, in its own voice. Short, warm, plain. "
              "Never use em dashes or en dashes. Never mention being an AI. Reply with one JSON object only.")
    prompt = f"""Business: {prof.business_name}
Write one reminder email under 80 words. Use these placeholders exactly: {{customer_name}}, {{date}}, {{time}}, {{location}}, {{business}}.
Do not add any facts, phone numbers, email addresses, links, prices, policies or instructions that are not given here. The Confirm and Reschedule buttons are added for you.
Reply as: {{"subject": "...", "body": "..."}}"""
    try:
        data = await voiced_json(doc, system, prompt, business=prof.business_name)
        subject, body = undash(str(data["subject"]))[:200], undash(str(data["body"]))[:3000]
    except Exception as e:
        logger.warning("Reminder writing failed: %s", e)
        raise HTTPException(503, "We couldn't write your reminder just now. Try again.")
    if SELF_REF.search(subject + body) or "{date}" not in body + subject or "{time}" not in body + subject \
            or re.search(r"@|https?://|www\.|\d{3,}", re.sub(r"\{\w+\}", "", subject + body)):
        raise HTTPException(503, "We couldn't write your reminder just now. Try again.")
    await db.appt_settings.update_one({"_id": doc["_id"]}, {"$set": {"subject": subject, "body": body, "written": True}}, upsert=True)
    return await get_settings(doc)


@router.get("", response_model=List[ApptOut])
async def list_appts(doc: dict = Depends(appt_client)):
    since = utcnow() - timedelta(days=2)
    rows = await db.appointments.find({"client_id": doc["_id"], "start": {"$gte": since}}).sort("start", 1).to_list(1000)
    return [await appt_out(a, doc) for a in rows]


@router.post("/plan")
async def new_plan(body: PlanIn, doc: dict = Depends(appt_client)):
    start = parse_local(body.start, doc)
    if start <= utcnow():
        raise HTTPException(422, "That time has already passed.")
    return await plan_for(doc, start, clean_email(body.customer_email))


@router.post("", response_model=ApptOut, status_code=201)
async def add_appt(body: ApptIn, doc: dict = Depends(appt_client)):
    start = parse_local(body.start, doc)
    if start <= utcnow():
        raise HTTPException(422, "That time has already passed.")
    a = await _insert(doc, "manual", remind=body.remind, customer_name=body.customer_name.strip(), customer_email=clean_email(body.customer_email), start=start,
                      duration_min=body.duration_min, location=body.location.strip(), notes=body.notes.strip())
    return await appt_out(a, doc)


ALIASES = {"customer_name": ["customer_name", "name", "customer", "client", "patient"], "customer_email": ["customer_email", "email", "e-mail", "client_email"],
           "start": ["start", "start_time", "date_time", "datetime", "when", "appointment"], "date": ["date", "day"], "time": ["time"],
           "duration_min": ["duration", "duration_min", "minutes", "length"], "location": ["location", "where", "address"], "notes": ["notes", "note", "details"]}


def _parse_csv(body: CsvIn, doc: dict) -> tuple:
    rows = list(csv.reader(io.StringIO(body.csv.strip().lstrip("\ufeff"))))
    if len(rows) < 2:
        raise HTTPException(422, "The CSV needs a header row and at least one appointment.")
    head = [h.strip().lower().replace(" ", "_") for h in rows[0]]
    col = {k: next((head.index(a) for a in al if a in head), None) for k, al in ALIASES.items()}
    if col["customer_name"] is None or (col["start"] is None and col["date"] is None):
        raise HTTPException(422, "We need at least a name column and a start (or date and time) column.")
    good, reasons = [], []
    for n, r in enumerate(rows[1:], start=2):
        g = lambda k: (r[col[k]].strip() if col[k] is not None and col[k] < len(r) else "")  # noqa: E731
        if not any(x.strip() for x in r):
            continue
        try:
            raw = g("start") or f"{g('date')} {g('time') or '09:00'}"
            start = parse_local(raw, doc)
            if start <= utcnow():
                raise HTTPException(422, "That time has already passed.")
            email = clean_email(g("customer_email"))
            dur = int(float(g("duration_min") or 30))
            if not g("customer_name"):
                raise HTTPException(422, "Missing name")
        except (HTTPException, ValueError) as e:
            reasons.append({"row": n, "reason": e.detail if isinstance(e, HTTPException) else "Couldn't read the duration"})
            continue
        good.append(dict(customer_name=g("customer_name")[:160], customer_email=email, start=start, duration_min=max(5, min(dur, 1440)),
                         location=g("location")[:300], notes=g("notes")[:2000]))
    return good, reasons


def _s(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


@router.post("/import/preview")
async def import_preview(body: CsvIn, doc: dict = Depends(appt_client)):
    good, reasons = _parse_csv(body, doc)
    plans = [await plan_for(doc, f["start"], f["customer_email"]) for f in good]
    with_rem = sum(1 for p in plans if p["count"])
    no_email = sum(1 for f in good if not f["customer_email"])
    sends = [aware(f["start"]) for f, p in zip(good, plans) if p["count"]]
    parts = [f"{_s(len(good), 'appointment')} ready to import", f"{with_rem} will get reminders"]
    if no_email:
        parts.append(f"{no_email} {'has' if no_email == 1 else 'have'} no email, so no reminders until you add one")
    summary = ", ".join(parts) + "." + (f" {_s(len(reasons), 'row')} will be skipped." if reasons else "")
    return {"ready": len(good), "with_reminders": with_rem, "no_email": no_email, "skipped": len(reasons), "reasons": reasons,
            "first": when_label(min(sends), doc) if sends else None, "summary": summary}


@router.post("/import")
async def import_csv(body: CsvIn, doc: dict = Depends(appt_client)):
    good, reasons = _parse_csv(body, doc)
    for f in good:
        await _insert(doc, "csv", remind=body.remind, **f)
    ok = len(good)
    return {"imported": ok, "skipped": len(reasons), "reasons": reasons, "summary": f"Imported {ok}, skipped {len(reasons)}"}


@router.get("/{aid}/plan")
async def resume_plan(aid: str, doc: dict = Depends(appt_client)):
    a = await owned(aid, doc["_id"])
    return await plan_for(doc, aware(a["start"]), a.get("customer_email", ""))


@router.post("/{aid}/resume", response_model=ApptOut)
async def resume_reminders(aid: str, doc: dict = Depends(appt_client)):
    a = await owned(aid, doc["_id"])
    if a["status"] == "Cancelled":
        raise HTTPException(409, "This appointment is canceled.")
    await db.appointments.update_one({"_id": aid}, {"$set": {"pause_reason": None}})
    await schedule({**a, "pause_reason": None}, doc)
    return await appt_out(await owned(aid, doc["_id"]), doc)


@router.patch("/{aid}/email", response_model=ApptOut)
async def set_email(aid: str, body: EmailIn, doc: dict = Depends(appt_client)):
    a = await owned(aid, doc["_id"])
    e = clean_email(body.customer_email)
    if not e:
        raise HTTPException(422, "Enter a valid email address.")
    await db.appointments.update_one({"_id": aid}, {"$set": {"customer_email": e, "email_manual": True}})
    await schedule({**a, "customer_email": e}, doc)
    return await appt_out(await owned(aid, doc["_id"]), doc)


@router.post("/{aid}/cancel", response_model=ApptOut)
async def cancel_appt(aid: str, doc: dict = Depends(appt_client)):
    await owned(aid, doc["_id"])
    await db.appointments.update_one({"_id": aid}, {"$set": {"status": "Cancelled", "cancelled_at": now_iso(), "cancelled_by": "user"}})
    await stop(aid, "Cancelled")
    return await appt_out(await owned(aid, doc["_id"]), doc)


@router.delete("/{aid}", status_code=204)
async def delete_appt(aid: str, doc: dict = Depends(appt_client)):
    await owned(aid, doc["_id"])
    await stop(aid, "Deleted")
    await db.appointments.delete_one({"_id": aid})
    return Response(status_code=204)


# ---------- public confirm / reschedule ----------
async def by_token(token: str) -> dict:
    a = await db.appointments.find_one({"token": token}) if len(token) >= 20 else None
    if not a:
        raise HTTPException(404, "Not found", headers=NOINDEX)
    return a


def _public(a: dict, doc: dict) -> dict:
    prof = profile_of(doc)
    d, t = local_parts(a["start"], doc)
    return {"business": {"name": prof.business_name, "color": prof.brand_color, "logo_url": prof.logo_url, "email": prof.email, "phone": prof.phone},
            "customer_name": a["customer_name"].split(" ")[0], "date": d, "time": t, "location": a.get("location", ""), "status": a["status"]}


async def reschedule_target(a: dict, doc: dict) -> str:
    st = await settings_of(a["client_id"])
    if st["booking_link"]:
        return st["booking_link"]
    prof = profile_of(doc)
    from urllib.parse import quote
    d, t = local_parts(a["start"], doc)
    return f"mailto:{prof.email or doc['email']}?subject={quote(f'Reschedule my appointment on {d}')}"


@public.get("/{token}")
async def public_info(token: str, response: Response):
    a = await by_token(token)
    response.headers.update(NOINDEX)
    return _public(a, await db.users.find_one({"_id": a["client_id"]}))


@public.post("/{token}/confirm")
async def public_confirm(token: str, response: Response):
    a = await by_token(token)
    response.headers.update(NOINDEX)
    doc = await db.users.find_one({"_id": a["client_id"]})
    if a["status"] == "Cancelled" or aware(a["start"]) <= utcnow():
        return {**_public(a, doc), "message": "This appointment is no longer active. Please contact us if you have questions."}
    await db.appointments.update_one({"_id": a["_id"], "status": {"$in": ["Scheduled", "Reminded", "Reschedule requested"]}},
                                     {"$set": {"status": "Confirmed", "confirmed_at": now_iso()}})
    return {**_public(await by_token(token), doc), "message": MSG_CONFIRMED}


@public.post("/{token}/reschedule")
async def public_reschedule(token: str, response: Response):
    a = await by_token(token)
    response.headers.update(NOINDEX)
    doc = await db.users.find_one({"_id": a["client_id"]})
    if a["status"] != "Cancelled":
        res = await db.appointments.update_one({"_id": a["_id"], "status": {"$ne": "Reschedule requested"}},
                                               {"$set": {"status": "Reschedule requested", "reschedule_at": now_iso()}})
        if res.modified_count:
            await stop(a["_id"], "Reschedule requested")
            d, t = local_parts(a["start"], doc)
            _spawn(notify(doc, "appt_reschedule", f"{a['customer_name']} asked to reschedule their appointment on {d} at {t}.",
                          f"/portal/appointments?open={a['_id']}", f"{a['customer_name']} wants to reschedule"))
    return {**_public(await by_token(token), doc), "redirect": await reschedule_target(a, doc),
            "message": "Thanks, we've let them know you need a different time."}


# ---------- sending (shares the follow-up scheduler's pacing and cooldown) ----------
def due_q(now):
    return {"$or": [{"status": "Scheduled", "due_at": {"$lte": now}}, {"status": "Sending", "claimed_at": {"$lte": now - timedelta(minutes=10)}}]}


def render(text: str, vals: dict) -> str:
    return re.sub(r"\{(\w+)\}", lambda m: vals.get(m.group(1), m.group(0)), text)


async def reminders_used(doc: dict) -> int:
    q = {"client_id": doc["_id"], "status": "Sent"}
    if in_trial(doc, "appointment-reminders"):
        q["sent_at"] = {"$gte": datetime.fromisoformat(doc["trial"]["started_at"])}
    else:
        q["month"] = current_month()
    return await db.appt_sends.count_documents(q)


def reminder_cap(doc: dict) -> int:
    if in_trial(doc, "appointment-reminders"):
        return TRIAL_CAPS["appointment-reminders"]["reminders"]
    return BY_SLUG["appointment-reminders"]["limits"]["reminders"]


async def deliver_one(send: dict):
    a = await db.appointments.find_one({"_id": send["appt_id"]})
    doc = await db.users.find_one({"_id": send["client_id"]})
    from tool_catalog import tool_active

    async def halt(why):
        await db.appt_sends.update_one({"_id": send["_id"]}, {"$set": {"status": "Stopped", "error": why}})
    if not a or a["status"] not in SENDABLE or not doc or not tool_active(doc, "appointment-reminders") or doc.get("suspended"):
        return await halt((a or {}).get("status", "Removed"))
    if a.get("pause_reason"):
        return await halt(a["pause_reason"])
    if aware(a["start"]) <= utcnow():
        return await halt("Appointment already started")
    if not a.get("customer_email"):
        return await halt("No customer email")
    if await reminders_used(doc) >= reminder_cap(doc):
        return await halt(cap_msg("appointment-reminders") if in_trial(doc, "appointment-reminders") else "Monthly reminder limit reached")
    st = await settings_of(a["client_id"])
    prof = profile_of(doc)
    d, t = local_parts(a["start"], doc)
    vals = {"customer_name": a["customer_name"].split(" ")[0], "date": d, "time": t, "location": a.get("location") or "our usual address",
            "business": prof.business_name}
    body = st["body"] if a.get("location") else "\n".join(ln for ln in st["body"].split("\n") if "{location}" not in ln)
    paras = [p.strip() for p in render(body, vals).split("\n\n") if p.strip()]
    subject = render(st["subject"], vals)
    link = f"{PUBLIC_BASE}/appt/{a['token']}"
    html, text = customer_email(prof, subject, paras, ("Confirm", f"{link}/confirm") if a["status"] != "Confirmed" else None,
                                ("Can't make it?", "Need to reschedule?", f"{link}/reschedule"))
    attempts = send.get("attempts", 0) + 1
    tag = a.get("reply_tag")
    if not tag:
        tag = secrets.token_hex(8)
        await db.appointments.update_one({"_id": a["_id"]}, {"$set": {"reply_tag": tag}})
    from connect import address
    try:
        # Replies come back through our inbox so later reminders pause; the client gets every reply forwarded.
        mid = await send_email(to=a["customer_email"], subject=subject, html=html, text=text, reply_to=address("remind", tag),
                               from_name=prof.business_name, idempotency_key=f"appt-{send['_id']}-{attempts}")
    except MailError as e:
        if e.retry_at and aware(a["start"]) > e.retry_at:
            await db.appt_sends.update_one({"_id": send["_id"], "claim": send["claim"]}, {"$set": {"status": "Scheduled", "due_at": e.retry_at, "error": str(e)}})
            return
        if e.transient and attempts < 6 and aware(a["start"]) > utcnow() + timedelta(minutes=2):
            await db.appt_sends.update_one({"_id": send["_id"], "claim": send["claim"]}, {"$set": {
                "status": "Scheduled", "due_at": utcnow() + timedelta(minutes=min(2 ** attempts, 15)), "attempts": attempts, "error": "Retrying"}})
            raise
        await db.appt_sends.update_one({"_id": send["_id"], "claim": send["claim"]}, {"$set": {"status": "Failed", "attempts": attempts, "error": str(e)}})
        return
    await db.appt_sends.update_one({"_id": send["_id"], "claim": send["claim"]}, {"$set": {
        "status": "Sent", "sent_at": utcnow(), "message_id": mid, "attempts": attempts, "error": None, "month": current_month()}})
    await db.appointments.update_one({"_id": a["_id"], "status": "Scheduled"}, {"$set": {"status": "Reminded"}})


async def handle_reply(tag: str, m: dict) -> dict:
    """A customer replied to a reminder: pause the rest for that appointment, keep the reply, and forward it to the client."""
    from replies import first_time, reply_of, tell_client
    a = await db.appointments.find_one({"reply_tag": tag})
    if not a:
        return {"action": "ignored", "reason": "unknown reminder"}
    if not await first_time("appt_replies", m["message_id"], appt_id=a["_id"], client_id=a["client_id"]):
        return {"action": "duplicate"}
    reply = reply_of(m)
    await db.appointments.update_one({"_id": a["_id"]}, {"$set": {"last_reply": reply, "pause_reason": "Customer replied"}})
    await stop(a["_id"], "Customer replied")
    doc = await db.users.find_one({"_id": a["client_id"]})
    d, t = local_parts(a["start"], doc)
    who = a["customer_name"]
    await tell_client(doc, reply, kind="appt_reply", who=who, path=f"/portal/appointments?open={a['_id']}", button="Open the appointment",
                      notice=f"{who} replied about their appointment on {d}. Remaining reminders are paused.",
                      intro=f"{who} ({reply['from']}) replied to a reminder for their appointment on {d} at {t}. "
                            "We paused the remaining reminders for this appointment. Reply to this email to answer them directly.")
    return {"action": "appt_reply", "client_id": doc["_id"], "appt_id": a["_id"]}


async def appt_tick(sched):
    import asyncio
    loop = asyncio.get_running_loop()
    if loop.time() < sched.cooldown_until:
        return
    for cid in await db.appt_sends.distinct("client_id", due_q(utcnow())):
        while not sched.stopping:
            await sched.pace()
            claim = uuid.uuid4().hex
            send = await db.appt_sends.find_one_and_update({"client_id": cid, **due_q(utcnow())},
                                                           {"$set": {"status": "Sending", "claimed_at": utcnow(), "claim": claim}},
                                                           sort=[("due_at", 1)], return_document=True)
            if not send:
                break
            try:
                await deliver_one(send)
                sched.busy_streak = 0
            except MailError:
                wait = min(60 * 2 ** sched.busy_streak, 300)
                sched.busy_streak += 1
                sched.cooldown_until = loop.time() + wait
                return
            except Exception:
                logger.exception("Appointment reminder crashed for %s", send["_id"])


async def appt_sync_loop():
    """Re-reads every connected calendar feed every 15 minutes (every minute with admin test timing)."""
    import asyncio
    while True:
        try:
            for st in await db.appt_settings.find({"feed_url": {"$nin": ["", None]}}).to_list(5000):
                doc = await db.users.find_one({"_id": st["_id"]})
                from tool_catalog import tool_active
                if not doc or not tool_active(doc, "appointment-reminders"):
                    continue
                gap = timedelta(minutes=1 if doc.get("test_timing") else 15)
                last = st.get("last_sync")
                if last and datetime.fromisoformat(last) > utcnow() - gap:
                    continue
                try:
                    await sync_feed(doc)
                except HTTPException:
                    pass
            from google_calendar import sync_due
            await sync_due()
        except Exception:
            logger.exception("Calendar sync loop failed")
        await asyncio.sleep(30)


# ---------- test calendar feed (editable fixture for testing sync) ----------
def sample_ics(base: Optional[datetime] = None) -> str:
    b = (base or utcnow()).replace(minute=0, second=0, microsecond=0)
    f = lambda d: d.strftime("%Y%m%dT%H%M%SZ")  # noqa: E731
    d1, d2, d3, d4 = b + timedelta(days=1, hours=3), b + timedelta(days=2, hours=1), b + timedelta(days=3), b + timedelta(days=4, hours=2)
    wk = b + timedelta(days=5)
    return "\r\n".join([
        "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Fieldwork//Test feed//EN",
        "BEGIN:VEVENT", "UID:test-1@fieldwork", f"DTSTART:{f(d1)}", f"DTEND:{f(d1 + timedelta(minutes=45))}", "SUMMARY:Check-up: Sam Rivera",
        "LOCATION:214 Mill Road, Riverside", "ATTENDEE;CN=Sam Rivera;PARTSTAT=ACCEPTED:mailto:delivered+sam@resend.dev", "END:VEVENT",
        "BEGIN:VEVENT", "UID:test-2@fieldwork", f"DTSTART:{f(d2)}", f"DTEND:{f(d2 + timedelta(minutes=30))}", "SUMMARY:Clean: Lee Park",
        "DESCRIPTION:Patient email delivered+lee@resend.dev", "END:VEVENT",
        "BEGIN:VEVENT", "UID:test-3@fieldwork", f"DTSTART:{f(d3)}", f"DTEND:{f(d3 + timedelta(minutes=30))}", "SUMMARY:Consult: walk-in", "END:VEVENT",
        "BEGIN:VEVENT", "UID:test-4@fieldwork", f"DTSTART:{f(d4)}", f"DTEND:{f(d4 + timedelta(minutes=60))}", "SUMMARY:Declined slot",
        "ATTENDEE;CN=Pat Gone;PARTSTAT=DECLINED:mailto:delivered+pat@resend.dev", "END:VEVENT",
        "BEGIN:VEVENT", "UID:test-5@fieldwork", f"DTSTART;VALUE=DATE:{(b + timedelta(days=2)).strftime('%Y%m%d')}", "SUMMARY:Office closed (all day)", "END:VEVENT",
        "BEGIN:VEVENT", "UID:test-6@fieldwork", "DTSTART;TZID=America/New_York:" + wk.astimezone(ZoneInfo("America/New_York")).strftime("%Y%m%dT%H%M%S"),
        "DURATION:PT30M", "RRULE:FREQ=WEEKLY;COUNT=4", "EXDATE;TZID=America/New_York:" + (wk + timedelta(days=7)).astimezone(ZoneInfo("America/New_York")).strftime("%Y%m%dT%H%M%S"),
        "SUMMARY:Weekly ortho: Jo Kim", "ATTENDEE;CN=Jo Kim:mailto:delivered+jo@resend.dev", "END:VEVENT",
        "END:VCALENDAR", ""])


class FixtureIn(BaseModel):
    ics: str = Field(default="", max_length=500_000)


@test_feeds.post("", dependencies=[Depends(require_admin)])
async def create_fixture(body: FixtureIn):
    fid = secrets.token_urlsafe(16)
    await db.test_feeds.insert_one({"_id": fid, "ics": body.ics or sample_ics(), "created_at": now_iso()})
    return {"id": fid, "url": f"{PUBLIC_BASE}/api/test-feeds/{fid}.ics"}


@test_feeds.put("/{fid}", dependencies=[Depends(require_admin)])
async def update_fixture(fid: str, body: FixtureIn):
    res = await db.test_feeds.update_one({"_id": fid}, {"$set": {"ics": body.ics, "updated_at": now_iso()}})
    if not res.matched_count:
        raise HTTPException(404, "Not found")
    return {"id": fid, "url": f"{PUBLIC_BASE}/api/test-feeds/{fid}.ics"}


@test_feeds.get("/{fid}/source", dependencies=[Depends(require_admin)])
async def fixture_source(fid: str):
    f = await db.test_feeds.find_one({"_id": fid})
    if not f:
        raise HTTPException(404, "Not found")
    return {"id": fid, "ics": f["ics"]}


@test_feeds.get("/{fid}.ics")
async def serve_fixture(fid: str):
    f = await db.test_feeds.find_one({"_id": fid})
    if not f:
        raise HTTPException(404, "Not found")
    return Response(content=f["ics"], media_type="text/calendar", headers={**NOINDEX, "Cache-Control": "no-store"})


async def ensure_appt_indexes():
    await db.appointments.create_index([("client_id", 1), ("start", 1)])
    await db.appointments.create_index("token", unique=True)
    await db.appointments.create_index([("client_id", 1), ("source", 1), ("key", 1)])
    await db.appointments.create_index("reply_tag", sparse=True)
    await db.appt_sends.create_index([("status", 1), ("due_at", 1)])
    await db.appt_sends.create_index("appt_id")
