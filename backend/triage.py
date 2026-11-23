"""Support Triage: private forwarding address, classification + grounded draft, dashboard, replies, urgent alerts, daily digest."""
import asyncio
import json
import logging
import re
import secrets
import uuid
from datetime import datetime, timezone, timedelta
from html import escape as esc
from typing import Optional, Literal, List
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from auth import require_admin
from billing import record_usage, tool_usage, cap_msg
from business import profile_of, deliver, send_failed, PUBLIC_BASE
from core import db, now_iso, current_month, undash, env
from mailer import MailError
from tool_catalog import tool_active, in_trial, TRIAL_CAPS, BY_SLUG
from tools import tool_client, llm, model_of, voice_of, voiced_json, SELF_REF
from triage_thread import reply_headers, legacy_entry

logger = logging.getLogger("fieldwork.triage")
SLUG = "support-triage"
router = APIRouter(prefix="/api/portal/triage", tags=["triage"])
admin = APIRouter(prefix="/api/admin/triage", tags=["admin"], dependencies=[Depends(require_admin)])
triage_client = tool_client(SLUG)
CATEGORIES = ["Urgent", "Billing", "Question", "Complaint", "Sales lead", "Other"]
PRIORITIES = ["High", "Normal", "Low"]
MSG_BLANKS = "Fill in the [To confirm] parts before sending."
CONFIRM = re.compile(r"\[to confirm", re.I)
POINT = re.compile(r"\[to confirm:?\s*([^\]]*)\]", re.I)
NO_REPLY = "No reply needed"
STATUSES = ["Open", "Done", NO_REPLY]

# ---------- automated mail ----------
OWN_SUBJ = re.compile(r"^\s*(?:(?:fwd?|fw)\s*:\s*)*(?:renewal desk|support digest|your support inbox today|weekly ops report|fieldwork (?:digest|daily|weekly))", re.I)
AUTO_LOCAL = re.compile(r"^(?:no-?reply[\w.-]*|[\w.-]*[-_.]no-?reply|do-?not-?reply|donotreply|newsletters?|news|marketing|notifications?|notify|mailer|bounces?|dmarc[\w.-]*|postmaster|digest)$")
REPORT_SUBJ = re.compile(r"\bdmarc\b|report domain:|aggregate report|delivery status notification|undeliverable:|tls report", re.I)
MARKETING = re.compile(r"(?:click|tap) here to unsubscribe|unsubscribe here|to unsubscribe,? (?:click|visit|tap)|to stop receiving (?:these|our) emails|"
                       r"manage (?:your )?(?:email )?preferences|you(?:'re| are) receiving this (?:email )?because|view (?:this email )?in (?:your|a) browser", re.I)


def auto_reason(m: dict, hints: Optional[dict] = None) -> Optional[str]:
    """Why a message is automated, or None. Only clear signals count, so ambiguous mail from people stays Open."""
    h = hints or {}
    subj, body = m.get("subject") or "", (m.get("body") or "")[:20000]
    local = (m.get("from_email") or "").lower().split("@")[0]
    if h.get("fieldwork") or OWN_SUBJ.search(subj):
        return "Fieldwork notification"
    if h.get("report") or REPORT_SUBJ.search(subj) or local.startswith("dmarc"):
        return "Delivery or DMARC report"
    if any(AUTO_LOCAL.match(p) for p in local.split("+") if p):
        return "No-reply or newsletter sender"
    if h.get("bulk") or MARKETING.search(body):
        return "Newsletter or marketing"
    if h.get("auto"):
        return "Automatic reply"
    return None


async def rules_of(doc: dict) -> dict:
    return (await settings_of(doc)).get("rules") or {}


def support_domain() -> str:
    addr = env("EMAIL_FROM_ADDRESS") or "hello@fieldworkopsdesk.com"
    return addr.split("@")[1]


def address_of(tag: str) -> str:
    return f"support+{tag}@{support_domain()}"


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", (s or "client").lower())[:16] or "client"


async def settings_of(doc: dict) -> dict:
    st = await db.triage_settings.find_one({"_id": doc["_id"]})
    if not st:
        st = {"_id": doc["_id"], "tag": f"{_slug(profile_of(doc).business_name)}-{secrets.token_hex(2)}", "alerts_on": True, "created_at": now_iso()}
        try:
            await db.triage_settings.insert_one(st)
        except Exception:
            st = await db.triage_settings.find_one({"_id": doc["_id"]})
    return st


