"""Phase 13: lead connector (web address, lead email, chatbot, CSV), Drafter inbox and Review inbox via plus-addressed forwarding."""
import csv
import html
import io
import re
import secrets
import logging
from datetime import datetime, timezone, timedelta
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from pydantic import BaseModel, Field
from pymongo.errors import DuplicateKeyError

from auth import require_client
from core import db, now_iso, env, EMAIL_RE, client_ip, undash
from models import User
from tool_catalog import tool_active, in_trial

logger = logging.getLogger("fieldwork.connect")
router = APIRouter(prefix="/api/portal/connect", tags=["lead connector"])
public = APIRouter(prefix="/api", tags=["lead connector"])

KINDS = ("leads", "drafts", "reviews")
TRIAL_LEADS = 50
RATE_PER_HOUR = 60
NO_CONTACT = "A lead needs an email or a phone number."
PARTIAL = "This notification only had part of the review. Open it, then paste the full text here."
TRIAL_DRAFT = "Trial limit reached, upgrade to draft this."
ANY_EMAIL = re.compile(r"[\w.+'-]+@[\w-]+(?:\.[\w-]+)+")
PHONE_RE = re.compile(r"(?<![\w])(\+?\d[\d ().-]{6,}\d)(?![\w])")
ALIASES = {
    "name": ("name", "full_name", "fullname", "your_name", "your-name", "contact_name"),
    "first_name": ("first_name", "firstname", "first", "fname", "given_name"),
    "last_name": ("last_name", "lastname", "last", "lname", "surname", "family_name"),
    "email": ("email", "e-mail", "e_mail", "email_address", "emailaddress", "your_email", "your-email", "mail"),
    "phone": ("phone", "tel", "telephone", "phone_number", "phonenumber", "mobile", "cell", "your_phone", "your-phone"),
    "company": ("company", "company_name", "business", "organisation", "organization", "org"),
    "message": ("message", "comments", "comment", "notes", "note", "enquiry", "inquiry", "details", "your_message", "your-message", "body"),
}


def domain() -> str:
    return (env("EMAIL_FROM_ADDRESS") or "hello@fieldworkopsdesk.com").split("@")[1]


def address(kind: str, tag: str) -> str:
    return f"{kind}+{tag}@{domain()}"


async def settings_of(doc: dict) -> dict:
    st = await db.connect_settings.find_one({"_id": doc["_id"]})
    if not st:
        name = re.sub(r"[^a-z0-9]+", "", (doc.get("company") or doc.get("name") or "client").lower())[:16] or "client"
        st = {"_id": doc["_id"], "tag": f"{name}-{secrets.token_hex(3)}", "token": secrets.token_urlsafe(24), "auto_enroll": False,
              "crm_push": False, "thank_you_url": "", "forwarding": {}, "created_at": now_iso()}
        try:
            await db.connect_settings.insert_one(st)
        except DuplicateKeyError:
            st = await db.connect_settings.find_one({"_id": doc["_id"]})
    return st


def lead_access(doc: dict) -> bool:
    return bool(doc) and tool_active(doc, "lead-follow-up") and not doc.get("suspended")


def normalize(fields: dict) -> dict:
    low = {str(k).strip().lower(): (v[0] if isinstance(v, list) and v else v) for k, v in (fields or {}).items()}
    pick = lambda key: next((str(low[a]).strip() for a in ALIASES[key] if low.get(a) not in (None, "")), "")  # noqa: E731
    name = pick("name") or " ".join(x for x in (pick("first_name"), pick("last_name")) if x)
    return {"name": name[:160], "email": pick("email").lower()[:254], "phone": pick("phone")[:60], "company": pick("company")[:160],
            "message": pick("message")[:5000]}


def lead_key(f: dict) -> Optional[str]:
    if f["email"] and EMAIL_RE.match(f["email"]):
        return f"e:{f['email']}"
    digits = re.sub(r"\D", "", f["phone"])
    return f"p:{digits}" if len(digits) >= 7 else None


