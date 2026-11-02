"""Admin deletes: the only path that removes production data, and only by explicit admin action.
Soft delete moves documents to the 30-day trash (TTL purge); permanent delete erases them. Payment records are always kept."""
import uuid
from datetime import datetime, timezone
from typing import List, Optional

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from auth import require_admin
from core import db, env

router = APIRouter(prefix="/api/admin", tags=["admin"])
KEPT = {"catalog", "stripe_config", "trash", "deploy_log", "safety_log", "payments", "payment_transactions", "sale_alerts", "kpi_events",
        "mail_stats", "inbound_seen", "visits_daily", "counters", "demo_bots", "demo_runs", "test_feeds", "ops_seed", "free_access_log",
        "trial_claims", "touchpoints", "lead_meta", "leads"}
PAYMENTS = ("payments", "payment_transactions", "sale_alerts")
ID_KEYED = {"users", "appt_settings", "ops_settings", "triage_settings", "inv_settings", "crm_conn", "connect_settings"}
PAID = ("active", "canceling", "past_due", "payment_issue")
LABELS = {"users": "Account", "bots": "Website chatbot", "conversations": "Chatbot conversations", "bot_leads": "Chatbot leads", "faqs": "Chatbot FAQs",
          "triage_settings": "Support Triage address", "triage_msgs": "Support Triage emails", "triage_digests": "Support Triage digests",
          "connect_settings": "Lead, drafts and reviews addresses", "connect_inbox": "Drafts and reviews inbox", "inbound_leads": "Inbound leads",
          "seq_leads": "Follow-up leads", "seq_sends": "Follow-up emails", "sequences": "Follow-up sequences", "quotes": "Quotes", "rate_items": "Rate card",
          "chase_invoices": "Invoice Chaser invoices", "inv_sends": "Invoice reminders", "inv_settings": "Invoice Chaser settings",
          "appointments": "Appointments", "appt_sends": "Appointment reminders", "appt_settings": "Appointment settings",
          "onboarding_templates": "Onboarding templates", "onboarding_sends": "Onboarding sends", "crm_records": "CRM records", "crm_conn": "CRM connection",
          "ops_reports": "Weekly reports", "ops_settings": "Weekly report settings", "tool_history": "Tool drafts history", "trial_usage": "Trial usage",
          "messages": "Messages", "requests": "Automation requests", "projects": "Projects", "automations": "Automations", "savings": "Savings entries",
          "invoices": "Portal invoices", "notifications": "Notifications", "user_sessions": "Sessions", "touchpoints": "Lead touchpoints",
          "lead_meta": "Lead status and notes", "leads": "Audit and contact submissions", "reports": "Audit reports"}


def owner() -> str:
    return (env("OWNER_ADMIN_EMAIL") or "").lower()


def now() -> datetime:
    return datetime.now(timezone.utc)


def oid(v: str):
    return ObjectId(v) if ObjectId.is_valid(v) else v


async def lead_plan(emails: List[str]) -> dict:
    emails = [e.strip().lower() for e in emails if e.strip()]
    rids = [r for r in await db.leads.distinct("report_id", {"email": {"$in": emails}}) if r]
    return {"touchpoints": {"email": {"$in": emails}}, "lead_meta": {"_id": {"$in": emails}}, "leads": {"email": {"$in": emails}},
            "reports": {"_id": {"$in": rids}, "sample": {"$ne": True}}}


async def client_plan(uid: str, email: str, also_lead: bool) -> dict:
    plan = {}
    for c in await db.list_collection_names():
        if c in KEPT or c.startswith("system."):
            continue
        ors = [{"client_id": uid}, {"user_id": uid}] + ([{"_id": uid}] if c in ID_KEYED else [])
        plan[c] = {"$or": ors}
    if also_lead:
        lp = await lead_plan([email])
        plan["reports"] = {"$or": [plan.get("reports", {"_id": None}), lp.pop("reports")]}
        plan |= lp
    return plan


