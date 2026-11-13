import os
import math
import asyncio
import hashlib
import logging
import secrets
from datetime import datetime, timezone, timedelta
from html import escape
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from pymongo.errors import DuplicateKeyError

from auth import require_client, require_admin
from core import db
from mailer import send_email, MailError
from models import User
from tool_catalog import BUILT, TRIAL_DAYS, TRIAL_CAPS, TRIAL_UNITS, trial_running, in_trial
from billing import tool_usage

logger = logging.getLogger("fieldwork.trial")
router = APIRouter(prefix="/api", tags=["trial"])
admin = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(require_admin)])

VERIFY_TTL = timedelta(hours=24)
RESEND_MAX = 5
REMIND_AT = timedelta(days=3)
REMIND_TRIES = 5
LOOP_SECONDS = 30
MSG_CHECK = "Check your inbox to verify your email and start your free trial."
MSG_EXPIRED = "This link has expired. We've sent you a new one."
MSG_ALREADY = "Your email is already verified. Sign in to continue."
MSG_STARTED = "Your email is verified. Your 14-day free trial of every tool has started."
MSG_USED = "Your email is verified. This email address has already had a free trial, so pick a tool to get started."
_tasks: set = set()


def normalise_email(email: str) -> str:
    local, _, domain = email.strip().lower().partition("@")
    local = local.split("+", 1)[0]
    if domain in ("gmail.com", "googlemail.com"):
        local, domain = local.replace(".", ""), "gmail.com"
    return f"{local}@{domain}"


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _now() -> datetime:
    return datetime.now(timezone.utc)


def branded_email(kicker: str, title: str, name: str, paras: List[str], button: Optional[tuple] = None, note: str = "") -> tuple:
    """Same Fieldwork layout as the password reset email. Returns (html, text)."""
    base = os.environ["PUBLIC_BASE_URL"].rstrip("/")
    host = base.split("//")[-1]
    first = name.split()[0] if name.strip() else ""
    hi = f"Hi {first}," if first else "Hi,"
    body = "".join(f'<p style="margin:0 0 14px 0;font-size:16px;line-height:1.6">{escape(p)}</p>' for p in paras)
    btn = ""
    if button:
        label, link = button
        btn = f"""<table role="presentation" cellpadding="0" cellspacing="0" style="margin-top:8px"><tr><td style="background:#BF3A1D">
<a href="{escape(link, quote=True)}" style="display:inline-block;padding:14px 26px;font-family:Arial,Helvetica,sans-serif;font-size:15px;font-weight:bold;color:#FFFFFF;text-decoration:none">{escape(label)}</a>
</td></tr></table>
<p style="margin:22px 0 6px 0;font-family:Arial,Helvetica,sans-serif;font-size:13px;color:#5C564E">Or paste this link into your browser:</p>
<p style="margin:0 0 22px 0;font-family:'Courier New',monospace;font-size:12px;word-break:break-all"><a href="{escape(link, quote=True)}" style="color:#141312">{escape(link)}</a></p>"""
    foot = f'<p style="margin:0 0 26px 0;padding-top:16px;border-top:1px solid #D9D1C2;font-family:Arial,Helvetica,sans-serif;font-size:13px;line-height:1.55;color:#5C564E">{escape(note)}</p>' if note else ""
    html = f"""<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#F3EEE4"><tr><td align="center" style="padding:32px 16px">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:560px;background:#FBF8F2;border:1px solid #141312">
<tr><td style="padding:28px 32px 18px 32px;border-bottom:1px solid #D9D1C2">
<span style="font-family:Georgia,'Times New Roman',serif;font-size:28px;color:#141312;letter-spacing:-0.01em">Fieldwork</span>
<span style="font-family:'Courier New',monospace;font-size:10px;letter-spacing:0.2em;color:#BF3A1D;text-transform:uppercase;padding-left:6px">Ops desk</span>
</td></tr>
<tr><td style="padding:28px 32px 8px 32px;font-family:Georgia,'Times New Roman',serif;color:#141312">
<p style="margin:0 0 6px 0;font-family:'Courier New',monospace;font-size:11px;letter-spacing:0.16em;text-transform:uppercase;color:#BF3A1D">{escape(kicker)}</p>
<h1 style="margin:0 0 18px 0;font-weight:400;font-size:30px;line-height:1.15">{escape(title)}</h1>
<p style="margin:0 0 14px 0;font-size:16px;line-height:1.6">{escape(hi)}</p>
{body}{btn}{foot}
</td></tr>
<tr><td style="padding:16px 32px 24px 32px;background:#141312;font-family:'Courier New',monospace;font-size:11px;letter-spacing:0.08em;color:#C9C1B3">Fieldwork &middot; Operations automation for small businesses &middot; {escape(host)}</td></tr>
</table></td></tr></table>"""
    text = "\n\n".join([hi, *paras] + ([f"{button[0]}: {button[1]}"] if button else []) + ([note] if note else [])
                       + [f"Fieldwork, operations automation for small businesses. {host}"]) + "\n"
    return html, text