# ---------- lead pipeline ----------
async def capture_lead(doc: dict, f: dict, source: str, conversation_id: str = "", message_id: str = "", chatbot: bool = False) -> dict:
    """Store or update one lead, then enroll / push as configured. Never raises for enroll or CRM problems."""
    st = await settings_of(doc)
    f = {k: undash(v) if isinstance(v, str) else v for k, v in f.items()}
    if f["email"] and not EMAIL_RE.match(f["email"]):
        f["email"] = ""
    key, now = lead_key(f), now_iso()
    entry = {"at": now, "source": source, "message": f["message"], "message_id": message_id}
    if key:
        old = await db.inbound_leads.find_one({"client_id": doc["_id"], "key": key})
        if old:
            if message_id and any(h.get("message_id") == message_id for h in old.get("history", [])):
                return old
            upd = {k: v for k, v in f.items() if v and k != "message"}
            await db.inbound_leads.update_one({"_id": old["_id"]}, {"$set": {**upd, "updated_at": now}, "$push": {"history": entry}})
            lead = await db.inbound_leads.find_one({"_id": old["_id"]})
            if lead["status"] in ("New", "Not enrolled") and not lead.get("seq_lead_id"):
                lead = await _enroll(doc, st, lead, chatbot, new=False)
            return lead
    status = "New" if key else "Needs review"
    if key and in_trial(doc, "lead-follow-up"):
        used = await db.inbound_leads.count_documents({"client_id": doc["_id"], "created_at": {"$gte": doc["trial"]["started_at"]}})
        if used >= TRIAL_LEADS:
            status = "Over trial limit"
    lead = {"_id": "il_" + secrets.token_hex(8), "client_id": doc["_id"], "key": key or f"review:{secrets.token_hex(6)}", **f, "source": source,
            "status": status, "history": [entry], "conversation_id": conversation_id, "created_at": now, "updated_at": now}
    try:
        await db.inbound_leads.insert_one(lead)
    except DuplicateKeyError:
        return await db.inbound_leads.find_one({"client_id": doc["_id"], "key": lead["key"]})
    if status == "New":
        lead = await _enroll(doc, st, lead, chatbot)
        if st.get("crm_push"):
            lead = await _crm(doc, lead)
    return lead


FOLLOWUPS_OFF = "Automatic follow-ups are off"


async def _enroll(doc: dict, st: dict, lead: dict, chatbot: bool = False, new: bool = True, manual: bool = False) -> dict:
    """Chatbot leads follow the same "Start follow-ups automatically" switch as every other source. Manual enroll ignores the switch."""
    from sequences import enroll
    source = lead.get("source") or "Web"
    if not (st.get("auto_enroll") or manual):
        if chatbot and new:
            upd = {"status": "Not enrolled", "enroll_error": FOLLOWUPS_OFF}
            await db.inbound_leads.update_one({"_id": lead["_id"]}, {"$set": upd})
            return {**lead, **upd}
        return lead
    seq = await db.sequences.find_one({"client_id": doc["_id"], **({"_id": _oid(st["sequence_id"])} if st.get("sequence_id") else {})})
    reason = ""
    if not lead.get("email"):
        reason = "No email address to follow up."
    elif not seq:
        reason = "No follow-up sequence set up yet."
    elif not seq.get("on"):
        reason = "Your follow-up sequence is Off."
    elif await db.seq_leads.find_one({"client_id": doc["_id"], "email": lead["email"]}, {"_id": 1}):
        reason = "Already in your follow-ups, not enrolled again."
    upd = {}
    if reason:
        upd = {"status": "Not enrolled", "enroll_error": reason}
    else:
        try:
            sl = await enroll(doc, seq, lead.get("name") or "", lead["email"], lead.get("company") or "", source.lower())
            upd = {"status": "Enrolled", "seq_lead_id": sl["_id"], "sequence_id": str(seq["_id"]), "sequence_name": seq.get("name", "Follow-ups")}
        except HTTPException as e:
            upd = {"status": "Not enrolled", "enroll_error": str(e.detail)}
    await db.inbound_leads.update_one({"_id": lead["_id"]}, {"$set": upd})
    return {**lead, **upd}


