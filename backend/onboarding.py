import asyncio
import json
import logging
import re
import secrets
import uuid
from datetime import datetime, timezone, date
from typing import List, Optional, Literal, Union

from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from billing import enforce_trial_cap, record_usage
from business import profile_of, customer_email, deliver, logo_bytes, test_unit, send_failed, PUBLIC_BASE
from core import db, now_iso, EMAIL_RE, undash
from doc_pdf import branded_doc, P
from mailer import MailError
from quotes import notify, NOINDEX, _spawn
from tools import tool_client, llm, model_of, voice_of
from reportlab.platypus import Spacer, ListFlowable, ListItem

logger = logging.getLogger("fieldwork.onboarding")
router = APIRouter(prefix="/api/portal/onboarding", tags=["onboarding"])
public = APIRouter(prefix="/api/public/onboarding", tags=["public"])
onb_client = tool_client("client-onboarding-docs")
TYPES = ["short_text", "long_text", "email", "phone", "date", "single_choice", "multiple_choice", "checkbox"]
BLANK = "[To confirm: "
STEPS = (2, 5)
MSG_REQ = "This field is required"


# ---------- models ----------
class TimelineItem(BaseModel):
    step: str = Field(max_length=160)
    detail: str = Field(default="", max_length=800)


class Faq(BaseModel):
    q: str = Field(max_length=300)
    a: str = Field(max_length=1500)


class Pack(BaseModel):
    welcome: str = Field(default="", max_length=5000)
    timeline: List[TimelineItem] = Field(default_factory=list, max_length=15)
    checklist: List[str] = Field(default_factory=list, max_length=25)
    faqs: List[Faq] = Field(default_factory=list, max_length=15)
    contact: str = Field(default="", max_length=1000)


class FormField(BaseModel):
    id: str = Field(default_factory=lambda: uuid.uuid4().hex[:8], max_length=20)
    label: str = Field(min_length=1, max_length=200)
    type: Literal["short_text", "long_text", "email", "phone", "date", "single_choice", "multiple_choice", "checkbox"]
    required: bool = False
    options: List[str] = Field(default_factory=list, max_length=20)


