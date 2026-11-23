import os
import uuid
import secrets
import asyncio
import logging
from datetime import datetime, timezone, timedelta
from typing import List, Optional, Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from pymongo.errors import DuplicateKeyError

from core import db, now_iso, oid_or_404, current_month, EMAIL_RE, undash
from auth import require_client
from billing import email_limit_for, emails_used, cap_msg
from tool_catalog import in_trial
from models import User
from tools import tool_client, tools_access, write_step

followup_client = tool_client("lead-follow-up")
from mailer import send_email, render_html, MailError

logger = logging.getLogger("fieldwork.sequences")
APP_URL = os.environ["PUBLIC_BASE_URL"].rstrip("/")
INTERVAL = float(os.environ["SCHEDULER_INTERVAL_SECONDS"])
SEND_GAP = float(os.environ["SEND_MIN_INTERVAL_SECONDS"])

DUP = "That email is invalid or already enrolled"
LIMIT = "You've reached this month's email limit"
TURN_ON = "Switch the sequence On to enroll leads"
UNSUBSCRIBED = "You're unsubscribed."
BUSY = "We couldn't send the email right now. Try again in a minute."
RETRYING = "Retrying shortly"
BACKOFF = [60, 120, 240, 480, 900]  # transient retries: ~30 min total before it counts as a real attempt
UNIT = {"minutes": 60, "hours": 3600, "days": 86400}
RETRY_AFTER = timedelta(seconds=60)
STALE_SENDING = timedelta(minutes=5)
Unit = Literal["minutes", "hours", "days"]

router = APIRouter(prefix="/api/portal/sequences", tags=["follow-ups"])
leads = APIRouter(prefix="/api/portal/sequence-leads", tags=["follow-ups"])
public = APIRouter(prefix="/api", tags=["follow-ups"])


# ---------- models ----------
class StepIn(BaseModel):
    subject: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=5000)
    delay_value: int = Field(ge=0, le=365)
    delay_unit: Unit = "days"


class SequenceIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    steps: List[StepIn] = Field(min_length=1, max_length=4)


class StateIn(BaseModel):
    on: bool


class WriteIn(BaseModel):
    index: int = Field(ge=0, le=3)
    steps: List[StepIn] = Field(default_factory=list, max_length=4)
    delay_value: int = Field(default=1, ge=0, le=365)
    delay_unit: Unit = "days"
    hint: str = Field(default="", max_length=500)


class LeadIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: str = Field(max_length=254)
    company: str = Field(default="", max_length=160)
    start: bool = True


class PlanIn(BaseModel):
    email: str = Field(max_length=254)


class LeadStatusIn(BaseModel):
    status: Literal["Replied", "Stop"]


class TestOut(BaseModel):
    at: str
    to: str
    status: Literal["Sent", "Failed"]
    message_id: Optional[str] = None
    error: Optional[str] = None
    step: Optional[int] = None


class SequenceOut(BaseModel):
    id: str
    name: str
    on: bool
    steps: List[StepIn]
    last_test: Optional[TestOut] = None
    emails_used: int
    emails_limit: int
    limit_reached: bool
    leads: int
    timezone: str = ""


class StepStatus(BaseModel):
    index: int
    status: Literal["Scheduled", "Sent", "Failed", "Stopped"]
    due_at: Optional[str] = None
    sent_at: Optional[str] = None
    message_id: Optional[str] = None
    error: Optional[str] = None
    attempts: int = 0
    retrying: bool = False
    note: Optional[str] = None


class LeadOut(BaseModel):
    id: str
    sequence_id: str
    name: str
    email: str
    company: str
    source: str
    status: str
    created_at: str
    steps: List[StepStatus]
    last_reply: Optional[dict] = None


# ---------- helpers ----------
def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def iso(d) -> Optional[str]:
    if not d:
        return None
    if isinstance(d, datetime):
        return (d if d.tzinfo else d.replace(tzinfo=timezone.utc)).isoformat()
    return str(d)


def delay_of(step: dict) -> timedelta:
    return timedelta(seconds=int(step["delay_value"]) * UNIT[step["delay_unit"]])