def _oid(v):
    from bson import ObjectId
    return ObjectId(v) if ObjectId.is_valid(v) else v


async def _crm(doc: dict, lead: dict) -> dict:
    from crm import push
    conn = await db.crm_conn.find_one({"_id": doc["_id"]})
    if not conn:
        upd = {"crm_status": "Not sent to CRM", "crm_error": "No CRM connected."}
    else:
        first, _, last = (lead.get("name") or "").partition(" ")
        rec = {"_id": "lead_" + lead["_id"], "client_id": doc["_id"], "first_name": first, "last_name": last, "email": lead.get("email", ""),
               "phone": lead.get("phone", ""), "job_title": "", "company": lead.get("company", ""), "website": "", "deal_name": "",
               "deal_value": None, "deal_stage": "", "next_step": "", "next_step_due": None, "notes": lead.get("message", ""),
               "source": "Lead connector", "created_at": now_iso()}
        await db.crm_records.update_one({"_id": rec["_id"]}, {"$setOnInsert": rec}, upsert=True)
        try:
            sync = (await push(conn, rec)).get("sync") or {}
        except Exception as e:  # noqa: BLE001
            sync = {"status": "Failed", "error": f"Couldn't reach the CRM ({e.__class__.__name__})"}
        upd = {"crm_status": "Sent to CRM", "crm_error": "", "crm_url": sync.get("url", "")} if sync.get("status") == "Synced" else \
            {"crm_status": "Not sent to CRM", "crm_error": sync.get("error") or "The CRM didn't accept it."}
    await db.inbound_leads.update_one({"_id": lead["_id"]}, {"$set": upd})
    return {**lead, **upd}


# ---------- public web address ----------
async def _rate_ok(token: str, ip: str) -> bool:
    now = datetime.now(timezone.utc)
    n = await db.lead_hits.count_documents({"token": token, "ip": ip, "at": {"$gte": now - timedelta(hours=1)}})
    if n >= RATE_PER_HOUR:
        return False
    await db.lead_hits.insert_one({"token": token, "ip": ip, "at": now})
    return True


def _safe_redirect(u: str) -> str:
    u = (u or "").strip()
    return u if re.match(r"^https?://[^\s<>\"']+$", u) and len(u) < 600 else ""


@public.post("/leads/in/{token}")
async def lead_in(token: str, request: Request):
    st = await db.connect_settings.find_one({"token": token}) if len(token) >= 20 else None
    doc = await db.users.find_one({"_id": st["_id"]}) if st else None
    if not doc or not lead_access(doc):
        raise HTTPException(410, "This lead address isn't accepting leads.")
    if not await _rate_ok(token, client_ip(request)):
        raise HTTPException(429, "Too many submissions. Try again later.")
    ctype = (request.headers.get("content-type") or "").lower()
    is_form = "form" in ctype
    if is_form:
        form = await request.form()
        raw = {k: form.get(k) for k in form.keys()}
    else:
        try:
            raw = await request.json()
        except Exception:
            raise HTTPException(422, "Send JSON or form fields.")
        raw = raw if isinstance(raw, dict) else {}
    redirect = _safe_redirect(str(raw.get("redirect") or "")) or _safe_redirect(st.get("thank_you_url", ""))
    done = RedirectResponse(redirect, status_code=303) if is_form and redirect else JSONResponse({"ok": True})
    if str(raw.get("website_url") or "").strip():
        return done
    f = normalize(raw)
    if not lead_key(f):
        if is_form:
            back = _safe_redirect(request.headers.get("referer", ""))
            link = f'<p><a href="{html.escape(back)}">Go back</a></p>' if back else ""
            return HTMLResponse(f"<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width'><title>Missing details</title>"
                                f"<p style='font-family:sans-serif;padding:24px'>{NO_CONTACT} Please go back and add one.</p>{link}", status_code=422)
        raise HTTPException(422, NO_CONTACT)
    await capture_lead(doc, f, "Web")
    return done


# ---------- inbound email (called from inbound.ingest) ----------
def _labelled(text: str, *labels) -> str:
    for lb in labels:
        m = re.search(rf"^\s*\**{lb}\**\s*[:\-]\s*(.+)$", text, re.I | re.M)
        if m:
            return m.group(1).strip()[:300]
    return ""


