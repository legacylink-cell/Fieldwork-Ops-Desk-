"""Support Triage "New email": compose, AI draft, per-recipient preview, test send and personalized one-by-one sends that thread like replies."""
import asyncio
import html as htmlmod
import logging
import re
import secrets
import uuid
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from billing import record_usage, tool_usage
from business import PUBLIC_BASE, deliver, profile_of
from core import db, now_iso, undash, current_month, env
from mailer import MailError
from tool_catalog import BY_SLUG, TRIAL_CAPS, in_trial, tool_active
from tools import voiced_json
from business import send_failed
from triage import SLUG, address_of, biz_of, ground, settings_of, triage_client

logger = logging.getLogger("fieldwork.triage")
router = APIRouter(prefix="/api/portal/triage/compose", tags=["triage"])
MAX_RCPT = 50
EMAIL_RX = re.compile(r"^[^@\s,;<>\"]+@[^@\s,;<>\"]+\.[A-Za-z]{2,}$")
PACE = 0.4
NO_CRM = "Turn on CRM Data Entry to pick from your contacts."
DRAFT_FAIL = "Could not draft the email. Your text is unchanged. Try again."


class Rcpt(BaseModel):
    email: str = Field(max_length=254)
    first_name: str = Field(default="", max_length=80)
    last_name: str = Field(default="", max_length=80)
    company: str = Field(default="", max_length=160)


class ComposeIn(BaseModel):
    subject: str = Field(default="", max_length=200)
    notes: str = Field(default="", max_length=2000)
    body: str = Field(default="", max_length=10000)
    recipients: List[Rcpt] = Field(default_factory=list, max_length=MAX_RCPT)


class DraftOut(ComposeIn):
    id: str
    status: str
    updated_at: str
    result: Optional[dict] = None


def _out(d: dict) -> DraftOut:
    return DraftOut(id=d["_id"], subject=d.get("subject", ""), notes=d.get("notes", ""), body=d.get("body", ""), recipients=d.get("recipients") or [],
                    status=d.get("status", "draft"), updated_at=d.get("updated_at") or d["created_at"], result=d.get("result"))


async def _draft(did: str, doc: dict) -> dict:
    d = await db.triage_drafts.find_one({"_id": did, "client_id": doc["_id"]})
    if not d:
        raise HTTPException(404, "Draft not found")
    return d


# ---------- personalization ----------
GREET = re.compile(r"\b(hi|hello|hey|dear|good morning|good afternoon|good evening)([ \t]+)\{(?:first_name|full_name)\}", re.I)


def render(text: str, r: dict) -> str:
    first, last = (r.get("first_name") or "").strip(), (r.get("last_name") or "").strip()
    vals = {"first_name": first, "last_name": last, "full_name": " ".join(x for x in (first, last) if x), "company": (r.get("company") or "").strip()}
    if not first:
        text = GREET.sub(lambda m: "Hi there" if m.group(1).lower() in ("hi", "dear") else f"{m.group(1)} there", text)
    text = re.sub(r"\{(first_name|last_name|full_name|company)\}", lambda m: vals[m.group(1)], text)
    text = re.sub(r"\{[^{}\n]{0,40}\}", "", text).replace("{", "").replace("}", "")
    text = re.sub(r"[ \t]+([,.!?;:])", r"\1", text)
    text = re.sub(r"[ \t]+(?:for|to|with|and|at|from|of)[ \t]*$", "", text, flags=re.M | re.I)
    text = re.sub(r"(?<=\w)[ \t]*,[ \t]*([.!?])", r"\1", text)
    return re.sub(r"[ \t]{2,}", " ", text).strip()


def clean_list(rs: List[dict]) -> tuple:
    seen, out, dup = set(), [], 0
    for r in rs:
        e = (r.get("email") or "").strip().lower()
        if e in seen:
            dup += 1
            continue
        seen.add(e)
        out.append({**r, "email": e})
    return out, dup