async def counts_of(plan: dict) -> dict:
    out = {}
    for c, q in plan.items():
        n = await db[c].count_documents(q)
        if n:
            out[c] = n
    return out


def watch_of(removed: dict, users: list, lead_emails: int) -> dict:
    return {"users": len(users), "clients": sum(1 for u in users if u.get("role") == "client"), "leads": lead_emails,
            "audits": removed.get("reports", 0), "payments": 0}


async def apply(plan: dict, label: str, by: str, permanent: bool) -> tuple:
    batch, at, removed, users, emails = uuid.uuid4().hex, now(), {}, [], set()
    for c, q in plan.items():
        docs = await db[c].find(q).to_list(None)
        if not docs:
            continue
        if c == "users":
            users = docs
        if c == "touchpoints":
            emails |= {d.get("email") for d in docs if d.get("email")}
        if not permanent:
            for i in range(0, len(docs), 500):
                await db.trash.insert_many([{"coll": c, "doc": d, "batch": batch, "deleted_at": at, "mode": "admin_delete", "by": by, "label": label}
                                            for d in docs[i:i + 500]])
        await db[c].delete_many({"_id": {"$in": [d["_id"] for d in docs]}})
        removed[c] = len(docs)
    gone = 0
    for e in emails:
        if not await db.touchpoints.find_one({"email": e}, {"_id": 1}):
            gone += 1
    return batch, removed, users, gone


async def anonymize(uids: list):
    for c in PAYMENTS:
        q = {"$or": [{"client_id": {"$in": uids}}, {"user_id": {"$in": uids}}]}
        for f in ("email", "name", "customer_email", "customer_name", "company", "client_email", "client_name"):
            await db[c].update_many({**q, f: {"$exists": True}}, {"$set": {f: "Deleted client"}})


async def log(event: str, by: str, **kw):
    await db.safety_log.insert_one({"at": now().isoformat(), "event": event, "by": by, "intentional": True, **kw})


def summary(removed: dict) -> list:
    return [{"coll": c, "label": LABELS.get(c, c.replace("_", " ").capitalize()), "count": n} for c, n in sorted(removed.items(), key=lambda x: -x[1])]


# ---------- clients ----------
async def _client(cid: str) -> dict:
    u = await db.users.find_one({"_id": cid})
    if u and (u["email"].lower() == owner() or u.get("role") == "admin"):
        raise HTTPException(403, "The owner admin account can't be deleted.")
    if not u or u.get("role") != "client":
        raise HTTPException(404, "Client not found")
    return u


def paid_tools(u: dict) -> list:
    return [s for s, e in (u.get("tools") or {}).items() if isinstance(e, dict) and e.get("source") == "stripe" and e.get("status") in PAID]


class ClientPreview(BaseModel):
    id: str
    email: str
    company: str
    groups: list
    kept: list
    total: int
    blocked: bool
    block_reason: str
    paid_tools: List[str]


@router.get("/clients/{cid}/delete-preview", response_model=ClientPreview, dependencies=[Depends(require_admin)])
async def client_preview(cid: str, also_lead: bool = True):
    u = await _client(cid)
    removed = await counts_of(await client_plan(cid, u["email"], also_lead))
    kept = [{"label": LABELS.get(c, "Payment and sale records"), "count": n} for c in PAYMENTS
            if (n := await db[c].count_documents({"$or": [{"client_id": cid}, {"user_id": cid}]}))]
    paid = paid_tools(u)
    return ClientPreview(id=cid, email=u["email"], company=u.get("company") or "", groups=summary(removed), total=sum(removed.values()),
                         kept=[{**k, "label": "Payment and sale records (kept for accounting)"} for k in kept], blocked=bool(paid),
                         block_reason="This client still has paid tools. Cancel their subscriptions first." if paid else "", paid_tools=paid)