def label_of(doc: dict) -> str:
    return f"Fieldwork Triage/{re.sub(r'[^A-Za-z0-9 &.-]+', '', profile_of(doc).business_name).strip()[:60] or doc['_id'][:8]}"


# ---------- grounding ----------
AMOUNT = re.compile(r"[$€£]\s?\d[\d,]*(?:\.\d+)?|\b\d[\d,]*(?:\.\d+)?\s?(?:%|percent|dollars|usd)\b", re.I)
CONTACT = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}|https?://\S+|\+?\d[\d\s().-]{7,}\d")
DATEISH = re.compile(r"\b(?:within|in)\s+\d+\s+(?:hours?|days?|business days?|weeks?)\b|\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?\s+\d{1,2}\b", re.I)


def ground(draft: str, context: str) -> str:
    """Replace amounts, contact details and promised dates/turnarounds that aren't in the email or the client's own material."""
    low = context.lower()
    norm = lambda s: re.sub(r"[\s().-]", "", s.lower())  # noqa: E731
    ctx_norm = norm(context)

    def fix(kind):
        def f(m):
            v = m.group(0)
            return v if (v.lower() in low or norm(v) in ctx_norm) else f"[To confirm: {kind}]"
        return f
    draft = AMOUNT.sub(fix("amount"), draft)
    draft = CONTACT.sub(fix("contact detail"), draft)
    return DATEISH.sub(fix("timing"), draft)


async def knowledge(doc: dict, query: str) -> str:
    from chatbot import select_knowledge, Page
    faqs = await db.faqs.find({"client_id": doc["_id"]}).to_list(200)
    bot = await db.bots.find_one({"client_id": doc["_id"]}) or {}
    pages = [Page(**p) for p in bot.get("pages", [])]
    faq_txt = "\n".join(f"Q: {f['question']}\nA: {f['answer']}" for f in faqs)
    return f"{faq_txt}\n{select_knowledge(pages, query, 5000) if pages else ''}".strip()


def biz_of(doc: dict) -> str:
    prof = profile_of(doc)
    return f"Business: {prof.business_name}\nEmail: {prof.email or doc['email']}\nPhone: {prof.phone or ''}\nAddress: {prof.address or ''}"


def rules_text(rules: dict, category: Optional[str]) -> str:
    if category:
        r = rules.get(category)
        return f"\n\nThe business's saved rule for {category} emails. The draft MUST follow it:\n{r}" if r else ""
    have = {c: r for c, r in rules.items() if r}
    if not have:
        return ""
    return "\n\nThe business's saved reply rules by category. The draft MUST follow the rule for the category you choose:\n" + \
        "\n".join(f"- {c}: {r}" for c, r in have.items())


def used_rule(rules: dict, category: str) -> Optional[dict]:
    return {"category": category, "text": rules[category]} if rules.get(category) else None


