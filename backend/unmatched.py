"""Unmatched inbound mail: plus-route mail whose tag is unknown or revoked. Admin reviews it here: assign to a client or dismiss."""
import asyncio
import re
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from auth import require_admin
from core import db, now_iso, env

admin = APIRouter(prefix="/api/admin/inbound/unmatched", tags=["admin"])
ROUTES = ("support", "leads", "drafts", "reviews")
OPEN = {"status": {"$in": [None, "open"]}}
FWD = re.compile(r"^\s*(fwd?|fw)\s*:", re.I)


def own() -> str:
    return (env("EMAIL_FROM_ADDRESS") or "hello@fieldworkopsdesk.com").lower()


def split_tag(d: dict) -> tuple:
    """Old records stored connector tags as 'drafts+abc-123' and support tags bare."""
    tag = (d.get("tag") or "").lower()
    if "+" in tag:
        r, t = tag.split("+", 1)
        return d.get("route") or r, t
    return d.get("route") or ("support" if tag else None), tag


def counted_q() -> dict:
    """Needs review: open, has a plus tag, and is not our own outgoing mail (a manual Fwd: from hello@ still counts)."""
    return {**OPEN, "tag": {"$nin": [None, ""]}, "$nor": [{"from": own(), "subject": {"$not": FWD}}]}


async def open_count() -> int:
    return await db.triage_unmatched.count_documents(counted_q())


async def reason_of(route: str, tag: str) -> str:
    coll = "triage_settings" if route == "support" else "connect_settings"
    st = await db[coll].find_one({"tag": tag}, {"_id": 1})
    if st:
        return "Client tool not active"
    if await db.trash.find_one({"coll": coll, "doc.tag": tag}, {"_id": 1}):
        return "Revoked tag"
    return "Unknown tag"


async def record(mid: str, frm: str, subject: str, route: str, tag: str, source: str, payload: Optional[dict] = None) -> None:
    """Stores the item once. If an admin already assigned it and the mail came back on a re-scan, files it now."""
    reason = await reason_of(route, tag)
    to = f"{route}+{tag}@{own().split('@')[1]}"
    upd = {"$setOnInsert": {"message_id": mid, "from": frm, "subject": subject, "tag": tag, "route": route, "to": to, "source": source,
                            "reason": reason, "status": "open", "at": now_iso()}}
    if payload:
        upd["$set"] = {"payload": payload}
    res = await db.triage_unmatched.update_one({"message_id": mid}, upd, upsert=True)
    if res.upserted_id:
        from kpis import _cache
        _cache.clear()
    d = await db.triage_unmatched.find_one({"message_id": mid})
    if d.get("status") == "assigned_pending" and payload:
        await _deliver(d, d["assigned"]["client_id"], d["assigned"]["route"], payload)


class ItemOut(BaseModel):
    id: str
    message_id: str
    sender: str
    to: str
    subject: str
    received_at: str
    reason: str
    route: Optional[str]
    tag: str
    status: str
    can_process_now: bool


async def item_out(d: dict) -> ItemOut:
    route, tag = split_tag(d)
    return ItemOut(id=str(d["_id"]), message_id=d["message_id"], sender=d.get("from") or "", subject=d.get("subject") or "(no subject)",
                   to=d.get("to") or (f"{route}+{tag}@{own().split('@')[1]}" if tag else own()), received_at=d.get("at") or "",
                   reason=d.get("reason") or (await reason_of(route, tag) if tag else "No tag"), route=route, tag=tag,
                   status=d.get("status") or "open", can_process_now=bool(d.get("payload")))


class ListOut(BaseModel):
    count: int
    items: list[ItemOut]


@admin.get("", response_model=ListOut, dependencies=[Depends(require_admin)])
async def list_unmatched():
    docs = await db.triage_unmatched.find(counted_q(), {"payload.body": 0, "payload.attachments": 0, "raw": 0}).sort("at", -1).to_list(200)
    return ListOut(count=await open_count(), items=[await item_out(d) for d in docs])


async def _find(item_id: str) -> dict:
    from bson import ObjectId
    q = {"_id": ObjectId(item_id)} if ObjectId.is_valid(item_id) else {"_id": item_id}
    d = await db.triage_unmatched.find_one(q)
    if not d:
        raise HTTPException(404, "That unmatched email is gone. Refresh the list.")
    return d