def forwarded_sender(text: str):
    m = re.search(r"^\s*From:\s*(?:\"?([^\"<\n]*?)\"?\s*)?<?([\w.+'-]+@[\w-]+(?:\.[\w-]+)+)>?\s*$", text, re.I | re.M)
    if not m:
        return "", ""
    return (m.group(1) or "").strip(), m.group(2).lower()


ROBOT = re.compile(r"^(no-?reply|do-?not-?reply|notifications?|forms?|mailer|wordpress|alerts?)[@+.]|"
                   r"@([\w-]+\.)*(wix|wixforms|squarespace|squarespace\.info|jotform|typeform|formspree|google|wpforms|hubspot|mailchimp|"
                   r"facebookmail|zapier|cognitoforms|gravityforms|netlify|webflow|godaddy)\.", re.I)


def extract_lead(text: str, subject: str, own: set) -> dict:
    fname, femail = forwarded_sender(text)
    if femail and ROBOT.search(femail):
        fname, femail = "", ""
    m = ANY_EMAIL.search(_labelled(text, "email", "e-mail", "email address"))
    email = m.group(0).lower() if m else ""
    if not email and femail and femail not in own:
        email = femail
    if not email:
        found = [e.lower() for e in ANY_EMAIL.findall(text) if e.lower() not in own and not ROBOT.search(e)]
        email = found[0] if found else ""
    phone = _labelled(text, "phone", "tel", "telephone", "mobile", "phone number")
    if not phone:
        pm = PHONE_RE.search(text)
        phone = pm.group(1).strip() if pm and len(re.sub(r"\D", "", pm.group(1))) >= 7 else ""
    name = _labelled(text, "name", "full name", "your name") or fname
    msg = _labelled(text, "message", "comments", "enquiry", "inquiry") or text.strip()[:2000]
    return {"name": name[:160], "email": email[:254], "phone": phone[:60], "company": _labelled(text, "company", "business")[:160],
            "message": (f"{subject}\n\n{msg}" if subject and subject not in msg else msg)[:5000]}


def confirmation(frm: str, subject: str, text: str) -> Optional[dict]:
    s = subject.lower()
    google = frm == "forwarding-noreply@google.com" or (frm.endswith("@google.com") and "forwarding confirmation" in s)
    microsoft = re.search(r"@(\w+\.)*(microsoft|outlook|office365)\.com$", frm) and ("verif" in s or "forward" in s)
    if not (google or microsoft):
        return None
    code = re.search(r"(?:Confirmation code|code|#)\s*:?\s*(\d{6,12})", subject + "\n" + text, re.I)
    link = re.search(r"https://(?:mail-settings\.google\.com|mail\.google\.com|isolated\.mail\.google\.com|[\w.-]*outlook\.[\w.]+)/\S+", text)
    return {"code": code.group(1) if code else "", "link": link.group(0).rstrip(").,>") if link else "", "from": frm, "at": now_iso()}


