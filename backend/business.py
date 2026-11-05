import io
import re
import time
import uuid
from typing import Optional, Literal

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Response
from PIL import Image
from pydantic import BaseModel, Field, field_validator

from auth import require_client
from core import db, now_iso
from models import User
from storage import put_object, get_object

router = APIRouter(prefix="/api/portal/business", tags=["business"])
public = APIRouter(prefix="/api/public", tags=["public"])

MSG_LOGO = "Use a PNG, JPG, SVG or WebP under 5 MB."
MAX_LOGO = 5 * 1024 * 1024
TYPES = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "webp": "image/webp", "svg": "image/svg+xml"}
CURRENCIES = {"USD": "$", "CAD": "$", "AUD": "$", "NZD": "$", "EUR": "€", "GBP": "£"}
PUBLIC_BASE = __import__("os").environ["PUBLIC_BASE_URL"].rstrip("/")
_logo_cache: dict = {}


class ProfileIn(BaseModel):
    business_name: str = Field(default="", max_length=160)
    brand_color: str = Field(default="#BF3A1D", pattern=r"^#[0-9A-Fa-f]{6}$")
    address: str = Field(default="", max_length=400)
    phone: str = Field(default="", max_length=60)
    email: str = Field(default="", max_length=254)
    currency: Literal["USD", "CAD", "AUD", "NZD", "EUR", "GBP"] = "USD"
    tax_rate: float = Field(default=0, ge=0, le=50)
    payment_terms: str = Field(default="", max_length=1500)
    quote_validity_days: int = Field(default=30, ge=1, le=365)
    timezone: str = Field(default="America/Chicago", max_length=64)

    @field_validator("timezone")
    @classmethod
    def _tz(cls, v):
        from zoneinfo import available_timezones
        if v not in available_timezones():
            raise ValueError("Choose a timezone from the list")
        return v


class ProfileOut(ProfileIn):
    logo_url: Optional[str] = None
    logo_width: Optional[int] = None
    logo_height: Optional[int] = None


def profile_of(doc: dict) -> ProfileOut:
    b = dict(doc.get("business") or {})
    b.setdefault("business_name", doc.get("company") or doc.get("name") or "")
    b.setdefault("email", doc.get("email") or "")
    logo = doc.get("logo") or {}
    return ProfileOut(**b, logo_url=f"{PUBLIC_BASE}/api/public/logo/{logo['id']}" if logo.get("id") else None,
                      logo_width=logo.get("width"), logo_height=logo.get("height"))


def money(v, currency: str) -> str:
    return f"{'-' if v < 0 else ''}{CURRENCIES.get(currency, '$')}{abs(v):,.2f}"


@router.get("", response_model=ProfileOut)
async def get_profile(user: User = Depends(require_client)):
    return profile_of(await db.users.find_one({"_id": user.id}))


@router.put("", response_model=ProfileOut)
async def put_profile(body: ProfileIn, user: User = Depends(require_client)):
    await db.users.update_one({"_id": user.id}, {"$set": {"business": body.model_dump(), "business_updated_at": now_iso()}})
    return profile_of(await db.users.find_one({"_id": user.id}))


def _check_svg(data: bytes):
    s = data[:200000].decode("utf-8", "ignore").lower()
    if "<svg" not in s or re.search(r"<script|on[a-z]+\s*=|javascript:|<foreignobject", s):
        raise HTTPException(422, MSG_LOGO)


@router.post("/logo", response_model=ProfileOut)
async def upload_logo(file: UploadFile = File(...), user: User = Depends(require_client)):
    ext = (file.filename or "").rsplit(".", 1)[-1].lower() if "." in (file.filename or "") else ""
    if ext not in TYPES:
        raise HTTPException(422, MSG_LOGO)
    data = await file.read(MAX_LOGO + 1)
    if not data or len(data) > MAX_LOGO:
        raise HTTPException(422, MSG_LOGO)
    width = height = None
    if ext == "svg":
        _check_svg(data)
    else:
        try:
            im = Image.open(io.BytesIO(data))
            im.verify()
            width, height = Image.open(io.BytesIO(data)).size
        except Exception:
            raise HTTPException(422, MSG_LOGO)
    lid = uuid.uuid4().hex
    res = await put_object(f"logos/{user.id}/{lid}.{ext}", data, TYPES[ext])
    await db.users.update_one({"_id": user.id}, {"$set": {"logo": {"id": lid, "path": res["path"], "content_type": TYPES[ext], "ext": ext,
                                                                    "size": len(data), "width": width, "height": height, "uploaded_at": now_iso()}}})
    return profile_of(await db.users.find_one({"_id": user.id}))


@router.delete("/logo", response_model=ProfileOut)
async def remove_logo(user: User = Depends(require_client)):
    await db.users.update_one({"_id": user.id}, {"$unset": {"logo": ""}})
    return profile_of(await db.users.find_one({"_id": user.id}))