async def statuses(doc: dict, rs: List[dict]) -> List[str]:
    unsub = {u["email"] async for u in db.triage_unsubs.find({"client_id": doc["_id"], "email": {"$in": [r["email"] for r in rs]}}, {"email": 1})}
    multi = len(rs) > 1
    return ["invalid" if not EMAIL_RX.match(r["email"]) else "unsubscribed" if multi and r["email"] in unsub else "ok" for r in rs]


async def emails_left(doc: dict) -> int:
    if in_trial(doc, SLUG):
        return max(0, TRIAL_CAPS[SLUG]["emails"] - await tool_usage(doc, SLUG))
    used = await db.triage_msgs.count_documents({"client_id": doc["_id"], "processed": True, "month": current_month(), "auto": {"$ne": True}})
    return max(0, BY_SLUG[SLUG]["limits"]["emails"] - used)


def from_name(doc: dict) -> str:
    return (doc.get("company") or "").strip() or profile_of(doc).business_name


def html_of(text: str, unsub: Optional[str]) -> str:
    paras = [p for p in re.split(r"\n\s*\n", text.strip()) if p.strip()]
    h = "".join(f'<p style="margin:0 0 14px 0;font-family:Arial,sans-serif;font-size:15px;line-height:1.55">{htmlmod.escape(p).replace(chr(10), "<br>")}</p>' for p in paras)
    if unsub:
        h += f'<p style="margin:24px 0 0 0;font-family:Arial,sans-serif;font-size:12px;color:#777">Don\'t want these emails? <a href="{unsub}" style="color:#777">Unsubscribe</a></p>'
    return h


# ---------- drafts ----------
@router.get("/drafts", response_model=List[DraftOut])
async def list_drafts(doc: dict = Depends(triage_client)):
    return [_out(d) for d in await db.triage_drafts.find({"client_id": doc["_id"], "status": "draft"}).sort("updated_at", -1).to_list(200)]


@router.post("/drafts", response_model=DraftOut)
async def create_draft(body: ComposeIn, doc: dict = Depends(triage_client)):
    now = now_iso()
    d = {"_id": uuid.uuid4().hex, "client_id": doc["_id"], **body.model_dump(), "status": "draft", "created_at": now, "updated_at": now}
    await db.triage_drafts.insert_one(d)
    return _out(d)


@router.get("/drafts/{did}", response_model=DraftOut)
async def get_draft(did: str, doc: dict = Depends(triage_client)):
    return _out(await _draft(did, doc))


@router.put("/drafts/{did}", response_model=DraftOut)
async def save_draft(did: str, body: ComposeIn, doc: dict = Depends(triage_client)):
    d = await _draft(did, doc)
    if d.get("status") != "draft":
        raise HTTPException(409, "This email was already sent.")
    await db.triage_drafts.update_one({"_id": did, "client_id": doc["_id"]}, {"$set": {**body.model_dump(), "updated_at": now_iso()}})
    return _out(await _draft(did, doc))


@router.delete("/drafts/{did}")
async def delete_draft(did: str, doc: dict = Depends(triage_client)):
    await _draft(did, doc)
    await db.triage_drafts.delete_one({"_id": did, "client_id": doc["_id"], "status": "draft"})
    return {"ok": True}


class AiIn(BaseModel):
    subject: str = Field(default="", max_length=200)
    notes: str = Field(max_length=2000)


class AiOut(BaseModel):
    subject: str
    body: str