DEFAULT_STEPS = [
    {"subject": "Thanks for getting in touch", "body": "Hi {first_name},\n\nThanks for reaching out. Just reply to this email with any questions and we'll get back to you.", "delay_value": 5, "delay_unit": "minutes"},
]


async def get_or_create(client_id: str) -> dict:
    doc = await db.sequences.find_one({"client_id": client_id})
    if not doc:
        now = now_iso()
        try:
            await db.sequences.insert_one({"client_id": client_id, "name": "New-lead follow-up", "on": False, "steps": DEFAULT_STEPS,
                                           "last_test": None, "created_at": now, "updated_at": now})
        except DuplicateKeyError:
            pass
        doc = await db.sequences.find_one({"client_id": client_id})
    return doc


async def owned_sequence(sid: str, client_id: str) -> dict:
    doc = await db.sequences.find_one({"_id": oid_or_404(sid), "client_id": client_id})
    if not doc:
        raise HTTPException(404, "Not found")
    return doc


async def seq_out(seq: dict, user_doc: dict) -> SequenceOut:
    used, cap = await emails_used(user_doc["_id"]), email_limit_for(user_doc)
    return SequenceOut(id=str(seq["_id"]), name=seq["name"], on=bool(seq.get("on")), steps=[StepIn(**s) for s in seq["steps"]],
                       last_test=TestOut(**seq["last_test"]) if seq.get("last_test") else None, emails_used=used, emails_limit=cap,
                       limit_reached=used >= cap, leads=await db.seq_leads.count_documents({"sequence_id": str(seq["_id"])}),
                       timezone=str(tz_of(user_doc)))


def tz_of(doc: dict) -> ZoneInfo:
    from business import profile_of
    try:
        return ZoneInfo(profile_of(doc).timezone or "America/Chicago")
    except Exception:
        return ZoneInfo("America/Chicago")


def local_label(t: datetime, tz: ZoneInfo) -> str:
    lt = t.astimezone(tz)
    return lt.strftime("%A, %B %-d at %-I:%M %p ") + (lt.tzname() or "")


async def plan_for(doc: dict, seq: dict, email: str) -> dict:
    """What enrolling this email would send and when, in the client's timezone. Writes nothing."""
    email = email.strip().lower()
    held = None
    if not EMAIL_RE.match(email):
        raise HTTPException(422, DUP)
    if not seq.get("on"):
        held = "Your sequence is Off. Turn it On to start follow-ups, or add the lead without follow-ups."
    elif await db.seq_leads.find_one({"client_id": doc["_id"], "email": email, "status": {"$ne": "Not started"}}, {"_id": 1}):
        held = "This email is already in your follow-ups, or it unsubscribed or was stopped. It won't be enrolled again."
    now, t, steps, tz = utcnow(), utcnow(), [], tz_of(doc)
    for i, s in enumerate(seq["steps"]):
        t = t + delay_of(s)
        steps.append({"step": i + 1, "when": "Right away" if t - now < timedelta(minutes=2) else local_label(t, tz)})
    first = steps[0]["when"]
    msg = held or (f"First email goes to {email} right away." if first == "Right away" else f"First email goes to {email} on {first}.")
    return {"held": held, "message": msg, "steps": [] if held else steps, "right_away": not held and first == "Right away",
            "note": None if held or len(steps) < 2 else "Later emails go out on these times if each one before it sends on time. Any reply stops the rest."}


def render(text: str, lead: dict) -> str:
    return undash(text.replace("{first_name}", lead.get("first_name") or "there").replace("{company}", lead.get("company") or "your business"))


async def log_send(client_id: str, kind: str, message_id: str, to: str):
    await db.email_log.insert_one({"client_id": client_id, "month": current_month(), "kind": kind, "message_id": message_id, "to": to, "at": now_iso()})


PENDING = {"$or": [{"status": {"$in": ["Scheduled", "Waiting"]}}, {"status": "Failed", "attempts": 1}]}


async def stop_lead(lead_id: str, status: str, reason: str):
    await db.seq_leads.update_one({"_id": lead_id}, {"$set": {"status": status, "updated_at": now_iso()}})
    await db.seq_sends.update_many({"lead_id": lead_id, **PENDING}, {"$set": {"status": "Stopped", "error": reason, "stopped_at": utcnow()}})