async def ingest_email(kind: str, tag: str, m: dict) -> dict:
    st = await db.connect_settings.find_one({"tag": tag})
    doc = await db.users.find_one({"_id": st["_id"]}) if st else None
    if not doc:
        return {"action": "unmatched"}
    conf = confirmation(m["from_email"], m["subject"], m["body"])
    if conf:
        await db.connect_settings.update_one({"_id": doc["_id"]}, {"$set": {f"forwarding.{kind}": conf}})
        return {"action": "forwarding_confirmation", "kind": kind, "client_id": doc["_id"]}
    if kind == "leads":
        if not lead_access(doc):
            return {"action": "ignored", "reason": "no lead follow-up access"}
        own = {doc["email"].lower(), m["to_self"]}
        f = extract_lead(m["body"], m["subject"], own)
        lead = await capture_lead(doc, f, "Email", message_id=m["message_id"])
        return {"action": "lead", "lead_id": lead["_id"], "status": lead["status"], "client_id": doc["_id"]}
    if await db.connect_inbox.find_one({"client_id": doc["_id"], "message_id": m["message_id"]}, {"_id": 1}):
        return {"action": "duplicate"}
    slug = "email-reply-drafter" if kind == "drafts" else "review-replies"
    if not tool_active(doc, slug) or doc.get("suspended"):
        return {"action": "ignored", "reason": f"no {slug} access"}
    fname, femail = forwarded_sender(m["body"])
    item = {"_id": "ci_" + secrets.token_hex(8), "client_id": doc["_id"], "kind": kind, "message_id": m["message_id"], "subject": m["subject"],
            "from_name": fname or m["from_name"], "from_email": femail or m["from_email"], "body": m["body"][:20000], "created_at": now_iso()}
    if kind == "reviews":
        item.update(parse_review(m["from_email"], m["subject"], m["body"]))
    await db.connect_inbox.insert_one(item)
    if kind == "reviews" and item["partial"]:
        await db.connect_inbox.update_one({"_id": item["_id"]}, {"$set": {"status": "Needs full text", "note": PARTIAL}})
    else:
        await draft_item(doc, item)
    return {"action": "drafted" if kind == "drafts" else "review", "item_id": item["_id"], "client_id": doc["_id"]}


async def draft_item(doc: dict, item: dict):
    from billing import enforce_trial_cap, record_usage  # noqa: F401
    from tools import write, save_history, ensure_signoff, review_brief, INTENTS
    slug, tool = ("email-reply-drafter", "email") if item["kind"] == "drafts" else ("review-replies", "review")
    try:
        await enforce_trial_cap(doc, slug)
    except HTTPException:
        await db.connect_inbox.update_one({"_id": item["_id"]}, {"$set": {"status": "Trial limit", "note": TRIAL_DRAFT}})
        return
    if tool == "email":
        inp = {"email": item["body"][:8000], "intent": "Answer"}
        prompt = f'''A customer sent this email:
"""
{inp["email"]}
"""
What the reply should do: {INTENTS["Answer"]}
Write the reply email body only. Start with a greeting using their first name if it appears in their email, otherwise "Hi,". Keep it under 170 words.'''
    else:
        stars = item.get("stars") or 4
        inp = {"review": item["text"], "stars": stars, "platform": item.get("platform") or "Other"}
        prompt = f'''A customer left this {stars}-star review on {inp["platform"]}:
"""
{item["text"]}
"""
{review_brief(stars)}
Write the public reply from the business only. Keep it between 40 and 110 words. No greeting like "Dear valued customer".'''
    try:
        text, model, secs = await write(doc, prompt)
    except HTTPException:
        await db.connect_inbox.update_one({"_id": item["_id"]}, {"$set": {"status": "Failed", "note": "We couldn't draft this one. Try again."}})
        return
    text = ensure_signoff(text, doc)
    h = await save_history(doc, tool, inp, text, model, secs)
    await db.connect_inbox.update_one({"_id": item["_id"]}, {"$set": {"status": "Drafted", "draft": text, "history_id": h.id, "note": ""}})


STAR_PATTERNS = [r"(\d)\s*(?:out of 5|/\s*5)\b", r"\b([1-5])[- ]star", r"rated (?:you|your business|us)?\s*([1-5])", r"rating:\s*([1-5])"]