@router.post("/ai", response_model=AiOut)
async def ai_draft(body: AiIn, doc: dict = Depends(triage_client)):
    notes = body.notes.strip()
    if not notes:
        raise HTTPException(422, "Tell us what the email should say first.")
    system = ("You write a short email from a small business to one of its customers or contacts, in the business's voice. Include every point in the "
              "owner's notes as natural sentences. Use only facts from the notes and the business details; add no other promises, prices, dates, "
              "policies or contact details. Start the body with exactly \"Hi {first_name},\" on its own line. You may also use {company} if the notes "
              "need the contact's company. Never mention being an AI. Never use em dashes or en dashes. Reply with one JSON object only.")
    prompt = (f"{biz_of(doc)}\n\nSubject the owner chose: {body.subject.strip() or '(none, write one under 70 characters)'}\n\nThe owner's notes:\n\"\"\"{notes}\"\"\"\n\n"
              'Reply as: {"subject": "...", "body": "the full email body with greeting and sign-off"}')
    try:
        j = await asyncio.wait_for(voiced_json(doc, system, prompt, timeout=20, business=profile_of(doc).business_name), timeout=35)
    except Exception as e:
        logger.warning("Compose draft failed: %s", e)
        raise HTTPException(503, DRAFT_FAIL)
    text = undash(str(j.get("body") or "")).strip()
    if not text:
        raise HTTPException(503, DRAFT_FAIL)
    if "{first_name}" not in text:
        text = re.sub(r"^\s*(hi|hello|hey|dear)\b[^\n,]*,?", "Hi {first_name},", text, count=1, flags=re.I) if re.match(r"^\s*(hi|hello|hey|dear)\b", text, re.I) else f"Hi {{first_name}},\n\n{text}"
    text = ground(text, "\n".join([biz_of(doc), notes, body.subject]))
    subject = body.subject.strip() or undash(str(j.get("subject") or "")).strip()[:200]
    return AiOut(subject=subject, body=text[:10000])


# ---------- preview ----------
class Rendered(BaseModel):
    email: str
    first_name: str = ""
    status: str
    to: str
    subject: str
    body: str


class PreviewOut(BaseModel):
    from_name: str
    from_email: str
    reply_to: str
    emails_left: int
    sending: int
    duplicates_removed: int
    client_email: str
    crm_access: bool
    recipients: List[Rendered]


def to_line(r: dict) -> str:
    name = " ".join(x for x in (r.get("first_name", "").strip(), r.get("last_name", "").strip()) if x)
    return f"{name} <{r['email']}>" if name else r["email"]


@router.post("/preview", response_model=PreviewOut)
async def preview(body: ComposeIn, doc: dict = Depends(triage_client)):
    st = await settings_of(doc)
    rs, dup = clean_list([r.model_dump() for r in body.recipients])
    sts = await statuses(doc, rs)
    out = [Rendered(email=r["email"], first_name=r.get("first_name", ""), status=s, to=to_line(r), subject=render(body.subject, r), body=render(body.body, r))
           for r, s in zip(rs, sts)]
    return PreviewOut(from_name=from_name(doc), from_email=env("EMAIL_FROM_ADDRESS") or "hello@fieldworkopsdesk.com", reply_to=address_of(st["tag"]),
                      emails_left=await emails_left(doc), sending=sum(s == "ok" for s in sts), duplicates_removed=dup,
                      client_email=own_email(doc), crm_access=tool_active(doc, "crm-data-entry"), recipients=out)


# ---------- test ----------
SAMPLE = {"email": "sample@example.com", "first_name": "Alex", "last_name": "Rivera", "company": "Sample Co"}


NO_OWN = "Add your email in Business profile so we can send you a test."
TEST_RX = re.compile(r"^\s*\[\s*test\s*\]\s*", re.I)


def own_email(doc: dict) -> str:
    """The client's own address: Business profile email, else account email."""
    return (profile_of(doc).email or doc.get("email") or "").strip().lower()


def guard_test(addrs: list, rcpts: set, doc: dict):
    """Hard stop: a test may only ever reach the client's own address, never a recipient."""
    own = {a for a in (own_email(doc), (doc.get("email") or "").strip().lower()) if a}
    bad = [a for a in addrs if a.lower() in rcpts and a.lower() not in own]
    if len(addrs) != 1 or bad or addrs[0].lower() in rcpts:
        logger.error("Blocked compose test for %s: %s", doc["_id"], addrs)
        raise HTTPException(422, "We stopped this test because it would have reached one of your recipients. Nothing was sent.")