async def enroll(user_doc: dict, seq: dict, name: str, email: str, company: str, source: str, start: bool = True) -> dict:
    email = email.strip().lower()
    if not EMAIL_RE.match(email):
        raise HTTPException(422, DUP)
    now = now_iso()
    lead_id = "lead_" + secrets.token_hex(8)
    lead = {"_id": lead_id, "client_id": user_doc["_id"], "sequence_id": str(seq["_id"]), "name": name.strip(),
            "first_name": name.strip().split(" ")[0] if name.strip() else "", "email": email, "company": company.strip(),
            "source": source, "status": "Active" if start else "Not started", "unsub_token": secrets.token_urlsafe(24), "created_at": now, "updated_at": now}
    try:
        await db.seq_leads.insert_one(lead)
    except DuplicateKeyError:
        raise HTTPException(422, DUP)
    if start:
        await queue_steps(lead, seq)
    return lead


async def queue_steps(lead: dict, seq: dict):
    now = now_iso()
    due, base = [], utcnow()
    for i, step in enumerate(seq["steps"]):
        base = base + delay_of(step)
        due.append({"_id": f"{lead['_id']}_s{i}", "client_id": lead["client_id"], "sequence_id": str(seq["_id"]), "lead_id": lead["_id"],
                    "step_index": i, "status": "Scheduled" if i == 0 else "Waiting", "due_at": base, "attempts": 0, "message_id": None, "error": None, "created_at": now})
    await db.seq_sends.insert_many(due)


async def auto_enroll(client_id: str, name: str, email: str, source: str = "chatbot"):
    user_doc = await db.users.find_one({"_id": client_id})
    if not user_doc or not tools_access(user_doc, "lead-follow-up")[0]:
        return
    seq = await db.sequences.find_one({"client_id": client_id, "on": True})
    if not seq:
        return
    try:
        await enroll(user_doc, seq, name or "", email, "", source)
    except HTTPException as e:
        logger.info("Chatbot lead not enrolled for %s: %s", client_id, e.detail)


async def lead_out(lead: dict) -> LeadOut:
    sends = await db.seq_sends.find({"lead_id": lead["_id"]}).sort("step_index", 1).to_list(10)
    steps = []
    for s in sends:
        st = "Scheduled" if s["status"] in ("Sending", "Waiting") else s["status"]
        steps.append(StepStatus(index=s["step_index"], status=st, due_at=iso(s.get("due_at")), sent_at=iso(s.get("sent_at")),
                                message_id=s.get("message_id"), error=s.get("error"), attempts=s.get("attempts", 0),
                                retrying=s["status"] == "Failed" and s.get("attempts", 0) == 1,
                                note=RETRYING if st == "Scheduled" and s.get("transient_retries") else None))
    return LeadOut(id=lead["_id"], sequence_id=lead["sequence_id"], name=lead["name"], email=lead["email"], company=lead.get("company", ""),
                   source=lead["source"], status=lead["status"], created_at=lead["created_at"], steps=steps, last_reply=lead.get("last_reply"))


# ---------- routes ----------
@router.get("", response_model=List[SequenceOut])
async def list_sequences(doc: dict = Depends(followup_client)):
    return [await seq_out(await get_or_create(doc["_id"]), doc)]


@router.post("/plan")
async def enroll_plan(body: PlanIn, doc: dict = Depends(followup_client)):
    return await plan_for(doc, await get_or_create(doc["_id"]), body.email)


SAMPLE_LEAD = {"first_name": "Jordan", "company": "Smith Plumbing"}


@router.get("/{sid}/preview")
async def preview_steps(sid: str, doc: dict = Depends(followup_client)):
    seq = await owned_sequence(sid, doc["_id"])
    company = doc.get("company") or doc.get("name") or "our team"
    return [{"step": i + 1, "subject": render(s["subject"], SAMPLE_LEAD), "html": render_html(render(s["body"], SAMPLE_LEAD), company, f"{APP_URL}/unsubscribe/preview")}
            for i, s in enumerate(seq["steps"])]


@router.get("/{sid}", response_model=SequenceOut)
async def get_sequence(sid: str, user: User = Depends(require_client)):
    seq = await owned_sequence(sid, user.id)
    return await seq_out(seq, await db.users.find_one({"_id": user.id}))


