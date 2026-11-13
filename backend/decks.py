"""Admin pitch decks: build from prospect inputs, store PPTX and PDF in object storage, history, trash and share links."""
import asyncio
import re
import secrets
import uuid
from urllib.parse import quote
from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field, field_validator

from auth import require_admin
from core import db, now_iso
from deck_math import INDUSTRIES, PRESETS, catalog, compute, presets_for
from deck_render import build, to_pdf, to_pptx
from models import User
from pricing import load_pricing
from storage import get_object, put_object
from tool_catalog import BUNDLE, BY_SLUG

router = APIRouter(prefix="/api/admin/decks", tags=["decks"], dependencies=[Depends(require_admin)])
public = APIRouter(prefix="/api/decks", tags=["decks"])
SHARE_DAYS = 30
MIME = {"pdf": "application/pdf", "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation"}


class ToolIn(BaseModel):
    slug: str
    tasks: int = Field(ge=0, le=5000)
    minutes: float = Field(ge=0.5, le=480)
    share: int = Field(ge=0, le=100)

    @field_validator("slug")
    @classmethod
    def known(cls, v):
        if v not in PRESETS:
            raise ValueError("Unknown tool")
        return v


class DeckIn(BaseModel):
    contact_name: str = Field(default="", max_length=120)
    company: str = Field(min_length=1, max_length=120)
    industry: Literal["Home services", "Clinics and studios", "Professional services", "Other"]
    team_size: int = Field(ge=1, le=1000)
    hourly_cost: float = Field(ge=5, le=1000)
    tools: list[ToolIn] = Field(min_length=1, max_length=11)
    setup_mode: Literal["client", "fieldwork", "both"] = "client"
    example: str | None = Field(default=None, max_length=40)

    @field_validator("tools")
    @classmethod
    def unique(cls, v):
        if len({t.slug for t in v}) != len(v):
            raise ValueError("Each tool can be picked once")
        return v


def summary(n: dict) -> dict:
    keep = ("setup_mode", "dfy_setup", "first_charge", "hours_week", "savings_month", "savings_year", "setup", "full_monthly", "monthly", "discounted", "percent", "bundle_min", "net_month", "ok",
            "payback_months", "breakeven_month", "net_12", "net_36", "saved_36", "paid_36", "roi_multiple", "waiting_month", "nothing_12", "suggest_remove")
    out = {k: n[k] for k in keep}
    out["alt"] = n.get("alt")
    out["rows"] = [{k: r[k] for k in ("slug", "name", "hours_week", "hours_month", "savings_month", "setup", "monthly")} for r in n["rows"]]
    out["warning"] = None if n["ok"] else (f"Estimated savings don't beat the monthly fee, so the deck won't claim a payback. "
                                           f"Try removing {' or '.join(n['suggest_remove']) or 'the weakest tool'}, or check the inputs.")
    return out


def deck_out(d: dict) -> dict:
    sh = d.get("share") or {}
    live = bool(sh.get("token")) and not sh.get("revoked") and sh.get("expires_at", "") > now_iso()
    return {"id": d["_id"], "company": d["inputs"]["company"], "contact_name": d["inputs"]["contact_name"], "industry": d["inputs"]["industry"],
            "tools": [BY_SLUG[t["slug"]]["name"] for t in d["inputs"]["tools"]], "inputs": d["inputs"], "numbers": d["numbers"], "slides": d["slides"],
            "example": d.get("example"), "created_at": d["created_at"], "created_by": d.get("created_by"),
            "share": {"active": live, "expires_at": sh.get("expires_at"), "token": sh.get("token") if live else None},
            "files": {ext: filename(d["inputs"]["company"], ext) for ext in MIME}}


def filename(company: str, ext: str) -> str:
    words = re.findall(r"[A-Za-z0-9]+", company.replace("&", " and "))
    return f"Fieldwork-proposal-{'-'.join(words) or 'prospect'}.{ext}"