def parse_review(frm: str, subject: str, body: str) -> dict:
    blob = f"{subject}\n{body}"
    hay = f"{frm}\n{blob}"
    platform = "Google" if re.search(r"business\.google\.com|businessprofile-noreply@google\.com|google business profile|@google\.com", hay, re.I) else \
        "Yelp" if re.search(r"\byelp\b", hay, re.I) else "Facebook" if re.search(r"facebookmail\.com|\bfacebook\b", hay, re.I) else "Other"
    stars = None
    for p in STAR_PATTERNS:
        mm = re.search(p, blob, re.I)
        if mm:
            stars = int(mm.group(1))
            break
    if stars is None and re.search(r"[★⭐]", blob):
        stars = min(5, max(len(re.findall(r"★|⭐", ln)) for ln in blob.splitlines()))
    if stars is None and platform == "Facebook" and re.search(r"recommends", blob, re.I):
        stars = 5
    who_re = r"^\s*(.+?)\s+(?:left (?:you )?a (?:new )?(?:\d-star )?review|reviewed|wrote a review|recommends|left a rating|posted a review)"
    who = re.search(who_re, body, re.I | re.M) or re.search(who_re, subject, re.I | re.M) or \
        re.search(r"(?:new review from|review by)\s*:?\s*([^\n]+)", blob, re.I)
    reviewer = re.sub(r"^(?:(?:fwd?|fw|re)\s*:\s*)+|^(?:new review[:\s]*)", "", who.group(1).strip(), flags=re.I)[:120] if who else ""
    quoted = re.findall(r"[\"“]([^\"”]{8,})[\"”]", body)
    text = max(quoted, key=len).strip() if quoted else ""
    if not text:
        lines = [ln.strip() for ln in body.splitlines() if ln.strip()]
        skip = re.compile(r"(review|star|rating|reply|respond|view|unsubscribe|https?://|google|yelp|facebook|notification|©|privacy)", re.I)
        cands = [ln for ln in lines if len(ln) > 25 and not skip.search(ln)]
        text = max(cands, key=len) if cands else ""
    link = re.search(r"https?://\S*(?:respond|reply|review|biz|reviews|business\.google|g\.page|yelp\.com|facebook\.com)\S*", body, re.I)
    partial = (not text) or bool(re.search(r"(\.\.\.|…)\s*$", text)) or bool(re.search(r"\b(read more|see more|continue reading|read the full review)\b", body, re.I))
    text = re.sub(r"\s*(\.\.\.|…)\s*$", "", text).strip()
    return {"platform": platform, "reviewer": reviewer, "stars": stars, "text": text,
            "link": link.group(0).rstrip(").,>\"'") if link else "", "partial": partial}


# ---------- portal API ----------
class LeadOut(BaseModel):
    id: str
    name: str = ""
    email: str = ""
    phone: str = ""
    company: str = ""
    message: str = ""
    source: str
    status: str
    enroll_error: str = ""
    sequence_name: str = ""
    crm_status: str = ""
    crm_error: str = ""
    conversation_id: str = ""
    history: List[dict] = []
    created_at: str
    updated_at: str


def lead_out(d: dict) -> LeadOut:
    vals = {k: d.get(k) for k in LeadOut.model_fields if k != "id" and d.get(k) is not None}
    return LeadOut(id=d["_id"], **vals)


class ConnectOut(BaseModel):
    access: bool
    trial: bool
    web_url: str
    lead_email: str
    drafts_email: str
    reviews_email: str
    auto_enroll: bool
    crm_push: bool
    crm_connected: bool
    thank_you_url: str
    sequence_on: bool
    sequence_name: Optional[str] = None
    chatbot_leads: str = "off"
    forwarding: dict
    trial_used: int
    trial_cap: int


async def connect_out(doc: dict) -> ConnectOut:
    st = await settings_of(doc)
    seq = await db.sequences.find_one({"client_id": doc["_id"], **({"_id": _oid(st["sequence_id"])} if st.get("sequence_id") else {})}, {"on": 1, "name": 1})
    trial = in_trial(doc, "lead-follow-up")
    used = await db.inbound_leads.count_documents({"client_id": doc["_id"], **({"created_at": {"$gte": doc["trial"]["started_at"]}} if trial else {})})
    return ConnectOut(access=lead_access(doc), trial=trial, web_url=f"{env('PUBLIC_BASE_URL').rstrip('/')}/api/leads/in/{st['token']}",
                      lead_email=address("leads", st["tag"]), drafts_email=address("drafts", st["tag"]), reviews_email=address("reviews", st["tag"]),
                      auto_enroll=st.get("auto_enroll", False), crm_push=st.get("crm_push", False),
                      crm_connected=bool(await db.crm_conn.find_one({"_id": doc["_id"]}, {"_id": 1})), thank_you_url=st.get("thank_you_url", ""),
                      sequence_on=bool(seq and seq.get("on")), sequence_name=(seq or {}).get("name") or ("Follow-ups" if seq else None),
                      chatbot_leads="no_sequence" if not seq else "on" if st.get("auto_enroll") else "off", forwarding=st.get("forwarding") or {}, trial_used=used, trial_cap=TRIAL_LEADS)