@router.put("/{sid}", response_model=SequenceOut)
async def save_sequence(sid: str, body: SequenceIn, doc: dict = Depends(followup_client)):
    seq = await owned_sequence(sid, doc["_id"])
    steps = [s.model_dump() for s in body.steps]
    await db.sequences.update_one({"_id": seq["_id"]}, {"$set": {"name": body.name.strip(), "steps": steps, "updated_at": now_iso()}})
    await db.seq_sends.update_many({"sequence_id": sid, "step_index": {"$gte": len(steps)}, **PENDING},
                                   {"$set": {"status": "Stopped", "error": "Step removed from the sequence"}})
    return await seq_out(await db.sequences.find_one({"_id": seq["_id"]}), doc)


@router.post("/{sid}/state", response_model=SequenceOut)
async def set_state(sid: str, body: StateIn, doc: dict = Depends(followup_client)):
    seq = await owned_sequence(sid, doc["_id"])
    await db.sequences.update_one({"_id": seq["_id"]}, {"$set": {"on": body.on, "updated_at": now_iso()}})
    return await seq_out(await db.sequences.find_one({"_id": seq["_id"]}), doc)


@router.post("/{sid}/write")
async def write_for_me(sid: str, body: WriteIn, doc: dict = Depends(followup_client)):
    await owned_sequence(sid, doc["_id"])
    total = max(len(body.steps), body.index + 1)
    others = [s.subject for i, s in enumerate(body.steps) if i != body.index and s.subject.strip()]
    when = f"{body.delay_value} {body.delay_unit} after {'they inquire' if body.index == 0 else 'the previous email'}"
    subject, text, model, secs = await write_step(doc, body.index, total, when, others, body.hint)
    return {"subject": subject, "body": text, "model": model, "seconds": secs}


@router.post("/{sid}/test", response_model=SequenceOut)
async def send_test(sid: str, doc: dict = Depends(followup_client)):
    return await _send_test(sid, doc, 1)


@router.post("/{sid}/test/{n}", response_model=SequenceOut)
async def send_step_test(sid: str, n: int, doc: dict = Depends(followup_client)):
    return await _send_test(sid, doc, n)


async def _send_test(sid: str, doc: dict, n: int) -> SequenceOut:
    seq = await owned_sequence(sid, doc["_id"])
    if not 1 <= n <= len(seq["steps"]):
        raise HTTPException(404, "Step not found")
    if await emails_used(doc["_id"]) >= email_limit_for(doc):
        if in_trial(doc, "lead-follow-up"):
            raise HTTPException(402, cap_msg("lead-follow-up"))
        raise HTTPException(429, LIMIT)
    step = seq["steps"][n - 1]
    me = {"first_name": (doc.get("name") or "").split(" ")[0], "company": doc.get("company", "")}
    company = doc.get("company") or doc.get("name") or "our team"
    html = render_html(render(step["body"], me), company, f"{APP_URL}/unsubscribe/preview")
    rec = {"at": now_iso(), "to": doc["email"], "step": n}
    try:
        mid = await send_email(to=doc["email"], subject=f"[Test] {render(step['subject'], me)}", html=html, reply_to=doc["email"])
        await log_send(doc["_id"], "test", mid, doc["email"])
        rec |= {"status": "Sent", "message_id": mid, "error": None}
    except MailError as e:
        if e.transient:
            raise HTTPException(429, BUSY, headers={"Retry-After": "60"})
        rec |= {"status": "Failed", "message_id": None, "error": str(e)}
    await db.sequences.update_one({"_id": seq["_id"]}, {"$set": {"last_test": rec}})
    return await seq_out(await db.sequences.find_one({"_id": seq["_id"]}), doc)


@router.get("/{sid}/leads", response_model=List[LeadOut])
async def list_leads(sid: str, user: User = Depends(require_client)):
    await owned_sequence(sid, user.id)
    rows = await db.seq_leads.find({"sequence_id": sid, "client_id": user.id}).sort("created_at", -1).to_list(500)
    return [await lead_out(r) for r in rows]