class ClientDeleteIn(BaseModel):
    confirm: str = Field(max_length=254)
    also_lead: bool = True
    permanent: bool = False
    permanent_confirm: str = Field(default="", max_length=40)


class DeleteOut(BaseModel):
    ok: bool
    batch: Optional[str]
    permanent: bool
    groups: list
    total: int
    message: str


@router.post("/clients/{cid}/delete", response_model=DeleteOut)
async def delete_client(cid: str, body: ClientDeleteIn, admin=Depends(require_admin)):
    u = await _client(cid)
    if body.confirm.strip().lower() != u["email"].lower():
        raise HTTPException(422, "Type the client's email address exactly to confirm.")
    if paid_tools(u):
        raise HTTPException(409, "This client still has paid tools. Cancel their subscriptions first.")
    if body.permanent and body.permanent_confirm.strip() != "PERMANENTLY DELETE":
        raise HTTPException(422, 'Type "PERMANENTLY DELETE" to erase this client with no restore.')
    batch, removed, users, gone = await apply(await client_plan(cid, u["email"], body.also_lead), f"Client {u['email']}", admin.email, body.permanent)
    if body.permanent:
        await anonymize([cid])
    await log("admin_deleted_client_permanently" if body.permanent else "admin_deleted_client", admin.email, emails=[u["email"]],
              batch=None if body.permanent else batch, counts=removed, watch=watch_of(removed, users, gone))
    msg = "Erased permanently. Payment records are kept as Deleted client." if body.permanent else "Moved to the 30-day trash. You can restore it until then."
    return DeleteOut(ok=True, batch=None if body.permanent else batch, permanent=body.permanent, groups=summary(removed), total=sum(removed.values()), message=msg)


# ---------- leads ----------
class LeadsDeleteIn(BaseModel):
    emails: List[str] = Field(default_factory=list, max_length=500)
    anonymous_ids: List[str] = Field(default_factory=list, max_length=1000)
    confirm: str = Field(default="", max_length=254)
    dry_run: bool = False


@router.post("/leads/delete", response_model=DeleteOut)
async def delete_leads(body: LeadsDeleteIn, admin=Depends(require_admin)):
    emails = sorted({e.strip().lower() for e in body.emails if e.strip()})
    if not emails and not body.anonymous_ids:
        raise HTTPException(422, "Pick at least one lead.")
    plan = await lead_plan(emails) if emails else {}
    if body.anonymous_ids:
        anon = {"_id": {"$in": body.anonymous_ids}, "email": None}
        plan["touchpoints"] = {"$or": [plan["touchpoints"], anon]} if "touchpoints" in plan else anon
    if body.dry_run:
        c = await counts_of(plan)
        return DeleteOut(ok=True, batch=None, permanent=False, groups=summary(c), total=sum(c.values()), message="Preview")
    single = len(emails) == 1 and not body.anonymous_ids
    if body.confirm.strip() != "DELETE" and not (single and body.confirm.strip().lower() == emails[0]):
        raise HTTPException(422, 'Type "DELETE" to confirm.' if not single else "Type the lead's email address or DELETE to confirm.")
    n = len(emails) + len(body.anonymous_ids)
    if single:
        label = f"Lead {emails[0]}"
    elif emails:
        label = f"{len(emails)} lead{'s' if len(emails) != 1 else ''}: {', '.join(emails[:3])}{' and more' if len(emails) > 3 else ''}"
    else:
        label = f"{n} anonymous attempt{'s' if n != 1 else ''}"
    if emails and body.anonymous_ids:
        label += f" and {len(body.anonymous_ids)} anonymous attempts"
    batch, removed, _, gone = await apply(plan, label, admin.email, False)
    await log("admin_deleted_leads", admin.email, emails=emails[:50], anonymous=len(body.anonymous_ids), batch=batch, counts=removed,
              watch=watch_of(removed, [], gone))
    what = f"{len(emails)} lead{'s' if len(emails) != 1 else ''}" if emails else f"{n} anonymous attempt{'s' if n != 1 else ''}"
    return DeleteOut(ok=True, batch=batch, permanent=False, groups=summary(removed), total=sum(removed.values()),
                     message=f"Moved {what} to the 30-day trash.")


