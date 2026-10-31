import os
import re
import asyncio
import hashlib
import logging
import secrets
from datetime import datetime, timezone, timedelta
from html import escape
from urllib.parse import urlparse

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from auth import hash_password, MSG_SHORT
from core import db, EMAIL_RE, client_ip
from mailer import send_email, MailError

logger = logging.getLogger("fieldwork.reset")
router = APIRouter(prefix="/api/auth", tags=["auth"])

TTL = timedelta(hours=1)
WINDOW = timedelta(minutes=15)
MAX_PER_WINDOW = 5
SUBJECT = "Reset your Fieldwork password"
MSG_SENT = "If an account exists for that email, we've sent a reset link. It expires in 1 hour."
MSG_DONE = "Your password is updated. Sign in with your new password."
MSG_EXPIRED = "This reset link has expired or was already used."
RETRY_DELAYS = (5, 20, 60)
_tasks: set = set()


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def reset_email(name: str, link: str) -> tuple:
    host = urlparse(link).hostname or ""
    hi = f"Hi {escape(name.split()[0])}," if name.strip() else "Hi,"
    html = f"""<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#F3EEE4"><tr><td align="center" style="padding:32px 16px">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:560px;background:#FBF8F2;border:1px solid #141312">
<tr><td style="padding:28px 32px 18px 32px;border-bottom:1px solid #D9D1C2">
<span style="font-family:Georgia,'Times New Roman',serif;font-size:28px;color:#141312;letter-spacing:-0.01em">Fieldwork</span>
<span style="font-family:'Courier New',monospace;font-size:10px;letter-spacing:0.2em;color:#BF3A1D;text-transform:uppercase;padding-left:6px">Ops desk</span>
</td></tr>
<tr><td style="padding:28px 32px 8px 32px;font-family:Georgia,'Times New Roman',serif;color:#141312">
<p style="margin:0 0 6px 0;font-family:'Courier New',monospace;font-size:11px;letter-spacing:0.16em;text-transform:uppercase;color:#BF3A1D">Account</p>
<h1 style="margin:0 0 18px 0;font-weight:400;font-size:30px;line-height:1.15">Reset your password</h1>
<p style="margin:0 0 14px 0;font-size:16px;line-height:1.6">{hi}</p>
<p style="margin:0 0 22px 0;font-size:16px;line-height:1.6">We got a request to reset the password for your Fieldwork account. The button below works once and expires in 1 hour.</p>
<table role="presentation" cellpadding="0" cellspacing="0"><tr><td style="background:#BF3A1D">
<a href="{escape(link, quote=True)}" style="display:inline-block;padding:14px 26px;font-family:Arial,Helvetica,sans-serif;font-size:15px;font-weight:bold;color:#FFFFFF;text-decoration:none">Choose a new password</a>
</td></tr></table>
<p style="margin:22px 0 6px 0;font-family:Arial,Helvetica,sans-serif;font-size:13px;color:#5C564E">Or paste this link into your browser:</p>
<p style="margin:0 0 22px 0;font-family:'Courier New',monospace;font-size:12px;word-break:break-all"><a href="{escape(link, quote=True)}" style="color:#141312">{escape(link)}</a></p>
<p style="margin:0 0 26px 0;padding-top:16px;border-top:1px solid #D9D1C2;font-family:Arial,Helvetica,sans-serif;font-size:13px;line-height:1.55;color:#5C564E">Didn't ask for this? You can ignore this email. Your password stays the same.</p>
</td></tr>
<tr><td style="padding:16px 32px 24px 32px;background:#141312;font-family:'Courier New',monospace;font-size:11px;letter-spacing:0.08em;color:#C9C1B3">Fieldwork &middot; Operations automation for small businesses &middot; {escape(host)}</td></tr>
</table></td></tr></table>"""
    text = (f"{'Hi ' + name.split()[0] + ',' if name.strip() else 'Hi,'}\n\n"
            "We got a request to reset the password for your Fieldwork account. "
            "This link works once and expires in 1 hour:\n\n"
            f"{link}\n\n"
            "Didn't ask for this? You can ignore this email. Your password stays the same.\n\n"
            f"Fieldwork, operations automation for small businesses. {host}\n")
    return html, text


async def deliver(to: str, name: str, link: str, rid=None, retries=RETRY_DELAYS) -> tuple:
    """Returns (message_id, error). The result is stored on the reset record so admins can see it."""
    html, text = reset_email(name, link)
    mid, err = "", ""
    for i, delay in enumerate((0,) + tuple(retries)):
        await asyncio.sleep(delay)
        try:
            mid = await send_email(to=to, subject=SUBJECT, html=html, text=text, priority="auth")
            logger.info("Reset email accepted: %s", mid)
            err = ""
            break
        except MailError as e:
            err = str(e)
            if not e.transient or i == len(retries):
                logger.error("Reset email not sent: %s", e)
                break
            logger.warning("Reset email busy, retrying (%s)", e)
    if rid:
        await db.password_resets.update_one({"_id": rid}, {"$set": {"sent_message_id": mid or None, "send_error": err or None,
                                                                  "send_done_at": datetime.now(timezone.utc)}})
    return mid, err