@router.post("/{sid}/leads", response_model=LeadOut, status_code=201)
async def add_lead(sid: str, body: LeadIn, doc: dict = Depends(followup_client)):
    seq = await owned_sequence(sid, doc["_id"])
    if not EMAIL_RE.match(body.email.strip()):
        raise HTTPException(422, DUP)
    if body.start and not seq.get("on"):
        raise HTTPException(409, TURN_ON)
    return await lead_out(await enroll(doc, seq, body.name, body.email, body.company, "manual", start=body.start))


@leads.get("/{lid}", response_model=LeadOut)
async def get_lead(lid: str, user: User = Depends(require_client)):
    lead = await db.seq_leads.find_one({"_id": lid, "client_id": user.id})
    if not lead:
        raise HTTPException(404, "Not found")
    return await lead_out(lead)


@leads.post("/{lid}/start", response_model=LeadOut)
async def start_lead(lid: str, doc: dict = Depends(followup_client)):
    """Start follow-ups for a lead that was added without them. The plan is shown to the client first."""
    lead = await db.seq_leads.find_one({"_id": lid, "client_id": doc["_id"]})
    if not lead:
        raise HTTPException(404, "Not found")
    if lead["status"] != "Not started":
        raise HTTPException(409, "Follow-ups already started or stopped for this lead.")
    seq = await owned_sequence(lead["sequence_id"], doc["_id"])
    if not seq.get("on"):
        raise HTTPException(409, TURN_ON)
    res = await db.seq_leads.update_one({"_id": lid, "status": "Not started"}, {"$set": {"status": "Active", "updated_at": now_iso()}})
    if res.modified_count:
        await queue_steps(lead, seq)
    return await lead_out(await db.seq_leads.find_one({"_id": lid}))


@leads.post("/{lid}/status", response_model=LeadOut)
async def set_lead_status(lid: str, body: LeadStatusIn, user: User = Depends(require_client)):
    lead = await db.seq_leads.find_one({"_id": lid, "client_id": user.id})
    if not lead:
        raise HTTPException(404, "Not found")
    status = "Replied" if body.status == "Replied" else "Stopped"
    await stop_lead(lid, status, "Marked replied" if status == "Replied" else "Stopped by you")
    return await lead_out(await db.seq_leads.find_one({"_id": lid}))


@public.post("/unsubscribe/{token}")
async def unsubscribe(token: str):
    if token == "preview":
        return {"message": UNSUBSCRIBED, "preview": True}
    if token.startswith("tu_"):
        from triage_compose import unsubscribe_token
        return await unsubscribe_token(token)
    lead = await db.seq_leads.find_one({"unsub_token": token})
    if not lead:
        raise HTTPException(404, "That link isn't valid any more")
    if lead["status"] != "Unsubscribed":
        await stop_lead(lead["_id"], "Unsubscribed", "Unsubscribed")
    user = await db.users.find_one({"_id": lead["client_id"]}, {"company": 1, "name": 1})
    return {"message": UNSUBSCRIBED, "business": (user or {}).get("company") or (user or {}).get("name") or ""}


# ---------- scheduler ----------
def due_query(now: datetime) -> dict:
    return {"$or": [{"status": "Scheduled", "due_at": {"$lte": now}},
                    {"status": "Failed", "attempts": 1, "retry_at": {"$lte": now}},
                    {"status": "Sending", "claimed_at": {"$lte": now - STALE_SENDING}}]}


async def can_send(client_id: str) -> bool:
    user = await db.users.find_one({"_id": client_id})
    if not user or not tools_access(user, "lead-follow-up")[0]:
        return False
    if not await db.sequences.find_one({"client_id": client_id, "on": True}, {"_id": 1}):
        return False
    return await emails_used(client_id) < email_limit_for(user)