async def _deliver(to: str, subject: str, html: str, text: str) -> str:
    for i, delay in enumerate((0, 5, 20, 60)):
        await asyncio.sleep(delay)
        try:
            return await send_email(to=to, subject=subject, html=html, text=text, priority="auth")
        except MailError as e:
            if not e.transient or i == 3:
                logger.error("Trial email not sent (%s): %s", subject, e)
                return ""
    return ""


def _spawn(coro):
    task = asyncio.create_task(coro)
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)


async def send_verification(user: dict):
    token = secrets.token_urlsafe(32)
    now = _now()
    await db.email_verifications.update_many({"user_id": user["_id"], "used_at": None}, {"$set": {"used_at": now, "superseded": True}})
    await db.email_verifications.insert_one({"token_hash": _hash(token), "user_id": user["_id"], "created_at": now,
                                             "expires_at": now + VERIFY_TTL, "used_at": None})
    link = f"{os.environ['PUBLIC_BASE_URL'].rstrip('/')}/verify-email?token={token}"
    html, text = branded_email("Free trial", "Verify your email", user.get("name") or "",
                               ["Confirm this is your email and your 14-day free trial of every Fieldwork tool starts right away. No card needed.",
                                "The button below works once and expires in 24 hours."],
                               ("Verify and start my trial", link), "Didn't sign up? You can ignore this email.")
    _spawn(_deliver(user["email"], "Verify your email to start your Fieldwork trial", html, text))


async def start_trial(user: dict) -> str:
    """One trial per normalised email. Returns the trial status."""
    if (user.get("trial") or {}).get("status") in ("running", "expired", "used"):
        return user["trial"]["status"]
    now = _now()
    try:
        await db.trial_claims.insert_one({"_id": normalise_email(user["email"]), "user_id": user["_id"], "at": now.isoformat()})
    except DuplicateKeyError:
        await db.users.update_one({"_id": user["_id"]}, {"$set": {"trial": {"status": "used"}}})
        return "used"
    await db.users.update_one({"_id": user["_id"]}, {"$set": {"trial": {
        "status": "running", "started_at": now.isoformat(), "ends_at": (now + timedelta(days=TRIAL_DAYS)).isoformat(), "reminded": False}}})
    return "running"


class TokenIn(BaseModel):
    token: str = Field(default="", max_length=200)


async def _under_limit(uid: str) -> bool:
    return await db.verify_requests.count_documents({"user_id": uid, "created_at": {"$gte": _now() - timedelta(hours=1)}}) < RESEND_MAX


async def _auto_resend(user: dict):
    """Old links trigger a fresh one, sharing the 5-an-hour limit with Resend email."""
    if user.get("email_verified") is not False:
        return
    if await _under_limit(user["_id"]):
        await db.verify_requests.insert_one({"user_id": user["_id"], "created_at": _now()})
        await send_verification(user)