async def issue_reset(user: dict, source: str = "self") -> tuple:
    """Creates a fresh single-use token (older open ones are retired). Returns (reset record id, link)."""
    now = datetime.now(timezone.utc)
    token = secrets.token_urlsafe(32)
    await db.password_resets.update_many({"user_id": user["_id"], "used_at": None}, {"$set": {"used_at": now, "superseded": True}})
    res = await db.password_resets.insert_one({"token_hash": _hash(token), "user_id": user["_id"], "created_at": now,
                                               "expires_at": now + TTL, "used_at": None, "source": source})
    return res.inserted_id, f"{os.environ['PUBLIC_BASE_URL'].rstrip('/')}/reset-password?token={token}"


class ForgotIn(BaseModel):
    email: str = Field(default="", max_length=254)


class ResetIn(BaseModel):
    token: str = Field(default="", max_length=200)
    password: str = Field(default="", max_length=200)


@router.post("/forgot")
async def forgot(body: ForgotIn, request: Request):
    email = body.email.strip().lower()
    if not EMAIL_RE.match(email):
        raise HTTPException(422, "Enter a valid email address")
    now = datetime.now(timezone.utc)
    ip = client_ip(request)
    since = now - WINDOW
    by_email = await db.reset_requests.count_documents({"email": email, "created_at": {"$gte": since}})
    by_ip = await db.reset_requests.count_documents({"ip": ip, "created_at": {"$gte": since}})
    await db.reset_requests.insert_one({"email": email, "ip": ip, "created_at": now})
    if by_email >= MAX_PER_WINDOW or by_ip >= MAX_PER_WINDOW:
        return {"message": MSG_SENT}
    user = await db.users.find_one({"email": email}, {"_id": 1, "name": 1})
    if user:
        rid, link = await issue_reset(user)
        task = asyncio.create_task(deliver(email, user.get("name") or "", link, rid))
        _tasks.add(task)
        task.add_done_callback(_tasks.discard)
    return {"message": MSG_SENT}


async def _valid(token: str) -> tuple:
    if not token:
        return None, None
    rec = await db.password_resets.find_one({"token_hash": _hash(token), "used_at": None}, {"user_id": 1, "expires_at": 1})
    if not rec:
        return None, None
    exp = rec["expires_at"]
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    return (rec["_id"], rec["user_id"]) if exp > datetime.now(timezone.utc) else (None, None)


@router.get("/reset/check")
async def reset_check(token: str = ""):
    return {"valid": bool((await _valid(token))[0])}


@router.post("/reset")
async def reset(body: ResetIn):
    if len(body.password) < 8:
        raise HTTPException(422, MSG_SHORT)
    rid, uid = await _valid(body.token)
    if not rid:
        raise HTTPException(400, MSG_EXPIRED)
    claimed = await db.password_resets.update_one({"_id": rid, "used_at": None}, {"$set": {"used_at": datetime.now(timezone.utc)}})
    if not claimed.modified_count:
        raise HTTPException(400, MSG_EXPIRED)
    await db.users.update_one({"_id": uid}, {"$set": {"password_hash": hash_password(body.password)},
                                            "$addToSet": {"providers": "password"}, "$inc": {"token_version": 1}})
    user = await db.users.find_one({"_id": uid}, {"email": 1, "role": 1})
    if user:
        await db.login_attempts.delete_many({"identifier": {"$regex": f":{re.escape(user['email'])}$"}})
        if user.get("role") == "admin" and user["email"] == os.environ["OWNER_ADMIN_EMAIL"].lower():
            from seed import disable_test_accounts
            await db.users.update_one({"_id": uid}, {"$set": {"owner_claimed_at": datetime.now(timezone.utc).isoformat()}})
            await disable_test_accounts()
    return {"message": MSG_DONE}


async def ensure_reset_indexes():
    await db.password_resets.create_index("token_hash", unique=True)
    await db.password_resets.create_index("user_id")
    await db.password_resets.create_index("expires_at", expireAfterSeconds=86400)
    await db.reset_requests.create_index("created_at", expireAfterSeconds=int(WINDOW.total_seconds()))
    await db.reset_requests.create_index([("email", 1), ("created_at", 1)])
    await db.reset_requests.create_index([("ip", 1), ("created_at", 1)])