async def deliver(send: dict):
    lead = await db.seq_leads.find_one({"_id": send["lead_id"]})
    seq = await db.sequences.find_one({"_id": oid_or_404(send["sequence_id"])})
    if not lead or lead["status"] != "Active":
        await db.seq_sends.update_one({"_id": send["_id"]}, {"$set": {"status": "Stopped", "error": (lead or {}).get("status", "Lead removed")}})
        return
    if not seq or send["step_index"] >= len(seq["steps"]):
        await db.seq_sends.update_one({"_id": send["_id"]}, {"$set": {"status": "Stopped", "error": "Step removed from the sequence"}})
        return
    user = await db.users.find_one({"_id": send["client_id"]})
    step = seq["steps"][send["step_index"]]
    company = user.get("company") or user.get("name") or "our team"
    html = render_html(render(step["body"], lead), company, f"{APP_URL}/unsubscribe/{lead['unsub_token']}")
    tag = lead.get("reply_tag")
    if not tag:
        tag = secrets.token_hex(8)
        await db.seq_leads.update_one({"_id": lead["_id"]}, {"$set": {"reply_tag": tag}})
    from connect import address
    attempts = send.get("attempts", 0) + 1
    try:
        # Replies come back through our inbox so the sequence stops; the client gets every reply forwarded.
        mid = await send_email(to=lead["email"], subject=render(step["subject"], lead), html=html, reply_to=address("followup", tag),
                               idempotency_key=f"{send['_id']}-{attempts}")
    except MailError as e:
        tries = send.get("transient_retries", 0)
        if e.retry_at:
            await db.seq_sends.update_one({"_id": send["_id"], "claim": send["claim"]}, {"$set": {
                "status": "Scheduled", "due_at": e.retry_at, "error": str(e)}})
            return
        if e.transient and tries < len(BACKOFF):
            await db.seq_sends.update_one({"_id": send["_id"], "claim": send["claim"]}, {"$set": {
                "status": "Scheduled", "due_at": utcnow() + timedelta(seconds=BACKOFF[tries]), "transient_retries": tries + 1,
                "error": RETRYING, "last_transient_error": str(e)}})
            logger.info("Follow-up %s deferred (%s), transient retry %s", send["_id"], e, tries + 1)
            raise
        upd = {"status": "Failed", "attempts": attempts, "error": str(e), "failed_at": utcnow()}
        if attempts < 2:
            upd["retry_at"] = utcnow() + RETRY_AFTER
        await db.seq_sends.update_one({"_id": send["_id"], "claim": send["claim"]}, {"$set": upd})
        logger.warning("Follow-up %s failed (attempt %s): %s", send["_id"], attempts, e)
        if attempts >= 2:
            await release_next(lead, seq, send["step_index"], utcnow())
        return
    sent_at = utcnow()
    await db.seq_sends.update_one({"_id": send["_id"], "claim": send["claim"]}, {"$set": {"status": "Sent", "sent_at": sent_at, "message_id": mid, "attempts": attempts, "error": None, "last_transient_error": None}})
    await log_send(send["client_id"], "sequence", mid, lead["email"])
    await release_next(lead, seq, send["step_index"], sent_at)


async def handle_reply(tag: str, m: dict) -> dict:
    """A lead replied to a follow-up: stop the rest of their sequence, keep the reply, and forward it to the client."""
    from replies import first_time, reply_of, tell_client
    lead = await db.seq_leads.find_one({"reply_tag": tag})
    if not lead:
        return {"action": "ignored", "reason": "unknown follow-up"}
    if not await first_time("seq_replies", m["message_id"], lead_id=lead["_id"], client_id=lead["client_id"]):
        return {"action": "duplicate"}
    reply = reply_of(m)
    await db.seq_leads.update_one({"_id": lead["_id"]}, {"$set": {"last_reply": reply, "updated_at": now_iso()}})
    if lead["status"] == "Active":
        await stop_lead(lead["_id"], "Replied", "Lead replied")
    doc = await db.users.find_one({"_id": lead["client_id"]})
    who = lead.get("name") or lead["email"]
    await tell_client(doc, reply, kind="lead_reply", who=who, path="/portal/tools/follow-ups", button="Open your follow-ups",
                      notice=f"{who} replied to your follow-up. Their remaining emails are stopped.",
                      intro=f"{who} ({reply['from']}) replied to your follow-up email. We stopped the rest of their sequence. "
                            "Reply to this email to answer them directly.")
    return {"action": "followup_reply", "client_id": doc["_id"], "lead_id": lead["_id"]}