def customer_email(prof: ProfileOut, heading: str, paras: list, button: Optional[tuple] = None, footer_link: Optional[tuple] = None,
                   unsub: Optional[str] = None) -> tuple:
    """Client-branded email to the client's own customer: their logo, color and name; a small Fieldwork credit only."""
    from html import escape as e
    logo = (f'<img src="{e(prof.logo_url, quote=True)}" alt="{e(prof.business_name, quote=True)}" style="max-height:48px;max-width:200px;height:auto;display:block">'
            if prof.logo_url else f'<span style="font-family:Georgia,serif;font-size:24px;color:#141312">{e(prof.business_name)}</span>')
    body = "".join(f'<p style="margin:0 0 14px 0;font-size:16px;line-height:1.6">{e(p).replace(chr(10), "<br>")}</p>' for p in paras)
    btn = ""
    if button:
        btn = (f'<table role="presentation" cellpadding="0" cellspacing="0" style="margin:8px 0 18px 0"><tr><td style="background:{prof.brand_color}">'
               f'<a href="{e(button[1], quote=True)}" style="display:inline-block;padding:13px 24px;font-family:Arial,sans-serif;font-size:15px;font-weight:bold;color:#FFFFFF;text-decoration:none">{e(button[0])}</a>'
               f'</td></tr></table><p style="margin:0 0 18px 0;font-family:Arial,sans-serif;font-size:12px;color:#5C564E;word-break:break-all">{e(button[1])}</p>')
    contact = " &middot; ".join(e(x) for x in (prof.business_name, prof.phone, prof.email) if x)
    if footer_link:
        btn += (f'<p style="margin:0 0 18px 0;font-family:Arial,sans-serif;font-size:14px">{e(footer_link[0])} '
                f'<a href="{e(footer_link[2], quote=True)}" style="color:{prof.brand_color};font-weight:bold">{e(footer_link[1])}</a></p>')
    html = f"""<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#F4F2EE"><tr><td align="center" style="padding:28px 14px">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:560px;background:#FFFFFF;border-top:4px solid {prof.brand_color}">
<tr><td style="padding:24px 28px 8px 28px">{logo}</td></tr>
<tr><td style="padding:12px 28px 8px 28px;font-family:Georgia,serif;color:#141312"><h1 style="margin:0 0 16px 0;font-weight:400;font-size:26px;line-height:1.2">{e(heading)}</h1>{body}{btn}</td></tr>
<tr><td style="padding:14px 28px 20px 28px;border-top:1px solid #E6E1D8;font-family:Arial,sans-serif;font-size:12px;color:#5C564E">{contact}<br>{f'<a href="{e(unsub, quote=True)}" style="color:#5C564E">Stop these reminders</a><br>' if unsub else ""}<span style="color:#9A938A">Sent with Fieldwork</span></td></tr>
</table></td></tr></table>"""
    text = "\n\n".join([heading, *paras] + ([f"{button[0]}: {button[1]}"] if button else [])
                       + ([f"{footer_link[0]} {footer_link[1]}: {footer_link[2]}"] if footer_link else []) + [contact.replace(" &middot; ", " | ")]
                       + ([f"Stop these reminders: {unsub}"] if unsub else []))
    return html, text


MSG_SEND_FAIL = "We couldn't send the email right now. Try again in a minute."


def send_failed(e) -> HTTPException:
    if getattr(e, "transient", False):
        return HTTPException(429, MSG_SEND_FAIL, headers={"Retry-After": "60"})
    return HTTPException(422, "We couldn't send to that email address. Check it and try again.")


async def deliver(**kw) -> str:
    """Send with short retries on transient errors; raises MailError when it gives up."""
    import asyncio
    from mailer import send_email, MailError
    for i, delay in enumerate((0, 3, 10)):
        await asyncio.sleep(delay)
        try:
            return await send_email(**kw)
        except MailError as ex:
            if not ex.transient or ex.retry_at or i == 2:
                raise


def test_unit(doc: dict):
    """Admin test timing: schedule days become minutes."""
    from datetime import timedelta
    return timedelta(minutes=1) if (doc or {}).get("test_timing") else timedelta(days=1)


async def logo_bytes(doc: dict) -> Optional[tuple]:
    logo = doc.get("logo") or {}
    if not logo.get("path"):
        return None
    hit = _logo_cache.get(logo["id"])
    if hit and hit[0] > time.time():
        return hit[1], logo["content_type"], logo["ext"]
    data, _ = await get_object(logo["path"])
    _logo_cache[logo["id"]] = (time.time() + 3600, data)
    return data, logo["content_type"], logo["ext"]


@public.get("/logo/{lid}")
async def serve_logo(lid: str):
    doc = await db.users.find_one({"logo.id": lid}, {"logo": 1})
    got = await logo_bytes(doc) if doc else None
    if not got:
        raise HTTPException(404, "Not found")
    return Response(content=got[0], media_type=got[1], headers={
        "Cache-Control": "public, max-age=86400", "X-Content-Type-Options": "nosniff",
        "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; sandbox"})