async def classify(doc: dict, m: dict, category: Optional[str] = None, force_reply: bool = False) -> dict:
    prof = profile_of(doc)
    kb = await knowledge(doc, f"{m['subject']} {m['body'][:500]}")
    biz = biz_of(doc)
    rules = await rules_of(doc)
    fixed = f"\nThis email's category is fixed as {category}. Return it unchanged." if category else ""
    if force_reply:
        fixed += "\nThe owner has decided this email needs a reply. Always write a short, polite reply to the sender in the draft, never an empty draft or a note about not replying."
    system = ("You triage a small business's support inbox and draft replies in its voice. Use only facts from the email, the business details and the "
              "business knowledge given. Never invent prices, refunds, discounts, policies, dates, turnaround times or contact details; write "
              "[To confirm: what is needed] for anything the business must fill in. Never promise anything. Never mention being an AI. "
              "Never use em dashes or en dashes. Reply with one JSON object only.")
    prompt = f"""{biz}

Business knowledge (FAQs and website):
{kb or '(none)'}

Email from {m['from_name'] or m['from_email']} <{m['from_email']}>
Subject: {m['subject']}
\"\"\"{m['body'][:6000]}\"\"\"

Categories: {CATEGORIES}. Urgent = something broken or time-critical now; Sales lead = wants to buy or get a quote, or is pitching or selling
something to the business (vendors, suppliers, agencies, partnership offers); Complaint = unhappy;
Billing = invoices, charges, payments; Question = how/when/what; Other = newsletters, notifications, spam.
Priority: High for Urgent and angry complaints, Low for Other, otherwise Normal.{fixed}{rules_text(rules, category)}
Reply as: {{"category": "...", "priority": "...", "summary": "one line under 120 characters describing only what the customer wants, never what is missing from the knowledge", "draft": "the reply email body"}}"""
    try:
        j = await voiced_json(doc, system, prompt, business=prof.business_name)
        cat = category or (j.get("category") if j.get("category") in CATEGORIES else "Other")
        pri = j.get("priority") if j.get("priority") in PRIORITIES else "Normal"
        draft = undash(str(j.get("draft") or ""))[:6000]
        if SELF_REF.search(draft):
            draft = ""
        if force_reply and (not draft.strip() or re.match(r"\s*no reply needed", draft, re.I)):
            raise ValueError("empty forced reply")
        context = "\n".join([biz, kb, m["subject"], m["body"]])
        return {"category": cat, "priority": pri, "summary": undash(str(j.get("summary") or m["subject"]))[:200], "draft": ground(draft, context),
                "rule_used": used_rule(rules, cat), "error": None}
    except Exception as e:
        logger.warning("Triage model call failed: %s", e)
        return {"category": category or "Other", "priority": "Normal", "summary": m["subject"][:200], "draft": "", "rule_used": None,
                "error": "Couldn't draft a reply. Write one or try again."}


async def over_cap(doc: dict) -> bool:
    if in_trial(doc, SLUG):
        return await tool_usage(doc, SLUG) >= TRIAL_CAPS[SLUG]["emails"]
    used = await db.triage_msgs.count_documents({"client_id": doc["_id"], "processed": True, "month": current_month(), "auto": {"$ne": True}})
    return used >= BY_SLUG[SLUG]["limits"]["emails"]


async def process(doc: dict, m: dict, hints: Optional[dict] = None) -> dict:
    """m: message_id, from_name, from_email, subject, received_at, body, attachments. Idempotent by Message-ID per client."""
    if await db.triage_msgs.find_one({"client_id": doc["_id"], "message_id": m["message_id"]}):
        return {"action": "duplicate"}
    rec = {"_id": uuid.uuid4().hex, "client_id": doc["_id"], **m, "created_at": now_iso(), "month": current_month()}
    if not tool_active(doc, SLUG) or doc.get("suspended"):
        return {"action": "unmatched"}
    from triage_thread import match_thread, attach_answer, OOO_SUBJ
    ooo = bool((hints or {}).get("ooo")) or bool(OOO_SUBJ.search(m.get("subject") or ""))
    hit = await match_thread(doc, m)
    if hit:
        return await attach_answer(doc, hit, m, ooo)
    if (hints or {}).get("ooo"):
        return {"action": "ignored", "reason": "auto-reply"}
    why = auto_reason(m, hints)
    if why:
        try:
            await db.triage_msgs.insert_one({**rec, "status": NO_REPLY, "processed": True, "auto": True, "auto_reason": why, "category": "Other",
                                             "priority": "Low", "summary": m["subject"][:200], "draft": ""})
        except Exception:
            return {"action": "duplicate"}
        return {"action": "triaged", "id": rec["_id"], "category": "Other", "priority": "Low", "status": NO_REPLY}
    if await over_cap(doc):
        from events import note
        await note("cap_hit", slug=SLUG, client_id=doc["_id"])
        await db.triage_msgs.insert_one({**rec, "status": "Over limit", "processed": False, "category": "", "priority": "", "summary": "", "draft": ""})
        return {"action": "over_cap", "id": rec["_id"]}
    rec |= {"status": "Open", "processed": True, **await classify(doc, m)}
    try:
        await db.triage_msgs.insert_one(rec)
    except Exception:
        return {"action": "duplicate"}
    await record_usage(doc, SLUG)
    st = await settings_of(doc)
    if st.get("alerts_on", True) and (rec["priority"] == "High" or rec["category"] == "Urgent"):
        asyncio.get_running_loop().create_task(urgent_alert(doc, rec))
    return {"action": "triaged", "id": rec["_id"], "category": rec["category"], "priority": rec["priority"]}