@router.post("/leads/touchpoints/{tid}/delete", response_model=DeleteOut)
async def delete_touchpoint(tid: str, admin=Depends(require_admin)):
    """One timeline entry, e.g. a single contact form message. The lead itself stays if it has other entries."""
    t = await db.touchpoints.find_one({"_id": tid})
    if not t:
        raise HTTPException(404, "That entry is gone. Refresh the timeline.")
    plan = {"touchpoints": {"_id": tid}}
    key = t.get("key") or ""
    if key.startswith("contact:"):
        plan["leads"] = {"_id": oid(key.split(":", 1)[1])}
    batch, removed, _, gone = await apply(plan, f"{t.get('source', 'entry').capitalize()} entry for {t.get('email') or 'anonymous'}", admin.email, False)
    await log("admin_deleted_lead_entry", admin.email, emails=[t["email"]] if t.get("email") else [], batch=batch, counts=removed, watch=watch_of(removed, [], gone))
    return DeleteOut(ok=True, batch=batch, permanent=False, groups=summary(removed), total=sum(removed.values()), message="Entry moved to the 30-day trash.")


# ---------- messages ----------
class ContactMsg(BaseModel):
    id: str
    name: str
    email: str
    company: str
    message: str
    created_at: str


@router.get("/contact-messages", response_model=List[ContactMsg], dependencies=[Depends(require_admin)])
async def contact_messages():
    docs = await db.leads.find({"source": "contact"}).sort("created_at", -1).to_list(500)
    return [ContactMsg(id=str(d["_id"]), name=d.get("name") or "", email=d.get("email") or "", company=d.get("company") or "",
                       message=d.get("message") or "", created_at=d.get("created_at") or "") for d in docs]


class MessagesDeleteIn(BaseModel):
    message_ids: List[str] = Field(default_factory=list, max_length=1000)
    client_ids: List[str] = Field(default_factory=list, max_length=200)
    contact_ids: List[str] = Field(default_factory=list, max_length=500)


@router.post("/messages/delete", response_model=DeleteOut)
async def delete_messages(body: MessagesDeleteIn, admin=Depends(require_admin)):
    plan = {}
    ors = ([{"_id": {"$in": [oid(m) for m in body.message_ids]}}] if body.message_ids else []) + \
          ([{"client_id": {"$in": body.client_ids}}] if body.client_ids else [])
    if ors:
        plan["messages"] = {"$or": ors}
    if body.contact_ids:
        plan["leads"] = {"_id": {"$in": [oid(c) for c in body.contact_ids]}, "source": "contact"}
        plan["touchpoints"] = {"key": {"$in": [f"contact:{c}" for c in body.contact_ids]}}
    if not plan:
        raise HTTPException(422, "Pick at least one message.")
    n = len(body.message_ids) + len(body.contact_ids)
    who = [u.get("company") or u["email"] async for u in db.users.find(
        {"_id": {"$in": body.client_ids + await db.messages.distinct("client_id", {"_id": {"$in": [oid(m) for m in body.message_ids]}})}},
        {"company": 1, "email": 1})]
    who += await db.leads.distinct("email", plan["leads"]) if body.contact_ids else []
    k = len(body.client_ids)
    head = f"{k} message thread{'s' if k != 1 else ''}" if k else f"{n} message{'s' if n != 1 else ''}"
    label = f"{head}: {', '.join(who[:3])}{' and more' if len(who) > 3 else ''}" if who else head
    batch, removed, _, gone = await apply(plan, label, admin.email, False)
    await log("admin_deleted_messages", admin.email, batch=batch, counts=removed, watch=watch_of(removed, [], gone))
    total = removed.get("messages", 0) + removed.get("leads", 0)
    return DeleteOut(ok=True, batch=batch, permanent=False, groups=summary(removed), total=total,
                     message=f"Moved {total} message{'s' if total != 1 else ''} to the 30-day trash.")


