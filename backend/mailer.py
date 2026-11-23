import os
import re
import ipaddress
import logging
from datetime import datetime, timezone
from html import escape
from html.parser import HTMLParser
from typing import Optional
from urllib.parse import urlparse

import httpx

import core  # noqa: F401  (loads .env)
from core import env, db
from events import count_mail
import smtp_mailer as smtp

logger = logging.getLogger("fieldwork.mailer")

EMAIL_BASE_URL = "https://integrations.emergentagent.com"
EMAIL_KEY = os.environ["EMERGENT_EMAIL_KEY"]
EMAIL_FROM_NAME = os.environ["EMAIL_FROM_NAME"]


class MailError(Exception):
    def __init__(self, reason: str, transient: bool = False, retry_at=None):
        super().__init__(reason)
        self.transient = transient or retry_at is not None
        self.retry_at = retry_at


_SHORTENERS = ("bit.ly", "tinyurl.com", "t.co", "is.gd", "cutt.ly", "goo.gl", "rebrand.ly")
_CRED_ASK = ("reply with your password", "reply with the code", "send your password", "cvv",
             "send us your password", "enter your password below", "confirm your card number",
             "your full card number", "seed phrase", "recovery phrase", "verify your card",
             "social security number", "confirm your bank details")
_HOSTISH = re.compile(r"\b(?:https?://)?((?:[a-z0-9-]+\.)+[a-z]{2,})", re.I)


def _host_ok(host: str) -> bool:
    if not host or "xn--" in host:
        return False
    try:
        ipaddress.ip_address(host)
        return False
    except ValueError:
        pass
    return not any(host == s or host.endswith("." + s) for s in _SHORTENERS)


def _same_site(shown: str, real: str) -> bool:
    return shown == real or real.endswith("." + shown) or shown.endswith("." + real)