async def _deliver(d: dict, client_id: str, route: str, p: dict) -> dict:
    """Runs the normal tool path for that client, so trial caps, access and duplicate checks all apply."""
    doc = await db.users.find_one({"_id": client_id, "role": "client"})
    if not doc:
        raise HTTPException(404, "Client not found")
    if route == "support":
        from triage import process
        res = await process(doc, {"message_id": d["message_id"], "from_name": p.get("from_name", ""), "from_email": p.get("from_email") or d.get("from", ""),
                                  "subject": d.get("subject") or "(no subject)", "received_at": p.get("received_at") or d.get("at") or now_iso(),
                                  "body": p.get("body", ""), "attachments": p.get("attachments", []), "source": "assigned",
                                  "references": p.get("references", "")})
        if res["action"] == "unmatched":
            raise HTTPException(409, "Support Triage isn't active for this client, so the email can't be filed there.")
    else:
        from connect import ingest_email, settings_of
        st = await settings_of(doc)
        res = await ingest_email(route, st["tag"], {"message_id": d["message_id"], "from_name": p.get("from_name", ""),
                                                    "from_email": p.get("from_email") or d.get("from", ""), "subject": d.get("subject") or "(no subject)",
                                                    "body": p.get("body", ""), "to_self": own()})
        if res["action"] == "ignored":
            raise HTTPException(409, f"This client doesn't have that tool active ({res.get('reason', 'no access')}).")
    await db.triage_unmatched.update_one({"_id": d["_id"]}, {"$set": {"status": "assigned", "result": res.get("action"), "processed_at": now_iso()}})
    return res


class AssignIn(BaseModel):
    client_id: str
    route: Literal["support", "leads", "drafts", "reviews"]


class ActionOut(BaseModel):
    ok: bool
    status: str
    message: str
    count: int


async def _log(event: str, user, **kw):
    from kpis import _cache
    _cache.clear()
    await db.safety_log.insert_one({"at": now_iso(), "event": event, "by": user.email, **kw})


@admin.post("/{item_id}/assign", response_model=ActionOut)
async def assign(item_id: str, body: AssignIn, user: dict = Depends(require_admin)):
    d = await _find(item_id)
    if (d.get("status") or "open") != "open":
        raise HTTPException(409, "This email was already reviewed.")
    client = await db.users.find_one({"_id": body.client_id, "role": "client"}, {"email": 1})
    if not client:
        raise HTTPException(404, "Client not found")
    entry = {"client_id": body.client_id, "client_email": client["email"], "route": body.route, "by": user.email, "at": now_iso()}
    if d.get("payload"):
        res = await _deliver(d, body.client_id, body.route, d["payload"])
        await db.triage_unmatched.update_one({"_id": d["_id"]}, {"$set": {"assigned": entry}})
        status, msg = "assigned", f"Filed for {client['email']} ({body.route.capitalize()}). Result: {res['action'].replace('_', ' ')}."
    else:
        await db.triage_unmatched.update_one({"_id": d["_id"]}, {"$set": {"status": "assigned_pending", "assigned": entry}})
        from inbound import imap_configured, _poll_and_record
        if imap_configured():
            asyncio.create_task(_poll_and_record(reprocess=True))
        status, msg = "assigned_pending", f"Assigned to {client['email']}. It will be filed from the inbox on the next check."
    await _log("unmatched_assigned", user, message_id=d["message_id"], to=d.get("to") or d.get("tag"), client_id=body.client_id, route=body.route)
    return ActionOut(ok=True, status=status, message=msg, count=await open_count())


class DismissIn(BaseModel):
    all_from_tag: bool = False


@admin.post("/{item_id}/dismiss", response_model=ActionOut)
async def dismiss(item_id: str, body: DismissIn, user: dict = Depends(require_admin)):
    d = await _find(item_id)
    route, tag = split_tag(d)
    stamp = {"status": "dismissed", "dismissed": {"by": user.email, "at": now_iso(), "all_from_tag": body.all_from_tag}}
    if body.all_from_tag and tag:
        tags = [tag, f"{route}+{tag}"]
        res = await db.triage_unmatched.update_many({**OPEN, "tag": {"$in": tags}}, {"$set": stamp})
        n = res.modified_count
    else:
        await db.triage_unmatched.update_one({"_id": d["_id"]}, {"$set": stamp})
        n = 1
    await _log("unmatched_dismissed", user, message_id=d["message_id"], to=d.get("to") or d.get("tag"), all_from_tag=body.all_from_tag, dismissed=n)
    return ActionOut(ok=True, status="dismissed", message=f"Dismissed {n} email{'s' if n != 1 else ''}.", count=await open_count())
