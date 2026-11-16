"""Google Workspace SMTP sending (STARTTLS 587) with a daily cap, priority reservation and admin status."""
import logging
import uuid
from datetime import datetime, timezone, timedelta
from email.message import EmailMessage
from email.utils import formataddr, formatdate

import aiosmtplib

from core import db, env

logger = logging.getLogger("fieldwork.smtp")
DAILY_CAP = 1800      # normal sends stop here (Google's limit is about 2,000/day)
HARD_CAP = 1950       # auth/security emails may use the headroom up to here
BULK_CAP = 1700       # follow-ups, reports and other bulk mail stop first
WARN_AT = int(DAILY_CAP * 0.8)
AUTH_MSG = "Email login failed. Check the app password."
AUTH_BLOCK = timedelta(minutes=15)
CAPS = {"auth": HARD_CAP, "reminder": DAILY_CAP, "bulk": BULK_CAP}
_state = {"auth_failed_at": None}


class SmtpAuthError(Exception):
    pass


def configured() -> bool:
    return all(env(k) for k in ("SMTP_HOST", "SMTP_PORT", "SMTP_USER", "SMTP_PASSWORD", "EMAIL_FROM_ADDRESS"))


def auth_blocked() -> bool:
    t = _state["auth_failed_at"]
    return bool(t and datetime.now(timezone.utc) - t < AUTH_BLOCK)


def active_mailer() -> str:
    if configured() and not auth_blocked():
        return "SMTP"
    if env("RESEND_API_KEY") and env("EMAIL_FROM_ADDRESS"):
        return "Resend"
    return "Managed"


def priority_of(key) -> str:
    k = (key or "").lower()
    if k.startswith(("auth", "verify", "reset", "trial-verify")):
        return "auth"
    if k.startswith(("inv-", "appt-", "triage-alert", "quote-", "onb-")):
        return "reminder"
    return "bulk"


def today() -> str:
    return datetime.now(timezone.utc).date().isoformat()


def tomorrow_start() -> datetime:
    d = datetime.now(timezone.utc).date() + timedelta(days=1)
    return datetime(d.year, d.month, d.day, 0, 5, tzinfo=timezone.utc)


async def reserve(priority: str):
    """Atomically take one slot for today, or raise MailError(retry_at=tomorrow) so schedulers queue the send for the next day."""
    from mailer import MailError
    cap = CAPS.get(priority, BULK_CAP)
    day = today()
    await db.mail_daily.update_one({"_id": day}, {"$setOnInsert": {"count": 0}}, upsert=True)
    res = await db.mail_daily.find_one_and_update({"_id": day, "count": {"$lt": cap}}, {"$inc": {"count": 1, f"by.{priority}": 1}})
    if not res:
        await db.mail_daily.update_one({"_id": day}, {"$inc": {f"deferred.{priority}": 1}})
        raise MailError(f"Daily sending limit reached ({cap}); queued for tomorrow", retry_at=tomorrow_start())


async def unreserve():
    await db.mail_daily.update_one({"_id": today(), "count": {"$gt": 0}}, {"$inc": {"count": -1}})


async def record_ok():
    await db.mailer_state.update_one({"_id": "smtp"}, {"$set": {"last_ok_at": datetime.now(timezone.utc).isoformat()}}, upsert=True)


async def record_error(msg: str, auth: bool = False):
    if auth:
        _state["auth_failed_at"] = datetime.now(timezone.utc)
        await unreserve()
    await db.mailer_state.update_one({"_id": "smtp"}, {"$set": {"last_error": msg, "last_error_at": datetime.now(timezone.utc).isoformat(),
                                                               **({"auth_failed": True} if auth else {})}}, upsert=True)


async def status() -> dict:
    d = await db.mail_daily.find_one({"_id": today()}) or {"count": 0}
    st = await db.mailer_state.find_one({"_id": "smtp"}) or {}
    return {"active": active_mailer(), "smtp_configured": configured(), "today": d.get("count", 0), "cap": DAILY_CAP, "hard_cap": HARD_CAP,
            "warn": d.get("count", 0) >= WARN_AT, "deferred": d.get("deferred", {}), "by_priority": d.get("by", {}),
            "last_error": st.get("last_error"), "last_error_at": st.get("last_error_at"), "auth_failed": auth_blocked(),
            "from_address": env("EMAIL_FROM_ADDRESS")}


def build_message(*, to, subject, html, text, reply_to, from_name, headers=None, frm=None) -> EmailMessage:
    frm = frm or env("EMAIL_FROM_ADDRESS")
    m = EmailMessage()
    m["From"] = formataddr((from_name, frm))
    m["To"] = to
    m["Subject"] = subject
    m["Date"] = formatdate(localtime=False)
    m["Message-ID"] = f"<{uuid.uuid4().hex}@{frm.split('@')[1]}>"
    if reply_to:
        m["Reply-To"] = reply_to
    for k, v in (headers or {}).items():
        m[k] = v
    m.set_content(text or "This message needs an HTML-capable email reader.")
    m.add_alternative(html, subtype="html")
    return m


async def send(*, to, subject, html, reply_to, idempotency_key, text=None, from_name="Fieldwork", headers=None, bcc=None) -> str:
    from mailer import MailError
    msg = build_message(to=to, subject=subject, html=html, text=text, reply_to=reply_to, from_name=from_name, headers=headers)
    if idempotency_key:
        dup = await db.smtp_sent.find_one({"_id": idempotency_key[:200]})
        if dup:
            return dup["message_id"]
    try:
        await aiosmtplib.send(msg, recipients=[to] + ([bcc] if bcc else []), hostname=env("SMTP_HOST"), port=int(env("SMTP_PORT")), start_tls=True,
                              username=env("SMTP_USER"), password=env("SMTP_PASSWORD"), timeout=30)
    except aiosmtplib.SMTPAuthenticationError as e:
        raise SmtpAuthError(str(e))
    except aiosmtplib.SMTPResponseException as e:
        code = int(getattr(e, "code", 0) or 0)
        logger.error("SMTP send failed: %s %s", code, str(e)[:200])
        if 400 <= code < 500:
            raise MailError(f"Email server busy ({code})", transient=True)
        raise MailError(f"Email server rejected the send ({code}): {getattr(e, 'message', str(e))[:200]}")
    except (aiosmtplib.SMTPException, OSError, TimeoutError) as e:
        logger.error("SMTP connection error: %s", type(e).__name__)
        raise MailError(f"Couldn't reach the email server: {type(e).__name__}", transient=True)
    mid = msg["Message-ID"].strip("<>")
    if idempotency_key:
        await db.smtp_sent.insert_one({"_id": idempotency_key[:200], "message_id": mid, "at": datetime.now(timezone.utc)})
    return mid


async def ensure_smtp_indexes():
    await db.smtp_sent.create_index("at", expireAfterSeconds=7 * 86400)
    await db.mail_capture.create_index("at", expireAfterSeconds=86400)