# ---------- trash ----------
class Batch(BaseModel):
    batch: str
    label: str
    deleted_at: str
    by: Optional[str]
    mode: Optional[str]
    documents: int


@router.get("/trash/batches", response_model=List[Batch], dependencies=[Depends(require_admin)])
async def batches():
    out = []
    async for g in db.trash.aggregate([{"$group": {"_id": "$batch", "n": {"$sum": 1}, "at": {"$max": "$deleted_at"}, "by": {"$first": "$by"},
                                                    "mode": {"$first": "$mode"}, "label": {"$first": "$label"}}}, {"$sort": {"at": -1}}, {"$limit": 100}]):
        at = g["at"].isoformat() if isinstance(g["at"], datetime) else str(g["at"])
        out.append(Batch(batch=g["_id"] or "", label=g.get("label") or "Test data cleanup", deleted_at=at, by=g.get("by"), mode=g.get("mode"), documents=g["n"]))
    return out


@router.post("/trash/{batch}/restore", response_model=DeleteOut)
async def restore_batch(batch: str, admin=Depends(require_admin)):
    """Never drops a trash entry it couldn't put back: conflicts stay in the trash and are reported."""
    n, back, label, conflicts, users, emails = 0, {}, "", [], [], set()
    async for e in db.trash.find({"batch": batch}):
        label = e.get("label") or label
        try:
            await db[e["coll"]].insert_one(e["doc"])
        except Exception:
            if not await db[e["coll"]].find_one({"_id": e["doc"]["_id"]}, {"_id": 1}):
                conflicts.append(e["coll"])
                continue
        n += 1
        back[e["coll"]] = back.get(e["coll"], 0) + 1
        if e["coll"] == "users":
            users.append(e["doc"])
        if e["coll"] == "touchpoints" and e["doc"].get("email"):
            emails.add(e["doc"]["email"])
        await db.trash.delete_one({"_id": e["_id"]})
    if not n and not conflicts:
        raise HTTPException(404, "Nothing in the trash for that delete. It may have passed 30 days.")
    w = watch_of(back, users, len(emails))
    await log("admin_restored", admin.email, batch=batch, label=label, counts=back, conflicts=len(conflicts), watch={k: -v for k, v in w.items()})
    msg = f"Restored {n} record{'s' if n != 1 else ''}."
    if conflicts:
        msg += (f" {len(conflicts)} couldn't be restored because a record with the same address already exists"
                f"{' (the account email is in use again)' if 'users' in conflicts else ''}. They stay in the trash.")
    return DeleteOut(ok=not conflicts, batch=batch, permanent=False, groups=summary(back), total=n, message=msg)


class PurgeIn(BaseModel):
    confirm: str = Field(max_length=40)


@router.post("/trash/{batch}/purge", response_model=DeleteOut)
async def purge_batch(batch: str, body: PurgeIn, admin=Depends(require_admin)):
    if body.confirm.strip() != "PERMANENTLY DELETE":
        raise HTTPException(422, 'Type "PERMANENTLY DELETE" to erase this with no restore.')
    uids = [e["doc"]["_id"] async for e in db.trash.find({"batch": batch, "coll": "users"}, {"doc._id": 1})]
    res = await db.trash.delete_many({"batch": batch})
    if not res.deleted_count:
        raise HTTPException(404, "Nothing in the trash for that delete.")
    if uids:
        await anonymize(uids)
    await log("admin_purged", admin.email, batch=batch, documents=res.deleted_count)
    return DeleteOut(ok=True, batch=batch, permanent=True, groups=[], total=res.deleted_count, message="Erased permanently.")