async def urgent_alert(doc: dict, r: dict):
    from trial import branded_email
    html, text = branded_email("Urgent", f"Urgent support email: {r['subject'][:80]}", doc.get("name") or "",
                               [f"From {r['from_name'] or r['from_email']}: {r['summary']}", "A draft reply is ready for you to check."],
                               ("Open the message", f"{PUBLIC_BASE}/portal/triage?open={r['_id']}"))
    try:
        await deliver(to=doc["email"], subject=f"Urgent: {r['subject'][:90]}", html=html, text=text, idempotency_key=f"triage-alert-{r['_id']}")
        await db.triage_msgs.update_one({"_id": r["_id"]}, {"$set": {"alerted_at": now_iso()}})
    except MailError as e:
        logger.warning("Urgent alert not sent: %s", e)


# ---------- daily digest ----------
async def digest(doc: dict, force: bool = False) -> dict:
    day = datetime.now(ZoneInfo(profile_of(doc).timezone)).date().isoformat()
    key = f"{doc['_id']}:{day}"
    if not force:
        try:
            await db.triage_digests.insert_one({"_id": key, "at": now_iso()})
        except Exception:
            return {"sent": False, "message": "Already sent today"}
    since = (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat()
    rows = await db.triage_msgs.find({"client_id": doc["_id"], "processed": True, "created_at": {"$gte": since}, "status": {"$ne": NO_REPLY}}).to_list(2000)
    if not rows:
        return {"sent": False, "message": "No messages in the last 24 hours"}
    counts = {c: sum(1 for r in rows if r["category"] == c) for c in CATEGORIES}
    urgent = await db.triage_msgs.find({"client_id": doc["_id"], "status": "Open", "$or": [{"category": "Urgent"}, {"priority": "High"}]}).sort("created_at", -1).to_list(10)
    from trial import branded_email
    paras = [f"{len(rows)} support email{'s' if len(rows) != 1 else ''} in the last 24 hours: " + ", ".join(f"{c} {n}" for c, n in counts.items() if n) + "."]
    paras += [f"Open and urgent: {u['subject'][:80]} (from {u['from_name'] or u['from_email']}). {PUBLIC_BASE}/portal/triage?open={u['_id']}" for u in urgent] or ["No open urgent items."]
    html, text = branded_email("Daily digest", "Your support inbox today", doc.get("name") or "", paras, ("Open Support Triage", f"{PUBLIC_BASE}/portal/triage"))
    try:
        mid = await deliver(to=doc["email"], subject=f"Support digest: {len(rows)} new, {len(urgent)} urgent open", html=html, text=text,
                            idempotency_key=f"digest-{key}{'-f' + uuid.uuid4().hex[:6] if force else ''}")
    except MailError as e:
        if not force:
            await db.triage_digests.delete_one({"_id": key})
        return {"sent": False, "message": str(e), "counts": counts}
    return {"sent": True, "message_id": mid, "counts": counts, "urgent_open": len(urgent), "total": len(rows)}


async def triage_loop():
    while True:
        try:
            now = datetime.now(timezone.utc)
            for doc in await db.users.find({"role": "client"}).to_list(5000):
                if not tool_active(doc, SLUG) or doc.get("suspended"):
                    continue
                local = now.astimezone(ZoneInfo(profile_of(doc).timezone))
                if local.hour >= 8 and not await db.triage_digests.find_one({"_id": f"{doc['_id']}:{local.date().isoformat()}"}):
                    await digest(doc)
        except Exception:
            logger.exception("Triage digest loop failed")
        await asyncio.sleep(60)


# ---------- portal ----------
class MsgOut(BaseModel):
    id: str
    from_name: str
    from_email: str
    subject: str
    received_at: str
    body: str
    attachments: List[str] = []
    category: str
    priority: str
    summary: str
    draft: str
    status: str
    error: Optional[str] = None
    replied_at: Optional[str] = None
    notes: str = ""
    rule_used: Optional[dict] = None
    auto_reason: Optional[str] = None
    thread: List[dict] = []
    marker: Optional[str] = None
    outbound: bool = False


def out(r: dict) -> MsgOut:
    from triage_thread import thread_of, marker_of
    return MsgOut(id=r["_id"], **{k: r.get(k) or ("" if k not in ("attachments",) else []) for k in
                                   ("from_name", "from_email", "subject", "received_at", "body", "attachments", "category", "priority", "summary", "draft", "status", "notes")},
                  error=r.get("error"), replied_at=r.get("replied_at"), rule_used=r.get("rule_used"), auto_reason=r.get("auto_reason"),
                  thread=[{k: v for k, v in e.items() if k not in ("reply_to", "bounce_detail")} for e in thread_of(r)], marker=marker_of(r),
                  outbound=bool(r.get("outbound")))


class PatchIn(BaseModel):
    category: Optional[Literal["Urgent", "Billing", "Question", "Complaint", "Sales lead", "Other"]] = None
    priority: Optional[Literal["High", "Normal", "Low"]] = None
    draft: Optional[str] = Field(default=None, max_length=8000)
    status: Optional[Literal["Open", "Done", "No reply needed"]] = None


class ReplyIn(BaseModel):
    draft: str = Field(min_length=1, max_length=8000)
    confirm_anyway: bool = False


class SetupIn(BaseModel):
    alerts_on: bool


@router.get("/setup")
async def get_setup(doc: dict = Depends(triage_client)):
    st = await settings_of(doc)
    used = await tool_usage(doc, SLUG)
    cap = TRIAL_CAPS[SLUG]["emails"] if in_trial(doc, SLUG) else BY_SLUG[SLUG]["limits"]["emails"]
    blocked = await db.triage_msgs.count_documents({"client_id": doc["_id"], "status": "Over limit"})
    return {"address": address_of(st["tag"]), "alerts_on": st.get("alerts_on", True), "forwarding": st.get("forwarding"), "used": used, "cap": cap,
            "over_cap": await over_cap(doc), "cap_message": cap_msg(SLUG) if in_trial(doc, SLUG) else "You've reached this month's 2,000 support emails.",
            "held": blocked, "label": label_of(doc), "timezone": profile_of(doc).timezone, "copy_email": profile_of(doc).email or doc["email"]}


@router.put("/setup")
async def put_setup(body: SetupIn, doc: dict = Depends(triage_client)):
    await settings_of(doc)
    await db.triage_settings.update_one({"_id": doc["_id"]}, {"$set": {"alerts_on": body.alerts_on}})
    return await get_setup(doc)


@router.get("/messages", response_model=List[MsgOut])
async def list_msgs(category: str = "", priority: str = "", status: str = "", q: str = "", doc: dict = Depends(triage_client)):
    f = {"client_id": doc["_id"]}
    if category:
        f["category"] = category
    if priority:
        f["priority"] = priority
    f["status"] = status if status else {"$ne": NO_REPLY}
    if q.strip():
        rx = {"$regex": re.escape(q.strip()), "$options": "i"}
        f["$or"] = [{"from_email": rx}, {"from_name": rx}, {"subject": rx}, {"summary": rx}]
    return [out(r) for r in await db.triage_msgs.find(f).sort("received_at", -1).to_list(500)]


async def owned(mid: str, cid: str) -> dict:
    r = await db.triage_msgs.find_one({"_id": mid, "client_id": cid})
    if not r:
        raise HTTPException(404, "Message not found")
    return r


@router.get("/messages/{mid}", response_model=MsgOut)
async def get_msg(mid: str, doc: dict = Depends(triage_client)):
    return out(await owned(mid, doc["_id"]))


@router.patch("/messages/{mid}", response_model=MsgOut)
async def patch_msg(mid: str, body: PatchIn, doc: dict = Depends(triage_client)):
    await owned(mid, doc["_id"])
    upd = {k: v for k, v in body.model_dump().items() if v is not None}
    if upd:
        r = await owned(mid, doc["_id"])
        if "draft" in upd and r.get("replied_at") and r.get("legacy_text") is None and not any(e["kind"] == "sent" for e in r.get("thread") or []):
            upd["legacy_text"] = r.get("draft") or ""
        if upd.get("status") == "Done":
            upd["new_reply"] = False
        await db.triage_msgs.update_one({"_id": mid}, {"$set": {**upd, "updated_at": now_iso()}})
    return out(await owned(mid, doc["_id"]))


@router.post("/messages/{mid}/reply", response_model=MsgOut)
async def reply(mid: str, body: ReplyIn, doc: dict = Depends(triage_client)):
    r = await owned(mid, doc["_id"])
    if CONFIRM.search(body.draft) and not body.confirm_anyway:
        raise HTTPException(422, MSG_BLANKS)
    if r.get("status") == "Over limit":
        raise HTTPException(422, "This email wasn't processed because the allowance was used up.")
    prof = profile_of(doc)
    st = await settings_of(doc)
    base = re.sub(r"^\s*(?:re\s*:\s*)+", "", r["subject"], flags=re.I).strip()
    subj = f"Re: {base}"
    latest, thread = reply_headers(r)
    to = r["from_email"]
    copy_to = prof.email or doc["email"]
    bcc = copy_to if copy_to and copy_to.lower() != to.lower() else None
    reply_to = address_of(st["tag"])
    paras = [p for p in re.split(r"\n\s*\n", body.draft.strip()) if p.strip()]
    html = "".join(f'<p style="margin:0 0 14px 0;font-family:Arial,sans-serif;font-size:15px;line-height:1.55">{esc(p).replace(chr(10), "<br>")}</p>' for p in paras)
    import hashlib
    key = f"triage-reply-{mid}-{hashlib.sha1(body.draft.encode()).hexdigest()[:10]}-{(r.get('reply_count') or 0)}"
    try:
        smid = await deliver(to=to, subject=subj, html=html, text=body.draft, from_name=prof.business_name,
                             reply_to=reply_to, idempotency_key=key, headers=thread, bcc=bcc)
    except MailError as e:
        raise send_failed(e)
    at = now_iso()
    entry = {"id": uuid.uuid4().hex, "kind": "sent", "to": to, "bcc": bcc, "reply_to": reply_to, "subject": subj, "text": body.draft, "message_id": smid,
             "in_reply_to": latest, "sent_at": at, "status": "Sent"}
    push = [legacy_entry(r), entry] if r.get("replied_at") and not any(e["kind"] == "sent" for e in r.get("thread") or []) else [entry]
    await db.triage_msgs.update_one({"_id": mid}, {"$set": {"draft": "", "notes": "", "status": "Done", "replied_at": at, "reply_message_id": smid,
                                                            "reply_subject": subj, "reply_headers": thread, "new_reply": False},
                                                   "$push": {"thread": {"$each": push}}, "$inc": {"reply_count": 1}})
    return out(await owned(mid, doc["_id"]))


@router.post("/messages/{mid}/redraft", response_model=MsgOut)
async def redraft(mid: str, doc: dict = Depends(triage_client)):
    r = await owned(mid, doc["_id"])
    if await over_cap(doc):
        raise HTTPException(422, "This month's support email allowance is used up, so we can't redraft.")
    c = await classify(doc, r, category=r.get("category") or None, force_reply=True)
    if c.get("error"):
        raise HTTPException(503, "Could not redraft the reply. Your draft is unchanged. Try again.")
    await record_usage(doc, SLUG)
    await db.triage_msgs.update_one({"_id": mid}, {"$set": {"draft": c["draft"], "summary": c["summary"], "error": None, "rule_used": c["rule_used"],
                                                            "updated_at": now_iso()}})
    return out(await owned(mid, doc["_id"]))


# ---------- admin test hooks ----------
class InjectIn(BaseModel):
    raw: str = Field(min_length=10, max_length=3_000_000)


@admin.post("/inject")
async def inject(body: InjectIn):
    """Runs a raw RFC822 email through the exact pipeline the IMAP reader uses."""
    from inbound import ingest
    return await ingest(body.raw.encode("utf-8", "surrogateescape"), source="test")


@admin.post("/digest/{cid}")
async def run_digest(cid: str):
    doc = await db.users.find_one({"_id": cid})
    if not doc or not tool_active(doc, SLUG):
        raise HTTPException(404, "Client not found or tool not active")
    return await digest(doc, force=True)


@admin.get("/unmatched")
async def unmatched():
    return await db.triage_unmatched.find({}, {"_id": 0, "raw": 0}).sort("at", -1).to_list(100)


async def ensure_triage_indexes():
    await db.triage_msgs.create_index([("client_id", 1), ("message_id", 1)], unique=True)
    await db.triage_msgs.create_index([("client_id", 1), ("received_at", -1)])
    await db.triage_settings.create_index("tag", unique=True)
    await db.triage_msgs.create_index("thread.message_id", sparse=True)
    await db.triage_msgs.create_index("reply_message_id", sparse=True)
    await db.trash.create_index([("client_id", 1), ("coll", 1)])