class _EmailScan(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags, self.urls, self.anchors = set(), [], []
        self._href, self._text = None, []

    def handle_starttag(self, tag, attrs):
        self.tags.add(tag.lower())
        self.urls += [v for k, v in attrs if k.lower() in ("href", "src") and v]
        if tag.lower() == "a":
            self._href = dict((k.lower(), v) for k, v in attrs).get("href")
            self._text = []

    def handle_data(self, data):
        if self._href is not None:
            self._text.append(data)

    def handle_endtag(self, tag):
        if tag.lower() == "a" and self._href is not None:
            self.anchors.append((self._href, "".join(self._text)))
            self._href, self._text = None, []


def _assert_safe_email(subject: str, html: str) -> None:
    scan = _EmailScan()
    scan.feed(html)
    if scan.tags & {"form", "input", "textarea", "select"}:
        raise ValueError("No forms or input fields in email (G2)")
    body = f"{subject}\n{html}".lower()
    for p in _CRED_ASK:
        if p in body:
            raise ValueError(f"Email asks the recipient for credentials: {p!r} (G2)")
    for url in scan.urls:
        low = url.strip().lower()
        if low.startswith(("mailto:", "tel:", "cid:", "#")):
            continue
        if not low.startswith("https://"):
            raise ValueError(f"Email links/assets must be absolute https: {url!r} (G3)")
        host = urlparse(low).hostname or ""
        if not _host_ok(host) or urlparse(low).username is not None:
            raise ValueError(f"Shortened, numeric-host or credential-bearing URL: {url!r} (G3)")
    for href, text in scan.anchors:
        real = urlparse(href.strip().lower()).hostname or ""
        if not real:
            continue
        for m in _HOSTISH.finditer(text):
            if not _same_site(m.group(1).lower(), real):
                raise ValueError(f"Anchor text {m.group(1)!r} ≠ real link host {real!r} (G3)")


def render_html(body: str, company: str, unsub_url: str) -> str:
    paras = "".join(f'<p style="margin:0 0 14px 0">{escape(p).replace(chr(10), "<br>")}</p>'
                    for p in re.split(r"\n\s*\n", body.strip()) if p.strip())
    return ('<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr><td style="padding:24px;'
            'font-family:Georgia,serif;font-size:16px;line-height:1.55;color:#141312">'
            f'{paras}'
            '<p style="margin:28px 0 0 0;font-family:Arial,sans-serif;font-size:12px;color:#888">'
            f'You are getting this because you contacted {escape(company)}. Sent for {escape(company)} by {escape(EMAIL_FROM_NAME)}. '
            f'<a href="{escape(unsub_url, quote=True)}" style="color:#888">Unsubscribe</a></p>'
            '</td></tr></table>')


async def send_email(**kw) -> str:
    """Returns the provider message id or raises MailError(reason). Records the last send result for the admin email card."""
    now = datetime.now(timezone.utc).isoformat()
    try:
        mid = await _send_email(**kw)
    except MailError as e:
        await db.mailer_state.update_one({"_id": "send"}, {"$set": {"last_error": str(e)[:300], "last_error_at": now, "last_error_to": kw.get("to")}}, upsert=True)
        if not e.transient:
            await count_mail(False)
        raise
    await db.mailer_state.update_one({"_id": "send"}, {"$set": {"last_ok_at": now}}, upsert=True)
    await count_mail(True)
    return mid


CAPTURE_DOMAIN = "capture.fieldwork.test"


def _captured(*addrs) -> bool:
    """Preview-only test stub: mail whose every recipient is on the capture domain is stored, never sent."""
    got = [a for a in addrs if a]
    return env("APP_ENV").strip().lower() != "production" and bool(got) and all(a.lower().endswith("@" + CAPTURE_DOMAIN) for a in got)


async def _capture(*, to, subject, html, text, reply_to, from_name, headers, bcc) -> str:
    import uuid
    local = to.split("@")[0].lower()
    if local.startswith("fail"):
        raise MailError("Email server rejected the send (550): test failure")
    msg = smtp.build_message(to=to, subject=subject, html=html, text=text, reply_to=reply_to, from_name=from_name, headers=headers,
                             frm=env("EMAIL_FROM_ADDRESS") or "hello@fieldworkopsdesk.com")
    mid = msg["Message-ID"].strip("<>")
    await db.mail_capture.insert_one({"_id": uuid.uuid4().hex, "message_id": mid, "to": to, "bcc": bcc, "subject": subject, "text": text, "html": html,
                                      "headers": {k: str(v) for k, v in msg.items()}, "at": datetime.now(timezone.utc)})
    return mid


async def _send_email(*, to: str, subject: str, html: str, reply_to: Optional[str] = None, idempotency_key: Optional[str] = None,
                      text: Optional[str] = None, from_name: Optional[str] = None, priority: Optional[str] = None,
                      headers: Optional[dict] = None, bcc: Optional[str] = None) -> str:
    """from_name shows a client's business name as the sender. Mailer priority: Google Workspace SMTP > direct Resend > managed service."""
    try:
        _assert_safe_email(subject, html)
    except ValueError as e:
        raise MailError(f"Blocked by safety check: {e}")
    name = (from_name or EMAIL_FROM_NAME).replace("<", "").replace(">", "").replace('"', "").strip()[:80] or EMAIL_FROM_NAME
    bcc = bcc if bcc and bcc.lower() != to.lower() else None
    kw = dict(to=to, subject=subject, html=html, reply_to=reply_to, idempotency_key=idempotency_key, text=text, from_name=name)
    hdrs = {k: v for k, v in (headers or {}).items() if k in ("In-Reply-To", "References", "List-Unsubscribe", "List-Unsubscribe-Post") and v}
    threading = bool(hdrs)
    hdrs["X-Fieldwork-Mail"] = "1"  # lets the inbox reader recognise (auto-forwarded) copies of our own mail
    if _captured(to, bcc):
        return await _capture(to=to, subject=subject, html=html, text=text, reply_to=reply_to, from_name=name, headers=hdrs, bcc=bcc)
    kw["bcc"] = bcc
    if smtp.configured() and not smtp.auth_blocked():
        await smtp.reserve(priority or smtp.priority_of(idempotency_key))
        try:
            mid = await smtp.send(**kw, headers=hdrs)
            await smtp.record_ok()
            return mid
        except smtp.SmtpAuthError as e:
            await smtp.record_error(smtp.AUTH_MSG, auth=True)
            logger.error("SMTP login failed, falling back: %s", e)
        except MailError as e:
            await smtp.unreserve()
            await smtp.record_error(str(e))
            raise
    if env("RESEND_API_KEY") and env("EMAIL_FROM_ADDRESS"):
        return await _send_resend(**kw, headers=hdrs)
    if threading:
        logger.info("Managed mailer has no custom headers; sending without threading headers")
    kw.pop("bcc")
    mid = await _send_managed(**kw)
    if bcc:
        try:
            await _send_managed(**{**kw, "to": bcc, "idempotency_key": f"{idempotency_key}-copy" if idempotency_key else None})
        except MailError as e:
            logger.warning("Copy to %s not sent: %s", bcc, e)
    return mid


async def _send_resend(*, to, subject, html, reply_to, idempotency_key, text=None, from_name=EMAIL_FROM_NAME, headers=None, bcc=None) -> str:
    payload = {"from": f"{from_name} <{env('EMAIL_FROM_ADDRESS')}>", "to": [to], "subject": subject, "html": html}
    if bcc:
        payload["bcc"] = [bcc]
    if headers:
        payload["headers"] = headers
    if text:
        payload["text"] = text
    if reply_to:
        payload["reply_to"] = reply_to
    headers = {"Authorization": f"Bearer {env('RESEND_API_KEY')}"}
    if idempotency_key:
        headers["Idempotency-Key"] = idempotency_key[:256]
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(15.0, connect=5.0)) as hc:
            resp = await hc.post("https://api.resend.com/emails", headers=headers, json=payload)
    except Exception as e:
        logger.error("Resend error: %s", type(e).__name__)
        raise MailError(f"Couldn't reach the email service: {type(e).__name__}", transient=True)
    if resp.status_code < 400:
        mid = resp.json().get("id")
        if not mid:
            raise MailError("Email service returned no message id")
        return mid
    status = resp.status_code
    try:
        msg = str(resp.json().get("message") or "")[:200]
    except ValueError:
        msg = resp.text[:200]
    logger.error("Resend send failed: %s %s", status, msg)
    if status == 429 or status >= 500:
        raise MailError(f"Email service busy ({status})", transient=True)
    raise MailError(f"Email service rejected the send ({status}): {msg}")


