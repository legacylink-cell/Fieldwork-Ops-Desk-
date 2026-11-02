import re
import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from auth import require_admin
from core import db, env, EMAIL_RE, IS_PROD
from mailer import send_email, MailError

logger = logging.getLogger("fieldwork.account_admin")
router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(require_admin)])


def _iso(v):
    return v.isoformat() if isinstance(v, datetime) else v


@router.post("/mailer/test")
async def mailer_test():
    to = (env("EMAIL_FROM_ADDRESS") or "hello@fieldworkopsdesk.com").lower()
    at = datetime.now(timezone.utc).isoformat()
    html = f"<p>This is a test email from the Fieldwork admin email card, sent {at} UTC.</p><p>If you can read this, sending works.</p>"
    try:
        mid = await send_email(to=to, subject="Fieldwork test email", html=html, text=f"Fieldwork test email, sent {at} UTC. Sending works.", priority="auth")
    except MailError as e:
        return {"ok": False, "to": to, "error": str(e)}
    return {"ok": True, "to": to, "message_id": mid}


@router.get("/mailer/last-send")
async def mailer_last_send():
    st = await db.mailer_state.find_one({"_id": "send"}) or {}
    return {k: st.get(k) for k in ("last_ok_at", "last_error", "last_error_at", "last_error_to")}


async def _find(email: str):
    email = email.strip().lower()
    if not EMAIL_RE.match(email):
        raise HTTPException(422, "Enter a valid email address")
    return email, await db.users.find_one({"email": email})


@router.get("/accounts/lookup")
async def lookup(email: str = ""):
    email, doc = await _find(email)
    if not doc:
        # Near matches catch stray capitals or spaces stored by an old import.
        near = await db.users.find({"email": {"$regex": f"^\\s*{re.escape(email)}\\s*$", "$options": "i"}}, {"email": 1}).to_list(5)
        t = await db.trash.find_one({"coll": "users", "doc.email": email}, sort=[("deleted_at", -1)])
        return {"exists": False, "email": email, "near_matches": [u["email"] for u in near],
                "in_trash": t and {"deleted_at": _iso(t["deleted_at"]), "mode": t.get("mode")}}
    t = doc.get("trial") or {}
    locked = await db.login_attempts.find_one({"identifier": {"$regex": f":{re.escape(email)}$"}, "locked_until": {"$gt": datetime.now(timezone.utc).isoformat()}})
    last_reset = await db.password_resets.find_one({"user_id": doc["_id"]}, sort=[("created_at", -1)])
    return {
        "exists": True, "email": doc["email"], "id": doc["_id"], "name": doc.get("name"), "company": doc.get("company"), "role": doc.get("role"),
        "email_verified": doc.get("email_verified"), "has_password": bool(doc.get("password_hash")), "providers": doc.get("providers") or [],
        "paused": bool(doc.get("suspended")), "disabled": bool(doc.get("suspended") and doc.get("disabled_at")), "disabled_at": doc.get("disabled_at"),
        "login_blocked": IS_PROD and bool(doc.get("suspended") and doc.get("disabled_at")), "locked_out": bool(locked),
        "trial": {"status": t.get("status"), "ends_at": t.get("ends_at")}, "created_at": doc.get("created_at"), "last_login_at": doc.get("last_login_at"),
        "last_reset": last_reset and {"created_at": _iso(last_reset.get("created_at")), "source": last_reset.get("source", "self"),
                                      "used": bool(last_reset.get("used_at")) and not last_reset.get("superseded"),
                                      "sent_message_id": last_reset.get("sent_message_id"), "send_error": last_reset.get("send_error"),
                                      "send_done_at": _iso(last_reset.get("send_done_at"))},
    }


class ResetIn(BaseModel):
    email: str = Field(max_length=254)


@router.post("/accounts/reset")
async def send_reset(body: ResetIn):
    from password_reset import issue_reset, deliver
    email, doc = await _find(body.email)
    if not doc:
        raise HTTPException(404, "No account uses this email address")
    rid, link = await issue_reset(doc, source="admin")
    mid, err = await deliver(email, doc.get("name") or "", link, rid, retries=())
    logger.warning("Admin password reset for %s: %s", email, "sent" if mid else err)
    return {"ok": bool(mid), "to": email, "message_id": mid or None, "error": err or None}