def disposition(kind: str, name: str) -> str:
    return f"{kind}; filename=\"{name}\"; filename*=UTF-8''{quote(name)}"


async def make(body: DeckIn, by: str) -> dict:
    await load_pricing()
    inp = body.model_dump(exclude={"example"})
    n = compute(inp)
    slides = build(inp, n)
    pdf, pptx = await asyncio.gather(asyncio.to_thread(to_pdf, slides, f"{inp['company']}: getting your week back"), asyncio.to_thread(to_pptx, slides))
    did = uuid.uuid4().hex
    files = {}
    for ext, data in (("pdf", pdf), ("pptx", pptx)):
        res = await put_object(f"decks/{did}/deck.{ext}", data, MIME[ext])
        files[ext] = {"path": res["path"], "size": len(data)}
    doc = {"_id": did, "inputs": inp, "numbers": summary(n), "slides": len(slides), "files": files, "example": body.example,
           "pricing": {"bundle": dict(BUNDLE), "tools": {t["slug"]: [BY_SLUG[t["slug"]]["setup"], BY_SLUG[t["slug"]]["monthly"]] for t in inp["tools"]}},
           "created_at": now_iso(), "created_by": by}
    await db.pitch_decks.insert_one(doc)
    return doc


@router.get("/meta")
async def meta():
    await load_pricing()
    return {"industries": INDUSTRIES, "tools": catalog(), "presets": {i: presets_for(i) for i in INDUSTRIES},
            "bundle": {"percent": BUNDLE["percent"], "min": BUNDLE["min"]}}


@router.post("/preview")
async def preview(body: DeckIn):
    await load_pricing()
    return summary(compute(body.model_dump(exclude={"example"})))


@router.get("")
async def list_decks():
    return [deck_out(d) for d in await db.pitch_decks.find({}).sort("created_at", -1).to_list(500)]


@router.post("", status_code=201)
async def create(body: DeckIn, admin: User = Depends(require_admin)):
    return deck_out(await make(body, admin.email))


async def one(did: str) -> dict:
    d = await db.pitch_decks.find_one({"_id": did})
    if not d:
        raise HTTPException(404, "Deck not found")
    return d


@router.get("/{did}")
async def get_deck(did: str):
    return deck_out(await one(did))


async def stream(d: dict, ext: str, inline: bool = False) -> Response:
    if ext not in MIME:
        raise HTTPException(404, "Unknown file")
    data, _ = await get_object(d["files"][ext]["path"])
    name = filename(d["inputs"]["company"], ext)
    return Response(data, media_type=MIME[ext], headers={"Content-Disposition": disposition("inline" if inline else "attachment", name),
                                                        "Cache-Control": "no-store", "X-Robots-Tag": "noindex, nofollow",
                                                        "X-Content-Type-Options": "nosniff"})


@router.get("/{did}/file/{ext}")
async def download(did: str, ext: str):
    return await stream(await one(did), ext)


@router.delete("/{did}")
async def delete(did: str, admin: User = Depends(require_admin)):
    d = await one(did)
    await db.trash.insert_one({"coll": "pitch_decks", "doc": d, "batch": uuid.uuid4().hex, "deleted_at": datetime.now(timezone.utc),
                               "mode": "deck_delete", "by": admin.email, "label": d["inputs"]["company"]})
    await db.pitch_decks.delete_one({"_id": did})
    return {"message": "Moved to the 30-day trash."}


@router.post("/{did}/share")
async def share(did: str):
    d = await one(did)
    if deck_out(d)["share"]["active"]:
        return deck_out(d)
    sh = {"token": secrets.token_urlsafe(24), "expires_at": (datetime.now(timezone.utc) + timedelta(days=SHARE_DAYS)).isoformat(), "revoked": False,
          "created_at": now_iso()}
    await db.pitch_decks.update_one({"_id": did}, {"$set": {"share": sh}})
    return deck_out(await one(did))