async def _send_managed(*, to, subject, html, reply_to, idempotency_key, text=None, from_name=EMAIL_FROM_NAME) -> str:
    payload = {"to": [to], "subject": subject, "html": html, "from_name": from_name}
    if text:
        payload["text"] = text
    if reply_to:
        payload["contact_email"] = reply_to
    headers = {"X-Email-Key": EMAIL_KEY}
    if idempotency_key:
        headers["Idempotency-Key"] = idempotency_key
    try:
        async with httpx.AsyncClient(timeout=30) as hc:
            resp = await hc.post(f"{EMAIL_BASE_URL}/api/v1/email/send", headers=headers, json=payload)
        resp.raise_for_status()
        mid = resp.json().get("id")
        if not mid:
            raise MailError("Email service returned no message id")
        return mid
    except httpx.HTTPStatusError as e:
        try:
            data = e.response.json()
        except ValueError:
            data = {}
        code = data.get("code", "")
        if code in ("insufficient_credits", "integration_disabled", "daily_limit_reached"):
            logger.warning("Email paused: %s (%s): %s", code, e.response.status_code, data.get("message", ""))
            raise MailError("Email is temporarily unavailable on the sending account", transient=True)
        status = e.response.status_code
        transient = status == 429 or status >= 500 or "rate limit" in e.response.text.lower()
        logger.error("Email send failed: %s %s", status, e.response.text[:300])
        if transient:
            raise MailError(f"Email service busy ({status})", transient=True)
        raise MailError(f"Email service rejected the send ({e.response.status_code}): {str(data.get('message') or data.get('error') or e.response.text)[:200]}")
    except MailError:
        raise
    except Exception as e:
        logger.error("Email send error: %s", e)
        raise MailError(f"Couldn't reach the email service: {type(e).__name__}", transient=True)