@router.post("/accounts/restore")
async def restore(body: ResetIn):
    """Re-enables a disabled account, or brings a removed one back from the 30-day trash with its client data."""
    email, doc = await _find(body.email)
    if doc:
        if not (doc.get("suspended") or doc.get("disabled_at")):
            return {"ok": True, "restored": "nothing to do", "has_password": bool(doc.get("password_hash"))}
        await db.users.update_one({"_id": doc["_id"]}, {"$set": {"suspended": False}, "$unset": {"disabled_at": ""}})
        await db.safety_log.insert_one({"at": datetime.now(timezone.utc).isoformat(), "event": "restored_disabled", "emails": [email]})
        return {"ok": True, "restored": "re-enabled", "has_password": bool(doc.get("password_hash"))}
    t = await db.trash.find_one({"coll": "users", "doc.email": email}, sort=[("deleted_at", -1)])
    if not t:
        raise HTTPException(404, "No account or 30-day trash entry for this email address")
    uid, n = t["doc"]["_id"], 0
    q = {"batch": t["batch"], "$or": [{"doc._id": uid}, {"doc.client_id": uid}, {"doc.user_id": uid}]}
    async for e in db.trash.find(q):
        try:
            await db[e["coll"]].insert_one(e["doc"])
            n += 1
        except Exception as ex:  # same _id already back is fine; anything else stays in the trash
            if not await db[e["coll"]].find_one({"_id": e["doc"]["_id"]}, {"_id": 1}):
                logger.warning("Restore kept in trash %s %s: %s", e["coll"], e["doc"].get("_id"), type(ex).__name__)
                continue
        await db.trash.delete_one({"_id": e["_id"]})
    await db.safety_log.insert_one({"at": datetime.now(timezone.utc).isoformat(), "event": "restored_from_trash", "emails": [email], "documents": n})
    return {"ok": True, "restored": "from trash", "documents": n, "has_password": bool(t["doc"].get("password_hash"))}


@router.get("/accounts/trash")
async def trash():
    return [{"email": t["doc"].get("email"), "company": t["doc"].get("company"), "deleted_at": _iso(t["deleted_at"]), "mode": t.get("mode"), "by": t.get("by")}
            async for t in db.trash.find({"coll": "users"}).sort("deleted_at", -1).limit(200)]


# ---------- data safety: append-only deploy log ----------
WATCH = ("users", "clients", "leads", "audits", "payments", "stripe_setup")


async def counts() -> dict:
    return {
        "users": await db.users.count_documents({}), "clients": await db.users.count_documents({"role": "client"}),
        "disabled_clients": await db.users.count_documents({"role": "client", "disabled_at": {"$exists": True}}),
        "leads": len(await db.touchpoints.distinct("email", {"email": {"$ne": None}})),
        "audits": await db.reports.count_documents({"sample": {"$ne": True}}), "payments": await db.payments.count_documents({}),
        "stripe_setup": await db.stripe_config.count_documents({}), "trash": await db.trash.count_documents({}),
    }


async def record_deploy(build: str):
    now = await counts()
    prev = await db.deploy_log.find_one(sort=[("at", -1)])
    planned = {k: 0 for k in WATCH}
    if prev:
        async for e in db.safety_log.find({"at": {"$gte": prev["at"]}, "watch": {"$exists": True}}, {"watch": 1}):
            for k, v in (e.get("watch") or {}).items():
                if k in planned:
                    planned[k] += v or 0
    drops = {k: [prev["counts"].get(k, 0), now[k]] for k in WATCH if prev and now[k] < prev["counts"].get(k, 0) - planned[k]}
    await db.deploy_log.insert_one({"at": datetime.now(timezone.utc).isoformat(), "build": build, "app_env": env("APP_ENV"),
                                    "db": env("DB_NAME"), "counts": now, "drops": drops, "intentional": {k: v for k, v in planned.items() if v}})
    if drops:
        logger.error("DATA SAFETY: counts dropped since the last start: %s", drops)


async def ensure_safety_indexes():
    await db.trash.create_index("deleted_at", expireAfterSeconds=30 * 86400)
    await db.trash.create_index([("coll", 1), ("doc.email", 1)])
    await db.deploy_log.create_index("at")


@router.get("/data-safety")
async def data_safety():
    log = [{k: v for k, v in d.items() if k != "_id"} async for d in db.deploy_log.find().sort("at", -1).limit(30)]
    events = [{k: v for k, v in d.items() if k != "_id"} async for d in db.safety_log.find().sort("at", -1).limit(20)]
    return {"now": await counts(), "deploys": log, "events": events}