@router.delete("/{did}/share")
async def revoke(did: str):
    await one(did)
    await db.pitch_decks.update_one({"_id": did}, {"$set": {"share.revoked": True, "share.revoked_at": now_iso()}})
    return deck_out(await one(did))


EXAMPLES = {
    "landscaping": {"setup_mode": "both", "contact_name": "Example owner", "company": "Example Landscaping Co.", "industry": "Home services", "team_size": 6, "hourly_cost": 38,
                    "tools": ["invoice-chaser", "appointment-reminders", "lead-follow-up", "quote-generator"]},
    "dental": {"setup_mode": "both", "contact_name": "Example practice manager", "company": "Example Dental Studio", "industry": "Clinics and studios", "team_size": 8, "hourly_cost": 32,
               "tools": ["appointment-reminders", "client-onboarding-docs", "review-replies", "email-reply-drafter"]},
}


@router.post("/examples")
async def examples(admin: User = Depends(require_admin)):
    out = []
    for key, ex in EXAMPLES.items():
        d = await db.pitch_decks.find_one({"example": key})
        if d and d["inputs"].get("setup_mode") != ex["setup_mode"]:
            old = d
            pre = presets_for(ex["industry"])
            d = await make(DeckIn(**{**ex, "tools": [{"slug": s, **pre[s]} for s in ex["tools"]], "example": key}), admin.email)
            await db.trash.insert_one({"coll": "pitch_decks", "doc": old, "batch": uuid.uuid4().hex, "deleted_at": datetime.now(timezone.utc),
                                       "mode": "deck_replaced", "by": admin.email, "label": old["inputs"]["company"]})
            await db.pitch_decks.delete_one({"_id": old["_id"]})
            if old.get("share"):
                await db.pitch_decks.update_one({"_id": d["_id"]}, {"$set": {"share": old["share"]}})
                d = await one(d["_id"])
        if not d:
            pre = presets_for(ex["industry"])
            d = await make(DeckIn(**{**ex, "tools": [{"slug": s, **pre[s]} for s in ex["tools"]], "example": key}), admin.email)
        out.append(deck_out(d))
    return out


async def by_token(token: str) -> dict:
    d = await db.pitch_decks.find_one({"share.token": token})
    sh = (d or {}).get("share") or {}
    if not d or sh.get("revoked") or sh.get("expires_at", "") <= now_iso():
        raise HTTPException(404, "This link has expired or was turned off.")
    return d


@public.get("/s/{token}")
async def shared_info(token: str):
    d = await by_token(token)
    i = d["inputs"]
    return {"title": f"{i['company']}: getting your week back", "company": i["company"], "contact_name": i["contact_name"],
            "created_at": d["created_at"], "slides": d["slides"], "expires_at": d["share"]["expires_at"],
            "files": {ext: {"name": filename(i["company"], ext), "size": d["files"][ext]["size"]} for ext in MIME}}


_previews: dict = {}


@public.get("/s/{token}/preview.png")
async def shared_preview(token: str):
    d = await by_token(token)
    if d["_id"] not in _previews:
        import pymupdf
        data, _ = await get_object(d["files"]["pdf"]["path"])
        doc = pymupdf.open(stream=data, filetype="pdf")
        _previews[d["_id"]] = doc[0].get_pixmap(dpi=96).tobytes("png")
    return Response(_previews[d["_id"]], media_type="image/png", headers={"Cache-Control": "private, max-age=3600", "X-Robots-Tag": "noindex"})


@public.get("/s/{token}/{ext}")
async def shared(token: str, ext: str, download: int = 0):
    return await stream(await by_token(token), ext, inline=ext == "pdf" and not download)


async def ensure_deck_indexes():
    await db.pitch_decks.create_index("share.token", sparse=True)
    await db.pitch_decks.create_index("created_at")