class TemplateIn(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    pack: Pack
    form: List[FormField] = Field(default_factory=list, max_length=40)


class TemplateOut(TemplateIn):
    id: str
    service: str
    created_at: str
    sends: int = 0


class GenIn(BaseModel):
    service: str = Field(min_length=3, max_length=2000)


class SendIn(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    email: str = Field(max_length=254)
    reminders_on: bool = False


class SendOut(BaseModel):
    id: str
    template_id: str
    template_name: str
    customer: dict
    status: str
    reminders_on: bool
    reminders_sent: List[int] = []
    answers: Optional[List[dict]] = None
    public_url: str
    sent_at: str
    opened_at: Optional[str] = None
    completed_at: Optional[str] = None


class SubmitIn(BaseModel):
    answers: dict = Field(default_factory=dict)


# ---------- helpers ----------
def tpl_out(t: dict, sends: int = 0) -> TemplateOut:
    return TemplateOut(id=t["_id"], name=t["name"], service=t.get("service", ""), pack=Pack(**t["pack"]), form=[FormField(**f) for f in t["form"]],
                       created_at=t["created_at"], sends=sends)


def send_out(s: dict) -> SendOut:
    return SendOut(id=s["_id"], template_id=s["template_id"], template_name=s["name"], customer=s["customer"], status=s["status"],
                   reminders_on=bool(s.get("reminders_on")), reminders_sent=s.get("reminders_sent", []), answers=s.get("answers"),
                   public_url=f"{PUBLIC_BASE}/onboard/{s['token']}", sent_at=s["sent_at"], opened_at=s.get("opened_at"), completed_at=s.get("completed_at"))


async def owned_tpl(tid: str, cid: str) -> dict:
    t = await db.onboarding_templates.find_one({"_id": tid, "client_id": cid})
    if not t:
        raise HTTPException(404, "Template not found")
    return t


def _clean(x):
    if isinstance(x, str):
        return undash(x).strip()
    if isinstance(x, list):
        return [_clean(i) for i in x]
    if isinstance(x, dict):
        return {k: _clean(v) for k, v in x.items()}
    return x


async def generate_pack(doc: dict, service: str) -> tuple:
    prof = profile_of(doc)
    v = voice_of(doc)
    facts = "\n".join(f"- {k}: {val}" for k, val in [("Business name", prof.business_name), ("Address", prof.address), ("Phone", prof.phone),
                                                     ("Email", prof.email), ("Payment terms", prof.payment_terms)] if val)
    system = ("You write onboarding packs for a small business's new customers, in the business's own voice. "
              "Use only the facts given. Never invent prices, dates, durations, names, policies or contact details. Where a fact is needed but unknown, "
              f"write a marked blank exactly like {BLANK}what is unknown]. Never use em dashes or en dashes. Never mention AI. Reply with one JSON object only.")
    prompt = f"""Business facts (the only facts you may state):
{facts or '- (none given)'}
Brand voice: {v.tone or 'Friendly'}. {v.description or ''} Sign-off: {v.signoff or prof.business_name}

The service the customer is starting:
\"\"\"{service}\"\"\"

Write:
- welcome: a welcome letter (120 to 200 words, short paragraphs separated by a blank line)
- timeline: 4 to 6 "what to expect" steps, each with step and detail
- checklist: 4 to 8 things the customer should prepare or do
- faqs: 4 to 6 questions with answers
- contact: a short contact block using only the business facts above
- form: an intake form of 5 to 10 fields to collect what the business needs. Each field has label, type (one of {', '.join(TYPES)}), required (true/false) and options (only for single_choice or multiple_choice).

Reply as: {{"welcome": "...", "timeline": [{{"step": "...", "detail": "..."}}], "checklist": ["..."], "faqs": [{{"q": "...", "a": "..."}}], "contact": "...", "form": [{{"label": "...", "type": "short_text", "required": true, "options": []}}]}}"""
    try:
        raw = await llm(model_of(doc), system, prompt, timeout=60)
        data = _clean(json.loads(raw[raw.find("{"): raw.rfind("}") + 1]))
        pack = Pack(welcome=str(data.get("welcome", ""))[:5000],
                    timeline=[TimelineItem(step=str(t.get("step", ""))[:160], detail=str(t.get("detail", ""))[:800]) for t in data.get("timeline", [])[:15]],
                    checklist=[str(c)[:300] for c in data.get("checklist", [])[:25]],
                    faqs=[Faq(q=str(f.get("q", ""))[:300], a=str(f.get("a", ""))[:1500]) for f in data.get("faqs", [])[:15]],
                    contact=str(data.get("contact", ""))[:1000])
        form = []
        for f in data.get("form", [])[:40]:
            t = f.get("type") if f.get("type") in TYPES else "short_text"
            opts = [str(o)[:120] for o in f.get("options", [])][:20] if t in ("single_choice", "multiple_choice") else []
            if t in ("single_choice", "multiple_choice") and len(opts) < 2:
                t, opts = "short_text", []
            form.append(FormField(label=str(f.get("label", "Question"))[:200] or "Question", type=t, required=bool(f.get("required")), options=opts))
    except Exception as e:
        logger.warning("Onboarding generation failed: %s", e)
        raise HTTPException(502, "We couldn't write the pack just now. Try again.")
    if not pack.welcome or not form:
        raise HTTPException(502, "We couldn't write the pack just now. Try again.")
    return pack, form


# ---------- templates ----------
@router.post("/generate", response_model=TemplateOut, status_code=201)
async def generate(body: GenIn, doc: dict = Depends(onb_client)):
    await enforce_trial_cap(doc, "client-onboarding-docs")
    pack, form = await generate_pack(doc, body.service.strip())
    name = body.service.strip().split("\n")[0][:80]
    t = {"_id": uuid.uuid4().hex, "client_id": doc["_id"], "name": name, "service": body.service.strip(), "pack": pack.model_dump(),
         "form": [f.model_dump() for f in form], "created_at": now_iso()}
    await db.onboarding_templates.insert_one(t)
    await record_usage(doc, "client-onboarding-docs")
    return tpl_out(t)


@router.get("/templates", response_model=List[TemplateOut])
async def list_templates(doc: dict = Depends(onb_client)):
    ts = await db.onboarding_templates.find({"client_id": doc["_id"]}).sort("created_at", -1).to_list(200)
    return [tpl_out(t, await db.onboarding_sends.count_documents({"template_id": t["_id"]})) for t in ts]


@router.put("/templates/{tid}", response_model=TemplateOut)
async def save_template(tid: str, body: TemplateIn, doc: dict = Depends(onb_client)):
    await owned_tpl(tid, doc["_id"])
    for f in body.form:
        if f.type in ("single_choice", "multiple_choice") and len([o for o in f.options if o.strip()]) < 2:
            raise HTTPException(422, f"Give \"{f.label}\" at least 2 options")
    await db.onboarding_templates.update_one({"_id": tid}, {"$set": {"name": body.name, "pack": _clean(body.pack.model_dump()),
                                                                     "form": [f.model_dump() for f in body.form], "updated_at": now_iso()}})
    return tpl_out(await owned_tpl(tid, doc["_id"]))


@router.delete("/templates/{tid}", status_code=204)
async def delete_template(tid: str, doc: dict = Depends(onb_client)):
    await owned_tpl(tid, doc["_id"])
    await db.onboarding_templates.delete_one({"_id": tid})
    return Response(status_code=204)


def onb_email(s: dict, prof, kind: str = "send") -> tuple:
    first = s["customer"]["name"].split(" ")[0]
    link = f"{PUBLIC_BASE}/onboard/{s['token']}"
    if kind == "send":
        return customer_email(prof, f"Welcome to {prof.business_name}", [f"Hi {first},", "We're glad to have you. Your welcome pack has everything you need to get started: what to expect, a short checklist and answers to common questions.",
                                                                       "There's also a short form so we can set things up properly. It takes a few minutes."], ("Open your welcome pack", link))
    return customer_email(prof, "A quick reminder about your welcome form", [f"Hi {first},", "When you have a few minutes, please fill in the short form in your welcome pack so we can get everything ready for you."],
                          ("Open your welcome pack", link))


@router.post("/templates/{tid}/send", response_model=SendOut, status_code=201)
async def send(tid: str, body: SendIn, doc: dict = Depends(onb_client)):
    t = await owned_tpl(tid, doc["_id"])
    if BLANK.lower() in json.dumps(t["pack"]).lower():
        raise HTTPException(422, "Fill in every [To confirm: ...] blank before sending this pack.")
    email = body.email.strip().lower()
    if not EMAIL_RE.match(email):
        raise HTTPException(422, "Enter a valid customer email")
    prof = profile_of(doc)
    s = {"_id": uuid.uuid4().hex, "client_id": doc["_id"], "template_id": tid, "name": t["name"], "pack": t["pack"], "form": t["form"],
         "customer": {"name": body.name.strip(), "email": email}, "status": "Sent", "token": secrets.token_urlsafe(24),
         "reminders_on": body.reminders_on, "reminders_sent": [], "sent_at": now_iso()}
    html, text = onb_email(s, prof)
    try:
        s["message_id"] = await deliver(to=email, subject=f"Welcome to {prof.business_name}: your welcome pack", html=html, text=text,
                                        reply_to=prof.email or doc["email"], from_name=prof.business_name, idempotency_key=f"onb-{s['_id']}")
    except MailError as e:
        logger.warning("Onboarding send failed: %s", e)
        raise send_failed(e)
    await db.onboarding_sends.insert_one(s)
    return send_out(s)


@router.get("/sends", response_model=List[SendOut])
async def list_sends(doc: dict = Depends(onb_client)):
    return [send_out(s) for s in await db.onboarding_sends.find({"client_id": doc["_id"]}).sort("sent_at", -1).to_list(500)]


class RemIn(BaseModel):
    reminders_on: bool


@router.patch("/sends/{sid}", response_model=SendOut)
async def set_reminders(sid: str, body: RemIn, doc: dict = Depends(onb_client)):
    s = await db.onboarding_sends.find_one_and_update({"_id": sid, "client_id": doc["_id"]}, {"$set": {"reminders_on": body.reminders_on}}, return_document=True)
    if not s:
        raise HTTPException(404, "Not found")
    return send_out(s)


# ---------- PDF ----------
def pack_pdf(name: str, pack: dict, customer: Optional[dict], prof, logo) -> bytes:
    body = [P(p.strip()) for p in pack["welcome"].split("\n\n") if p.strip()]
    body = [x for b in body for x in (b, Spacer(1, 6))]
    if pack["timeline"]:
        body += [Spacer(1, 10), P("WHAT TO EXPECT", "label")]
        body += [x for i, t in enumerate(pack["timeline"], 1) for x in (P(f"{i}. {t['step']}", "cell"), P(t.get("detail", ""), "muted"), Spacer(1, 4))]
    if pack["checklist"]:
        body += [Spacer(1, 10), P("CHECKLIST", "label"), ListFlowable([ListItem(P(c), value="square") for c in pack["checklist"]], bulletType="bullet", start="square", leftIndent=12)]
    if pack["faqs"]:
        body += [Spacer(1, 10), P("QUESTIONS", "label")] + [x for f in pack["faqs"] for x in (P(f["q"], "cell"), P(f["a"], "muted"), Spacer(1, 4))]
    if pack.get("contact"):
        body += [Spacer(1, 10), P("CONTACT", "label"), P(pack["contact"])]
    return branded_doc(prof, logo, name, [("Welcome pack", prof.business_name), ("Date", date.today().isoformat())],
                       "Prepared for", [customer["name"]] if customer else ["Your new customer"], body)


@router.get("/templates/{tid}/pdf")
async def template_pdf(tid: str, doc: dict = Depends(onb_client)):
    t = await owned_tpl(tid, doc["_id"])
    data = await asyncio.to_thread(pack_pdf, t["name"], t["pack"], None, profile_of(doc), await logo_bytes(doc))
    return Response(content=data, media_type="application/pdf", headers={"Content-Disposition": 'inline; filename="welcome-pack.pdf"', **NOINDEX})


# ---------- public onboarding page ----------
async def by_token(token: str) -> tuple:
    s = await db.onboarding_sends.find_one({"token": token}) if len(token) >= 20 else None
    if not s:
        raise HTTPException(404, "Not found", headers=NOINDEX)
    return s, await db.users.find_one({"_id": s["client_id"]})


@public.get("/{token}")
async def public_view(token: str, response: Response):
    s, doc = await by_token(token)
    if s["status"] == "Sent":
        await db.onboarding_sends.update_one({"_id": s["_id"], "status": "Sent"}, {"$set": {"status": "Opened", "opened_at": now_iso()}})
        s["status"] = "Opened"
    prof = profile_of(doc)
    response.headers.update(NOINDEX)
    return {"business": {"name": prof.business_name, "color": prof.brand_color, "logo_url": prof.logo_url, "address": prof.address, "phone": prof.phone, "email": prof.email},
            "name": s["name"], "customer_name": s["customer"]["name"], "pack": s["pack"], "form": s["form"], "status": s["status"]}


@public.get("/{token}/pdf")
async def public_pdf(token: str):
    s, doc = await by_token(token)
    data = await asyncio.to_thread(pack_pdf, s["name"], s["pack"], s["customer"], profile_of(doc), await logo_bytes(doc))
    return Response(content=data, media_type="application/pdf", headers={"Content-Disposition": 'inline; filename="welcome-pack.pdf"', **NOINDEX})


def check_answer(f: dict, v) -> Union[str, None, tuple]:
    """Returns (clean value,) or an error string."""
    empty = v in (None, "", [], False)
    if empty:
        return MSG_REQ if f["required"] else ("" if f["type"] != "multiple_choice" else [],)
    t = f["type"]
    if t == "checkbox":
        return (v is True,) if isinstance(v, bool) else "Tick or untick this box"
    if t == "multiple_choice":
        if not isinstance(v, list) or any(x not in f["options"] for x in v):
            return "Pick from the options given"
        return (v,)
    if not isinstance(v, str):
        return "Enter a valid answer"
    v = v.strip()[:5000]
    if t == "email" and not EMAIL_RE.match(v):
        return "Enter a valid email"
    if t == "phone" and not re.fullmatch(r"[+()\d\s.\-]{6,30}", v):
        return "Enter a valid phone number"
    if t == "date":
        try:
            date.fromisoformat(v)
        except ValueError:
            return "Enter a valid date"
    if t == "single_choice" and v not in f["options"]:
        return "Pick one of the options"
    return (v,)


@public.post("/{token}/submit")
async def submit(token: str, body: SubmitIn):
    s, doc = await by_token(token)
    if s["status"] == "Completed":
        raise HTTPException(409, "This form was already submitted. Thank you.")
    errors, answers = {}, []
    for f in s["form"]:
        r = check_answer(f, body.answers.get(f["id"]))
        if isinstance(r, str):
            errors[f["id"]] = r
        else:
            answers.append({"id": f["id"], "label": f["label"], "type": f["type"], "value": r[0]})
    if errors:
        return JSONResponse(status_code=422, content={"detail": "Please fix the highlighted fields.", "errors": errors}, headers=NOINDEX)
    res = await db.onboarding_sends.update_one({"_id": s["_id"], "status": {"$ne": "Completed"}},
                                               {"$set": {"status": "Completed", "answers": answers, "completed_at": now_iso()}})
    if res.modified_count:
        _spawn(notify(doc, "onboarding_completed", f"{s['customer']['name']} completed the intake form for {s['name']}.",
                      "/portal/onboarding", f"{s['customer']['name']} completed their onboarding form"))
    return JSONResponse(content={"message": f"Thanks, {s['customer']['name'].split(' ')[0]}. {profile_of(doc).business_name} has your answers."}, headers=NOINDEX)


# ---------- reminders 2 and 5 days after sending ----------
async def onb_tick():
    now = datetime.now(timezone.utc)
    async for s in db.onboarding_sends.find({"status": {"$in": ["Sent", "Opened"]}, "reminders_on": True, "reminders_sent.1": {"$exists": False}}):
        doc = await db.users.find_one({"_id": s["client_id"]})
        sent = datetime.fromisoformat(s["sent_at"])
        step = next((d for d in STEPS if d not in s.get("reminders_sent", []) and sent + d * test_unit(doc) <= now), None)
        if step is None:
            continue
        ok = await db.onboarding_sends.update_one({"_id": s["_id"], "reminders_sent": {"$ne": step}, "status": {"$in": ["Sent", "Opened"]}},
                                                  {"$addToSet": {"reminders_sent": step}})
        if not ok.modified_count:
            continue
        prof = profile_of(doc)
        html, text = onb_email(s, prof, "reminder")
        try:
            await deliver(to=s["customer"]["email"], subject=f"Reminder: your {prof.business_name} welcome form", html=html, text=text,
                          reply_to=prof.email or doc["email"], from_name=prof.business_name, idempotency_key=f"onb-{s['_id']}-r{step}")
        except MailError as e:
            logger.warning("Onboarding reminder failed, will retry: %s", e)
            await db.onboarding_sends.update_one({"_id": s["_id"]}, {"$pull": {"reminders_sent": step}})


async def onb_loop():
    while True:
        try:
            await onb_tick()
        except Exception as e:
            logger.warning("Onboarding loop error: %s", e)
        await asyncio.sleep(20)


async def ensure_onboarding_indexes():
    await db.onboarding_sends.create_index("token", unique=True)
    await db.onboarding_sends.create_index([("client_id", 1), ("sent_at", -1)])
    await db.onboarding_templates.create_index("client_id")