@router.post("/drafts/{did}/test")
async def send_test(did: str, doc: dict = Depends(triage_client)):
    d = await _draft(did, doc)
    if not (d.get("subject") or "").strip() or not (d.get("body") or "").strip():
        raise HTTPException(422, "Add a subject and a body first.")
    rs, _ = clean_list(d.get("recipients") or [])
    rcpts = {x["email"].lower() for x in rs}
    to = own_email(doc)
    if not EMAIL_RX.match(to):
        raise HTTPException(422, NO_OWN)
    if to in rcpts:
        raise HTTPException(422, f"Your test would go to {to}, which is also on your recipient list. Remove it from the recipients or change your email in Business profile, then try again.")
    sts = await statuses(doc, rs)
    r = next((x for x, s in zip(rs, sts) if s == "ok"), SAMPLE)
    st = await settings_of(doc)
    text = render(d["body"], r)
    subject = f"[Test] {TEST_RX.sub('', render(d['subject'], r))}"[:200]
    guard_test([to], rcpts, doc)
    try:
        await deliver(to=to, subject=subject, html=html_of(text, f"{PUBLIC_BASE}/unsubscribe/preview" if len(rs) > 1 else None),
                      text=text, from_name=from_name(doc), reply_to=address_of(st["tag"]), idempotency_key=f"compose-test-{did}-{uuid.uuid4().hex[:6]}", bcc=None)
    except MailError:
        raise HTTPException(502, "Could not send the test. Try again.")
    await db.triage_test_log.insert_one({"_id": uuid.uuid4().hex, "client_id": doc["_id"], "draft_id": did, "to": to, "subject": subject, "at": now_iso()})
    return {"message": f"Test sent to {to}", "to": to}


# ---------- send ----------
class SendIn(BaseModel):
    confirm: bool = True


async def _token(doc: dict, email: str) -> str:
    t = await db.triage_unsub_links.find_one({"client_id": doc["_id"], "email": email})
    if t:
        return t["_id"]
    tok = "tu_" + secrets.token_urlsafe(18)
    await db.triage_unsub_links.insert_one({"_id": tok, "client_id": doc["_id"], "email": email, "created_at": now_iso()})
    return tok


async def _send_one(doc: dict, d: dict, r: dict, multi: bool, reply_to: str) -> dict:
    """One recipient. Idempotent per draft + address: a recorded result is never sent again."""
    key = f"compose-{d['_id']}-{r['email']}"
    done = await db.triage_send_log.find_one({"_id": key})
    if done:
        return done["result"]
    subject, text = TEST_RX.sub("", render(d["subject"], r)), render(d["body"], r)
    unsub = f"{PUBLIC_BASE}/unsubscribe/{await _token(doc, r['email'])}" if multi else None
    hdrs = {"List-Unsubscribe": f"<{unsub}>", "List-Unsubscribe-Post": "List-Unsubscribe=One-Click"} if unsub else None
    copy_to = own_email(doc)
    bcc = None if multi or not EMAIL_RX.match(copy_to) or copy_to == r["email"].lower() else copy_to
    try:
        smid = await deliver(to=r["email"], subject=subject, html=html_of(text, unsub), text=text + (f"\n\nUnsubscribe: {unsub}" if unsub else ""),
                             from_name=from_name(doc), reply_to=reply_to, idempotency_key=key, headers=hdrs, bcc=bcc)
    except MailError as e:
        res = {"email": r["email"], "status": "failed", "reason": send_failed(e).detail}
        await db.triage_send_log.insert_one({"_id": key, "client_id": doc["_id"], "result": res, "at": now_iso()})
        return res
    at, mid = now_iso(), uuid.uuid4().hex
    name = " ".join(x for x in (r.get("first_name", ""), r.get("last_name", "")) if x)
    entry = {"id": uuid.uuid4().hex, "kind": "sent", "to": r["email"], "bcc": bcc, "reply_to": reply_to, "subject": subject, "text": text, "message_id": smid,
             "in_reply_to": None, "sent_at": at, "status": "Sent"}
    await db.triage_msgs.insert_one({"_id": mid, "client_id": doc["_id"], "message_id": f"nomid-out-{mid}", "from_name": name, "from_email": r["email"],
                                     "subject": subject, "received_at": at, "body": "", "attachments": [], "references": "", "created_at": at,
                                     "month": current_month(), "processed": True, "outbound": True, "draft_id": d["_id"], "category": "Other",
                                     "priority": "Normal", "summary": f"You emailed {name or r['email']}: {subject}"[:200], "draft": "", "status": "Done",
                                     "replied_at": at, "reply_message_id": smid, "reply_subject": subject, "reply_count": 1, "thread": [entry]})
    await record_usage(doc, SLUG)
    res = {"email": r["email"], "status": "sent", "id": mid}
    await db.triage_send_log.insert_one({"_id": key, "client_id": doc["_id"], "result": res, "at": at})
    return res