@router.post("/auth/verify")
async def verify(body: TokenIn):
    rec = await db.email_verifications.find_one({"token_hash": _hash(body.token)}) if body.token else None
    if not rec:
        raise HTTPException(400, "This link isn't valid. Sign in and use Resend email to get a new one.")
    exp = rec["expires_at"] if rec["expires_at"].tzinfo else rec["expires_at"].replace(tzinfo=timezone.utc)
    user = await db.users.find_one({"_id": rec["user_id"]})
    if not user:
        raise HTTPException(400, "This link isn't valid.")
    if rec.get("used_at") or exp <= _now():
        if user.get("email_verified"):
            raise HTTPException(400, MSG_ALREADY)
        await _auto_resend(user)
        raise HTTPException(400, MSG_EXPIRED)
    claimed = await db.email_verifications.update_one({"_id": rec["_id"], "used_at": None}, {"$set": {"used_at": _now()}})
    if not claimed.modified_count:
        await _auto_resend(user)
        raise HTTPException(400, MSG_EXPIRED)
    await db.users.update_one({"_id": user["_id"]}, {"$set": {"email_verified": True}})
    status = await start_trial(user)
    return {"message": MSG_STARTED if status == "running" else MSG_USED, "trial": status}


@router.post("/auth/verify/resend")
async def resend(user: User = Depends(require_client)):
    doc = await db.users.find_one({"_id": user.id})
    if doc.get("email_verified") is not False:
        raise HTTPException(409, "Your email is already verified")
    if not await _under_limit(user.id):
        raise HTTPException(429, "You've asked for 5 emails in the last hour. Try again later.")
    await db.verify_requests.insert_one({"user_id": user.id, "created_at": _now()})
    await send_verification(doc)
    return {"message": "Sent. Check your inbox."}


class Meter(BaseModel):
    slug: str
    name: str
    used: int
    cap: int
    unit: str


class TrialOut(BaseModel):
    email_verified: Optional[bool] = None
    status: Optional[str] = None
    started_at: Optional[str] = None
    ends_at: Optional[str] = None
    days_left: int = 0
    meters: List[Meter] = []


def days_left(t: dict) -> int:
    if not t.get("ends_at"):
        return 0
    secs = (datetime.fromisoformat(t["ends_at"]) - _now()).total_seconds()
    return max(0, math.ceil(secs / 86400))


async def meters(doc: dict) -> List[Meter]:
    out = []
    for t in BUILT:
        if in_trial(doc, t["slug"]):
            key, unit = TRIAL_UNITS[t["slug"]]
            out.append(Meter(slug=t["slug"], name=t["name"], used=await tool_usage(doc, t["slug"]), cap=TRIAL_CAPS[t["slug"]][key], unit=unit))
    return out


async def trial_state(doc: dict) -> TrialOut:
    t = doc.get("trial") or {}
    status = t.get("status")
    if status == "running" and not trial_running(doc):
        status = "expired"
    return TrialOut(email_verified=doc.get("email_verified"), status=status, started_at=t.get("started_at"), ends_at=t.get("ends_at"),
                    days_left=days_left(t) if status == "running" else 0, meters=await meters(doc))


@router.get("/portal/trial", response_model=TrialOut)
async def get_trial(user: User = Depends(require_client)):
    return await trial_state(await db.users.find_one({"_id": user.id}))


# ---------- admin ----------
async def _client(cid: str) -> dict:
    doc = await db.users.find_one({"_id": cid, "role": "client"})
    if not doc:
        raise HTTPException(404, "Client not found")
    return doc


@admin.post("/clients/{cid}/trial/extend", response_model=TrialOut)
async def extend(cid: str):
    doc = await _client(cid)
    t = doc.get("trial") or {}
    if t.get("status") not in ("running", "expired"):
        raise HTTPException(409, "This client has no trial to extend")
    base = max(datetime.fromisoformat(t["ends_at"]), _now())
    ends = base + timedelta(days=7)
    await db.users.update_one({"_id": cid}, {"$set": {"trial.status": "running", "trial.ends_at": ends.isoformat()}})
    return await trial_state(await db.users.find_one({"_id": cid}))


