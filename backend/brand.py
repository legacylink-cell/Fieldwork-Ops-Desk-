"""Admin-only brand kit downloads, plus revocable expiring share links for the full ZIP."""
import json
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse

from core import db, now_iso
from auth import require_admin
from models import User

KIT = Path(__file__).parent / "brand_kit"
ZIP = KIT / "fieldwork-brand-kit.zip"
SHARE_DAYS = 7

admin = APIRouter(prefix="/api/admin/brand", dependencies=[Depends(require_admin)])
public = APIRouter(prefix="/api/brand-kit")


def _manifest() -> dict:
    return json.loads((KIT / "manifest.json").read_text())


@admin.get("")
async def brand_kit():
    m = _manifest()
    shares = await db.brand_shares.find({"revoked_at": None, "expires_at": {"$gt": now_iso()}}).sort("created_at", -1).to_list(20)
    return {"files": m["files"], "zip_bytes": m["zip_bytes"], "signature_html": (KIT / "email-signature" / "signature.html").read_text(),
            "shares": [{"token": s["_id"], "expires_at": s["expires_at"], "created_at": s["created_at"], "created_by": s.get("created_by")} for s in shares]}


@admin.get("/kit.zip")
async def brand_zip():
    return FileResponse(ZIP, media_type="application/zip", filename="fieldwork-brand-kit.zip")


@admin.get("/file/{rel:path}")
async def brand_file(rel: str, download: bool = False):
    allowed = {f["path"] for f in _manifest()["files"]}
    if rel not in allowed:
        raise HTTPException(404, "File not found")
    p = KIT / rel
    return FileResponse(p, filename=p.name if download else None, content_disposition_type="attachment" if download else "inline")


@admin.post("/shares", status_code=201)
async def create_share(user: User = Depends(require_admin)):
    token = secrets.token_urlsafe(24)
    exp = (datetime.now(timezone.utc) + timedelta(days=SHARE_DAYS)).isoformat()
    await db.brand_shares.insert_one({"_id": token, "created_at": now_iso(), "expires_at": exp, "created_by": user.email, "revoked_at": None})
    return {"token": token, "expires_at": exp, "path": f"/api/brand-kit/share/{token}.zip"}


@admin.delete("/shares/{token}")
async def revoke_share(token: str):
    r = await db.brand_shares.update_one({"_id": token, "revoked_at": None}, {"$set": {"revoked_at": now_iso()}})
    if not r.matched_count:
        raise HTTPException(404, "Link not found")
    return {"revoked": True}


@public.get("/share/{token}.zip")
async def shared_zip(token: str):
    s = await db.brand_shares.find_one({"_id": token})
    if not s or s.get("revoked_at") or s["expires_at"] <= now_iso():
        raise HTTPException(404, "This download link has expired or was turned off")
    return FileResponse(ZIP, media_type="application/zip", filename="fieldwork-brand-kit.zip")