async def _run_send(doc: dict, did: str):
    d = await db.triage_drafts.find_one({"_id": did})
    rs, _ = clean_list(d.get("recipients") or [])
    sts = await statuses(doc, rs)
    targets = [r for r, s in zip(rs, sts) if s == "ok"]
    multi = len(rs) > 1
    reply_to = address_of((await settings_of(doc))["tag"])
    results = []
    for i, r in enumerate(targets):
        if i:
            await asyncio.sleep(PACE)
        try:
            results.append(await _send_one(doc, d, r, multi, reply_to))
        except Exception as e:
            logger.exception("Compose send failed")
            results.append({"email": r["email"], "status": "failed", "reason": f"Something went wrong ({type(e).__name__})."})
        await db.triage_drafts.update_one({"_id": did}, {"$set": {"result.done": len(results), "result.results": results}})
    sent = [x for x in results if x["status"] == "sent"]
    copy_to = own_email(doc)
    if multi and sent and EMAIL_RX.match(copy_to) and copy_to not in {x["email"].lower() for x in rs}:
        first = next(r for r in targets if r["email"] == sent[0]["email"])
        text = render(d["body"], first)
        note = f"This is your copy. The email went separately to {len(sent)} {'person' if len(sent) == 1 else 'people'}, each with their own personalized copy. This copy shows what {first['email']} got."
        try:
            await deliver(to=copy_to, subject=f"Copy: {TEST_RX.sub('', render(d['subject'], first))}"[:200], html=html_of(f"{note}\n\n{text}", None),
                          text=f"{note}\n\n{text}", from_name=from_name(doc), reply_to=reply_to, idempotency_key=f"compose-copy-{did}")
        except MailError as e:
            logger.warning("Compose copy not sent: %s", e)
    await db.triage_drafts.update_one({"_id": did}, {"$set": {"status": "sent", "result.state": "finished", "result.sent": len(sent), "result.finished_at": now_iso()}})


class SendOut(BaseModel):
    id: str
    state: str
    total: int
    done: int = 0
    sent: int = 0
    results: List[dict] = []
    message: Optional[str] = None


def _send_out(d: dict) -> SendOut:
    r = d.get("result") or {}
    msg = f"Sent to {r.get('sent', 0)} of {r.get('total', 0)} people" if r.get("state") == "finished" else None
    return SendOut(id=d["_id"], state=r.get("state", "idle"), total=r.get("total", 0), done=r.get("done", 0), sent=r.get("sent", 0),
                   results=r.get("results") or [], message=msg)