class EndsIn(BaseModel):
    ends_at: datetime


@admin.post("/clients/{cid}/trial/ends-at", response_model=TrialOut)
async def set_ends(cid: str, body: EndsIn):
    """Test override: move the trial end (to check the reminder and the expiry)."""
    doc = await _client(cid)
    if (doc.get("trial") or {}).get("status") not in ("running", "expired"):
        raise HTTPException(409, "This client has no trial")
    ends = body.ends_at if body.ends_at.tzinfo else body.ends_at.replace(tzinfo=timezone.utc)
    upd = {"trial.ends_at": ends.astimezone(timezone.utc).isoformat(), "trial.status": "running"}
    if ends - _now() > REMIND_AT and not (doc.get("trial") or {}).get("reminder_message_id"):
        upd.update({"trial.reminded": False, "trial.reminder_attempts": 0, "trial.reminder_failed": False, "trial.reminder_retry_at": _now().isoformat()})
    await db.users.update_one({"_id": cid}, {"$set": upd})
    await tick()
    return await trial_state(await db.users.find_one({"_id": cid}))


# ---------- reminder + expiry loop ----------
async def send_reminder(doc: dict):
    used = [m for m in await meters(doc) if m.used]
    lines = [f"{m.name}: {m.used} of {m.cap} {m.unit}" for m in used]
    paras = [f"Your free trial ends in {days_left(doc['trial'])} days."]
    paras += (["Here's what you've used so far:"] + lines) if lines else ["You haven't tried any tools yet. There's still time to set one up on your own business."]
    paras.append("Pick the tools you want to keep and they carry on with everything you've set up. Monthly per tool, and no setup fee since you've already set them up.")
    html, text = branded_email("Free trial", "3 days left on your trial", doc.get("name") or "", paras,
                               ("Choose the tools to keep", f"{os.environ['PUBLIC_BASE_URL'].rstrip('/')}/portal/billing"),
                               "Your settings and data are kept after the trial ends.")
    mid = await _deliver(doc["email"], "3 days left on your Fieldwork trial", html, text)
    if not mid:
        tries = (doc["trial"].get("reminder_attempts") or 0) + 1
        await db.users.update_one({"_id": doc["_id"]}, {"$set": {
            "trial.reminder_attempts": tries, "trial.reminded": tries >= REMIND_TRIES, "trial.reminder_failed": tries >= REMIND_TRIES,
            "trial.reminder_retry_at": (_now() + timedelta(minutes=2 ** tries)).isoformat()}})
        return
    await db.users.update_one({"_id": doc["_id"]}, {"$set": {"trial.reminder_message_id": mid, "trial.reminder_tools": [m.slug for m in used]}})


async def tick():
    now = _now()
    await db.users.update_many({"trial.status": "running", "trial.ends_at": {"$lte": now.isoformat()}}, {"$set": {"trial.status": "expired"}})
    while True:
        doc = await db.users.find_one_and_update(
            {"trial.status": "running", "trial.reminded": False, "trial.ends_at": {"$gt": now.isoformat(), "$lte": (now + REMIND_AT).isoformat()},
             "$or": [{"trial.reminder_retry_at": {"$exists": False}}, {"trial.reminder_retry_at": {"$lte": now.isoformat()}}]},
            {"$set": {"trial.reminded": True, "trial.reminded_at": now.isoformat()}})
        if not doc:
            break
        _spawn(send_reminder(doc))


async def trial_loop():
    while True:
        try:
            await tick()
        except Exception as e:
            logger.warning("Trial loop error: %s", e)
        await asyncio.sleep(LOOP_SECONDS)


async def ensure_trial_indexes():
    await db.email_verifications.create_index("token_hash", unique=True)
    await db.email_verifications.create_index("expires_at", expireAfterSeconds=7 * 86400)
    await db.verify_requests.create_index("created_at", expireAfterSeconds=3600)
    await db.users.create_index("trial.status", sparse=True)