async def me(user: User = Depends(require_client)) -> dict:
    return await db.users.find_one({"_id": user.id})


@router.get("", response_model=ConnectOut)
async def get_connect(doc: dict = Depends(me)):
    return await connect_out(doc)


class ConnectIn(BaseModel):
    auto_enroll: Optional[bool] = None
    crm_push: Optional[bool] = None
    thank_you_url: Optional[str] = Field(default=None, max_length=600)


@router.put("", response_model=ConnectOut)
async def put_connect(body: ConnectIn, doc: dict = Depends(me)):
    upd = body.model_dump(exclude_none=True)
    if "thank_you_url" in upd:
        if upd["thank_you_url"].strip() and not _safe_redirect(upd["thank_you_url"]):
            raise HTTPException(422, "Enter a full web address starting with https://")
        upd["thank_you_url"] = upd["thank_you_url"].strip()
    await settings_of(doc)
    if upd:
        await db.connect_settings.update_one({"_id": doc["_id"]}, {"$set": upd})
    return await connect_out(doc)


@router.post("/regenerate", response_model=ConnectOut)
async def regenerate(doc: dict = Depends(me)):
    await settings_of(doc)
    await db.connect_settings.update_one({"_id": doc["_id"]}, {"$set": {"token": secrets.token_urlsafe(24), "token_rotated_at": now_iso()}})
    return await connect_out(doc)


@router.get("/leads", response_model=List[LeadOut])
async def list_leads(doc: dict = Depends(me)):
    return [lead_out(d) for d in await db.inbound_leads.find({"client_id": doc["_id"]}).sort("created_at", -1).to_list(1000)]


@router.post("/leads/{lid}/enroll", response_model=LeadOut)
async def enroll_lead(lid: str, doc: dict = Depends(me)):
    """Manual enroll from a lead row. Works whether or not automatic follow-ups are on."""
    d = await db.inbound_leads.find_one({"_id": lid, "client_id": doc["_id"]})
    if not d:
        raise HTTPException(404, "Lead not found")
    if d.get("seq_lead_id"):
        raise HTTPException(409, "This lead is already in your follow-ups.")
    if d["status"] == "Over trial limit":
        raise HTTPException(402, "This lead is over the trial limit of 50 leads. Buy Lead Follow-Up to enroll it.")
    out = await _enroll(doc, await settings_of(doc), d, manual=True)
    if out.get("status") != "Enrolled":
        raise HTTPException(409, out.get("enroll_error") or "Couldn't enroll this lead.")
    return lead_out(await db.inbound_leads.find_one({"_id": lid}))


@router.get("/leads/{lid}", response_model=LeadOut)
async def get_lead(lid: str, doc: dict = Depends(me)):
    d = await db.inbound_leads.find_one({"_id": lid, "client_id": doc["_id"]})
    if not d:
        raise HTTPException(404, "Lead not found")
    return lead_out(d)


class CsvIn(BaseModel):
    csv: str = Field(min_length=1, max_length=2_000_000)
    mapping: Optional[dict] = None


def _rows(text: str):
    rd = csv.DictReader(io.StringIO(text.lstrip("\ufeff")))
    return rd.fieldnames or [], list(rd)


def guess(cols: list) -> dict:
    out = {}
    for c in cols:
        k = c.strip().lower().replace(" ", "_")
        for field, al in ALIASES.items():
            if k in al and field not in out.values():
                out[c] = field
                break
    return out


@router.post("/leads/csv/preview")
async def csv_preview(body: CsvIn, doc: dict = Depends(me)):
    cols, rows = _rows(body.csv)
    if not cols:
        raise HTTPException(422, "We couldn't find a header row in that CSV.")
    mapping = body.mapping or guess(cols)
    sample = [normalize({mapping[c]: r.get(c) for c in mapping if mapping.get(c)}) for r in rows[:5]]
    return {"columns": cols, "mapping": mapping, "fields": list(ALIASES), "rows": len(rows), "sample": sample}