@router.post("/drafts/{did}/send", response_model=SendOut)
async def send(did: str, body: SendIn, doc: dict = Depends(triage_client)):
    d = await _draft(did, doc)
    if d.get("status") != "draft":
        return _send_out(d)
    if not (d.get("subject") or "").strip() or not (d.get("body") or "").strip():
        raise HTTPException(422, "Add a subject and a body first.")
    rs, _ = clean_list(d.get("recipients") or [])
    n = sum(s == "ok" for s in await statuses(doc, rs))
    if not n:
        raise HTTPException(422, "Add at least one valid recipient.")
    left = await emails_left(doc)
    if n > left:
        raise HTTPException(422, f"You have {left} email{'' if left == 1 else 's'} left this month. Remove some recipients or upgrade.")
    claimed = await db.triage_drafts.find_one_and_update({"_id": did, "client_id": doc["_id"], "status": "draft"},
                                                         {"$set": {"status": "sending", "result": {"state": "sending", "total": n, "done": 0, "results": [],
                                                                                                   "started_at": now_iso()}}}, return_document=True)
    if not claimed:
        return _send_out(await _draft(did, doc))
    asyncio.create_task(_run_send(doc, did))
    return _send_out(claimed)


@router.get("/drafts/{did}/send", response_model=SendOut)
async def send_status(did: str, doc: dict = Depends(triage_client)):
    return _send_out(await _draft(did, doc))


# ---------- CRM contacts ----------
class Contact(BaseModel):
    id: str
    email: str
    first_name: str = ""
    last_name: str = ""
    company: str = ""
    synced_to: Optional[str] = None


@router.get("/contacts", response_model=List[Contact])
async def contacts(q: str = "", doc: dict = Depends(triage_client)):
    if not tool_active(doc, "crm-data-entry"):
        raise HTTPException(403, NO_CRM)
    f = {"client_id": doc["_id"], "email": {"$nin": [None, ""]}}
    if q.strip():
        rx = {"$regex": re.escape(q.strip()), "$options": "i"}
        f["$or"] = [{k: rx} for k in ("first_name", "last_name", "email", "company")]
    rows = await db.crm_records.find(f).sort("created_at", -1).to_list(500)
    return [Contact(id=r["_id"], email=r["email"], first_name=r.get("first_name") or "", last_name=r.get("last_name") or "", company=r.get("company") or "",
                    synced_to=(r.get("sync") or {}).get("provider") if (r.get("sync") or {}).get("status") == "Synced" else None) for r in rows]


# ---------- unsubscribe (public, via the shared /unsubscribe/:token page) ----------
async def unsubscribe_token(token: str) -> dict:
    t = await db.triage_unsub_links.find_one({"_id": token})
    if not t:
        raise HTTPException(404, "That link isn't valid any more")
    try:
        await db.triage_unsubs.insert_one({"_id": f"{t['client_id']}:{t['email']}", "client_id": t["client_id"], "email": t["email"], "at": now_iso()})
    except Exception:
        pass
    user = await db.users.find_one({"_id": t["client_id"]}, {"company": 1, "name": 1})
    biz = (user or {}).get("company") or (user or {}).get("name") or ""
    return {"message": "You're unsubscribed.", "business": biz, "detail": f"You won't get any more of these emails{f' from {biz}' if biz else ''}."}


async def resume_sends():
    """After a restart, finish sends that were in progress. Already-sent recipients are skipped by the send log."""
    async for d in db.triage_drafts.find({"status": "sending"}, {"client_id": 1}):
        doc = await db.users.find_one({"_id": d["client_id"]})
        if doc:
            asyncio.create_task(_run_send(doc, d["_id"]))


async def ensure_compose_indexes():
    await db.triage_drafts.create_index([("client_id", 1), ("status", 1), ("updated_at", -1)])
    await db.triage_unsubs.create_index([("client_id", 1), ("email", 1)])
    await db.triage_unsub_links.create_index([("client_id", 1), ("email", 1)])
    await db.triage_send_log.create_index("client_id")
    await db.triage_test_log.create_index([("client_id", 1), ("at", -1)])
    await resume_sends()