async def release_next(lead: dict, seq: dict, index: int, done_at: datetime):
    # Step N becomes claimable only once step N-1 is finished (Sent or finally Failed).
    nxt = index + 1
    if nxt < len(seq["steps"]):
        await db.seq_sends.update_one({"lead_id": lead["_id"], "step_index": nxt, "status": "Waiting"},
                                      {"$set": {"status": "Scheduled", "due_at": done_at + delay_of(seq["steps"][nxt])}})
    elif not await db.seq_sends.count_documents({"lead_id": lead["_id"], **PENDING}):
        await db.seq_leads.update_one({"_id": lead["_id"], "status": "Active"}, {"$set": {"status": "Completed", "updated_at": now_iso()}})


class Scheduler:
    def __init__(self):
        self.stopping = False
        self.task: Optional[asyncio.Task] = None
        self.last_send = 0.0
        self.cooldown_until = 0.0
        self.busy_streak = 0
        self.extra = []  # other send queues (Invoice Chaser) sharing pacing and cooldown

    async def pace(self):
        # Global rate limit: at most one send every SEND_GAP seconds.
        loop = asyncio.get_running_loop()
        while not self.stopping and loop.time() < self.last_send + SEND_GAP:
            await asyncio.sleep(0.25)
        self.last_send = loop.time()

    async def tick(self):
        loop = asyncio.get_running_loop()
        if loop.time() < self.cooldown_until:
            return
        now = utcnow()
        for cid in await db.seq_sends.distinct("client_id", due_query(now)):
            while not self.stopping and await can_send(cid):
                await self.pace()
                if self.stopping:
                    return
                claim = uuid.uuid4().hex
                send = await db.seq_sends.find_one_and_update(
                    {"client_id": cid, **due_query(utcnow())},
                    {"$set": {"status": "Sending", "claimed_at": utcnow(), "claim": claim}},
                    sort=[("due_at", 1)], return_document=True)
                if not send:
                    break
                try:
                    await deliver(send)
                    self.busy_streak = 0
                except MailError:
                    wait = min(60 * 2 ** self.busy_streak, 300)
                    self.busy_streak += 1
                    self.cooldown_until = loop.time() + wait
                    logger.info("Email service busy; scheduler cooling down for %ss", wait)
                    return
                except Exception:
                    logger.exception("Follow-up delivery crashed for %s", send["_id"])
            if self.stopping:
                return

    async def run(self):
        while not self.stopping:
            try:
                await self.tick()
                for fn in self.extra:
                    await fn(self)
            except Exception:
                logger.exception("Scheduler tick failed")
            for _ in range(int(INTERVAL * 4)):
                if self.stopping:
                    return
                await asyncio.sleep(0.25)

    def start(self):
        self.task = asyncio.create_task(self.run())

    async def stop(self):
        self.stopping = True
        if self.task:
            try:
                await asyncio.wait_for(self.task, timeout=20)
            except asyncio.TimeoutError:
                logger.warning("Scheduler did not stop in time")


scheduler = Scheduler()


async def ensure_sequence_indexes():
    await db.sequences.create_index("client_id", unique=True)
    await db.seq_leads.create_index([("client_id", 1), ("email", 1)], unique=True)
    await db.seq_leads.create_index("unsub_token", unique=True)
    await db.seq_leads.create_index("sequence_id")
    await db.seq_leads.create_index("reply_tag", sparse=True)
    await db.seq_sends.create_index([("lead_id", 1), ("step_index", 1)], unique=True)
    await db.seq_sends.create_index([("status", 1), ("due_at", 1)])
    await db.email_log.create_index([("client_id", 1), ("month", 1)])
    # Migrate pre-ordering rows: a later step stays Waiting until its previous step is finished.
    async for s in db.seq_sends.find({"status": "Scheduled", "step_index": {"$gt": 0}}, {"lead_id": 1, "step_index": 1}):
        prev = await db.seq_sends.find_one({"lead_id": s["lead_id"], "step_index": s["step_index"] - 1}, {"status": 1, "attempts": 1})
        if prev and not (prev["status"] == "Sent" or (prev["status"] == "Failed" and prev.get("attempts", 0) >= 2)):
            await db.seq_sends.update_one({"_id": s["_id"], "status": "Scheduled"}, {"$set": {"status": "Waiting"}})