@router.post("/leads/csv/import")
async def csv_import(body: CsvIn, doc: dict = Depends(me)):
    if not lead_access(doc):
        raise HTTPException(402, "Turn on Lead Follow-ups to import leads.")
    cols, rows = _rows(body.csv)
    mapping = body.mapping or guess(cols)
    stored, skipped = 0, 0
    for r in rows[:2000]:
        f = normalize({mapping[c]: r.get(c) for c in mapping if mapping.get(c)})
        if not lead_key(f):
            skipped += 1
            continue
        await capture_lead(doc, f, "CSV")
        stored += 1
    return {"stored": stored, "skipped": skipped}


class InboxOut(BaseModel):
    id: str
    kind: str
    subject: str = ""
    from_name: str = ""
    from_email: str = ""
    body: str = ""
    status: str = ""
    note: str = ""
    draft: str = ""
    platform: str = ""
    reviewer: str = ""
    stars: Optional[int] = None
    text: str = ""
    link: str = ""
    partial: bool = False
    created_at: str


def inbox_out(d: dict) -> InboxOut:
    return InboxOut(id=d["_id"], **{k: d[k] for k in InboxOut.model_fields if k != "id" and d.get(k) is not None})


@router.get("/inbox/{kind}", response_model=List[InboxOut])
async def inbox(kind: str, doc: dict = Depends(me)):
    if kind not in ("drafts", "reviews"):
        raise HTTPException(404, "Not found")
    return [inbox_out(d) for d in await db.connect_inbox.find({"client_id": doc["_id"], "kind": kind}).sort("created_at", -1).to_list(200)]


@router.get("/inbox/item/{iid}", response_model=InboxOut)
async def inbox_item(iid: str, doc: dict = Depends(me)):
    d = await db.connect_inbox.find_one({"_id": iid, "client_id": doc["_id"]})
    if not d:
        raise HTTPException(404, "Not found")
    return inbox_out(d)


class ReviewTextIn(BaseModel):
    text: str = Field(min_length=3, max_length=5000)
    stars: Optional[int] = Field(default=None, ge=1, le=5)


@router.post("/inbox/item/{iid}/text", response_model=InboxOut)
async def review_text(iid: str, body: ReviewTextIn, doc: dict = Depends(me)):
    d = await db.connect_inbox.find_one({"_id": iid, "client_id": doc["_id"], "kind": "reviews"})
    if not d:
        raise HTTPException(404, "Not found")
    upd = {"text": body.text.strip(), "partial": False, **({"stars": body.stars} if body.stars else {})}
    await db.connect_inbox.update_one({"_id": iid}, {"$set": upd})
    await draft_item(doc, {**d, **upd})
    return inbox_out(await db.connect_inbox.find_one({"_id": iid}))


@router.post("/inbox/item/{iid}/redraft", response_model=InboxOut)
async def redraft(iid: str, doc: dict = Depends(me)):
    d = await db.connect_inbox.find_one({"_id": iid, "client_id": doc["_id"]})
    if not d:
        raise HTTPException(404, "Not found")
    if d["kind"] == "reviews" and d.get("partial"):
        raise HTTPException(409, PARTIAL)
    await draft_item(doc, d)
    return inbox_out(await db.connect_inbox.find_one({"_id": iid}))


async def ensure_connect_indexes():
    await db.connect_settings.create_index("tag", unique=True)
    await db.connect_settings.create_index("token", unique=True)
    await db.inbound_leads.create_index([("client_id", 1), ("key", 1)], unique=True)
    await db.inbound_leads.create_index([("client_id", 1), ("created_at", -1)])
    await db.connect_inbox.create_index([("client_id", 1), ("message_id", 1)], unique=True)
    await db.connect_inbox.create_index([("client_id", 1), ("kind", 1), ("created_at", -1)])
    await db.lead_hits.create_index("at", expireAfterSeconds=3600)
    await db.lead_hits.create_index([("token", 1), ("ip", 1), ("at", 1)])
