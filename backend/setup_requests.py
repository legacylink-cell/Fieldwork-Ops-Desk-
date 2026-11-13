"""Done-for-you setup: requests created when a client pays for Fieldwork to set a tool up, plus the admin queue."""
import logging
import os
import uuid
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from pymongo.errors import DuplicateKeyError

from auth import require_admin, require_client
from core import db, now_iso
from models import User
from tool_catalog import BY_SLUG, DFY_ANALOGY, DFY_STEPS

logger = logging.getLogger("fieldwork.setup")
admin = APIRouter(prefix="/api/admin/setup-requests", tags=["admin"], dependencies=[Depends(require_admin)])
mine = APIRouter(prefix="/api/billing", tags=["billing"])
STATUSES = ["Not started", "Scheduled", "Done"]


def booking_link() -> str:
    return os.environ["PUBLIC_BASE_URL"].rstrip("/") + "/contact#book"


def out(r: dict) -> dict:
    return {"id": r["_id"], "client_id": r["client_id"], "client_email": r.get("client_email"), "company": r.get("company"), "tool": r["tool"],
            "tool_name": BY_SLUG.get(r["tool"], {}).get("name", r["tool"]), "paid_at": r["paid_at"], "amount": r.get("amount"),
            "status": r["status"], "notes": r.get("notes", ""), "updated_at": r.get("updated_at")}


async def create_request(uid: str, slug: str, session_id: str, amount_cents: Optional[int]) -> Optional[dict]:
    doc = await db.users.find_one({"_id": uid}, {"email": 1, "name": 1, "company": 1})
    if not doc or slug not in BY_SLUG:
        return None
    r = {"_id": uuid.uuid4().hex, "client_id": uid, "client_email": doc["email"], "company": doc.get("company") or doc.get("name") or "",
         "tool": slug, "session_id": session_id, "paid_at": now_iso(), "amount": (amount_cents or 0) / 100, "status": "Not started", "notes": "",
         "created_at": now_iso(), "updated_at": now_iso()}
    try:
        await db.setup_requests.insert_one(r)
    except DuplicateKeyError:
        return None
    await notify(r, doc)
    return r


async def notify(r: dict, doc: dict):
    from mailer import send_email, MailError
    from trial import branded_email
    name = BY_SLUG[r["tool"]]["name"]
    base = os.environ["PUBLIC_BASE_URL"].rstrip("/")
    html, text = branded_email("Done-for-you setup", f"We'll set up {name} for you", doc.get("name") or "",
                               [f"Thanks for choosing done-for-you setup for {name}. We'll do the setup work with you on a short call.",
                                DFY_ANALOGY,
                                f"On the call: {DFY_STEPS.get(r['tool'], 'we set the tool up with you.')}",
                                "Pick a time that suits you. Until then the tool is already on in your portal, and you can look around."],
                               ("Book your setup call", booking_link()), "Questions? Reply to this email.")
    ahtml, atext = branded_email("Setup request", f"New done-for-you setup: {name}", "",
                                 [f"Client: {r['company'] or doc['email']} ({doc['email']})", f"Tool: {name}", f"Paid: ${r['amount']:,.2f}",
                                  f"Scope: {DFY_STEPS.get(r['tool'], '')}",
                                  "The client was sent the setup call booking link."], ("Open setup requests", f"{base}/admin/setup-requests"))
    for to, subject, h, t, key in ((doc["email"], f"Next step for your {name} setup", html, text, "client"),
                                   (os.environ["OWNER_ADMIN_EMAIL"], f"Setup request: {name} for {r['company'] or doc['email']}", ahtml, atext, "admin")):
        try:
            await send_email(to=to, subject=subject, html=h, text=t, idempotency_key=f"setup-{r['_id']}-{key}")
        except MailError as e:
            logger.error("Setup email (%s) not sent for %s: %s", key, r["_id"], e)
            await db.setup_requests.update_one({"_id": r["_id"]}, {"$set": {f"email_error_{key}": str(e)[:200]}})


class PatchIn(BaseModel):
    status: Optional[Literal["Not started", "Scheduled", "Done"]] = None
    notes: Optional[str] = Field(default=None, max_length=2000)


@admin.get("")
async def list_requests():
    return [out(r) for r in await db.setup_requests.find({}).sort("paid_at", -1).to_list(1000)]


@admin.patch("/{rid}")
async def patch_request(rid: str, body: PatchIn):
    upd = {k: v for k, v in body.model_dump().items() if v is not None}
    if not upd:
        raise HTTPException(400, "Nothing to change")
    res = await db.setup_requests.find_one_and_update({"_id": rid}, {"$set": {**upd, "updated_at": now_iso()}}, return_document=True)
    if not res:
        raise HTTPException(404, "Setup request not found")
    return out(res)


@mine.get("/setup-requests")
async def my_requests(user: User = Depends(require_client)):
    return [{k: v for k, v in out(r).items() if k not in ("notes", "client_email")} | {"booking_link": booking_link()}
            for r in await db.setup_requests.find({"client_id": user.id}).sort("paid_at", -1).to_list(100)]


async def ensure_setup_indexes():
    await db.setup_requests.create_index("session_id", unique=True)
    await db.setup_requests.create_index([("client_id", 1), ("paid_at", -1)])
