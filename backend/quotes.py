import json
import re
import asyncio
import logging
import secrets
import uuid
from datetime import datetime, timezone, timedelta, date
from decimal import Decimal, ROUND_HALF_UP
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field, field_validator

from auth import require_client
from billing import enforce_trial_cap, record_usage
from business import profile_of, money, customer_email, deliver, logo_bytes, test_unit, send_failed, PUBLIC_BASE
from core import db, now_iso, EMAIL_RE, client_ip, undash
from doc_pdf import quote_pdf
from mailer import MailError
from models import User
from tools import tool_client, llm, model_of, voiced_json, signoff_of, SELF_REF

logger = logging.getLogger("fieldwork.quotes")
router = APIRouter(prefix="/api/portal/quotes", tags=["quotes"])
notes = APIRouter(prefix="/api/portal/notifications", tags=["notifications"])
public = APIRouter(prefix="/api/public/quotes", tags=["public"])
quote_client = tool_client("quote-generator")

CUSTOM = "Custom, set a price"
MSG_UNPRICED = "Set a price for every line before sending."
MSG_SEND_FAIL = "We couldn't send the email right now. Try again in a minute."
NOINDEX = {"X-Robots-Tag": "noindex, nofollow"}
STEPS = (3, 7)
_tasks: set = set()
CENT = Decimal("0.01")


def _d(x) -> Decimal:
    return Decimal(str(x))


def _q(x: Decimal) -> float:
    return float(x.quantize(CENT, rounding=ROUND_HALF_UP))


def today() -> str:
    return datetime.now(timezone.utc).date().isoformat()


# ---------- models ----------
class RateIn(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    unit: str = Field(default="each", max_length=40)
    unit_price: float = Field(ge=0, le=10_000_000)
    description: str = Field(default="", max_length=500)


class RateOut(RateIn):
    id: str


class Customer(BaseModel):
    name: str = Field(default="", max_length=160)
    email: str = Field(default="", max_length=254)
    phone: str = Field(default="", max_length=60)
    address: str = Field(default="", max_length=400)


class Line(BaseModel):
    id: str = Field(default_factory=lambda: uuid.uuid4().hex[:10])
    rate_id: Optional[str] = None
    name: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=500)
    unit: str = Field(default="", max_length=40)
    qty: float = Field(default=1, gt=0, le=100000)
    unit_price: Optional[float] = Field(default=None, ge=0, le=10_000_000)
    custom: bool = False

    @field_validator("unit_price")
    @classmethod
    def _cents(cls, v):
        return None if v is None else float(_d(v).quantize(CENT, rounding=ROUND_HALF_UP))


class LineOut(Line):
    total: Optional[float] = None


class DraftIn(BaseModel):
    customer: Customer
    job: str = Field(min_length=3, max_length=3000)


class QuoteIn(BaseModel):
    customer: Customer
    job: str = Field(default="", max_length=3000)
    lines: List[Line] = Field(default_factory=list, max_length=60)
    tax_rate: float = Field(ge=0, le=50)
    valid_until: date
    terms: str = Field(default="", max_length=2000)
    message: str = Field(default="", max_length=2000)
    reminders_on: bool = False


class QuoteOut(BaseModel):
    id: str
    number: str
    status: str
    customer: Customer
    job: str
    lines: List[LineOut]
    currency: str
    tax_rate: float
    subtotal: float
    tax: float
    total: float
    valid_until: str
    terms: str
    message: str = ""
    reminders_on: bool
    reminders_sent: List[int] = []
    missing_prices: bool
    public_url: Optional[str] = None
    sent_at: Optional[str] = None
    viewed_at: Optional[str] = None
    accepted: Optional[dict] = None
    declined: Optional[dict] = None
    created_at: str


# ---------- math (backend only, never the model) ----------
def calc(lines: List[dict], tax_rate: float) -> dict:
    sub = Decimal("0")
    out = []
    for ln in lines:
        total = None
        if ln.get("unit_price") is not None:
            t = (_d(ln["qty"]) * _d(ln["unit_price"])).quantize(CENT, rounding=ROUND_HALF_UP)
            sub += t
            total = float(t)
        out.append({**ln, "total": total})
    tax = (sub * _d(tax_rate) / 100).quantize(CENT, rounding=ROUND_HALF_UP)
    return {"lines": out, "subtotal": _q(sub), "tax": float(tax), "total": _q(sub + tax),
            "missing_prices": any(ln.get("unit_price") is None for ln in lines)}


def eff_status(q: dict) -> str:
    if q["status"] in ("Sent", "Viewed") and q["valid_until"] < today():
        return "Expired"
    return q["status"]


def out(q: dict) -> QuoteOut:
    c = calc(q["lines"], q["tax_rate"])
    return QuoteOut(id=q["_id"], number=q["number"], status=eff_status(q), customer=Customer(**q["customer"]), job=q.get("job", ""),
                    lines=[LineOut(**ln) for ln in c["lines"]], currency=q["currency"], tax_rate=q["tax_rate"], subtotal=c["subtotal"], tax=c["tax"],
                    total=c["total"], valid_until=q["valid_until"], terms=q.get("terms", ""), message=q.get("message", ""), reminders_on=bool(q.get("reminders_on")),
                    reminders_sent=q.get("reminders_sent", []), missing_prices=c["missing_prices"],
                    public_url=f"{PUBLIC_BASE}/q/{q['token']}" if q["status"] != "Draft" else None, sent_at=q.get("sent_at"),
                    viewed_at=q.get("viewed_at"), accepted=q.get("accepted"), declined=q.get("declined"), created_at=q["created_at"])


async def owned(qid: str, cid: str) -> dict:
    q = await db.quotes.find_one({"_id": qid, "client_id": cid})
    if not q:
        raise HTTPException(404, "Quote not found")
    return q


def _spawn(coro):
    t = asyncio.create_task(coro)
    _tasks.add(t)
    t.add_done_callback(_tasks.discard)


# ---------- rate card ----------
def rate_out(r: dict) -> RateOut:
    return RateOut(id=r["_id"], name=r["name"], unit=r.get("unit", ""), unit_price=r["unit_price"], description=r.get("description", ""))


@router.get("/rates", response_model=List[RateOut])
async def list_rates(doc: dict = Depends(quote_client)):
    return [rate_out(r) for r in await db.rate_items.find({"client_id": doc["_id"]}).sort("created_at", 1).to_list(500)]


@router.post("/rates", response_model=RateOut, status_code=201)
async def add_rate(body: RateIn, doc: dict = Depends(quote_client)):
    r = {"_id": uuid.uuid4().hex, "client_id": doc["_id"], **body.model_dump(), "created_at": now_iso()}
    await db.rate_items.insert_one(r)
    return rate_out(r)


@router.put("/rates/{rid}", response_model=RateOut)
async def edit_rate(rid: str, body: RateIn, doc: dict = Depends(quote_client)):
    res = await db.rate_items.find_one_and_update({"_id": rid, "client_id": doc["_id"]}, {"$set": body.model_dump()}, return_document=True)
    if not res:
        raise HTTPException(404, "Item not found")
    return rate_out(res)


@router.delete("/rates/{rid}", status_code=204)
async def delete_rate(rid: str, doc: dict = Depends(quote_client)):
    if not (await db.rate_items.delete_one({"_id": rid, "client_id": doc["_id"]})).deleted_count:
        raise HTTPException(404, "Item not found")
    return Response(status_code=204)


# ---------- drafting ----------
async def propose(doc: dict, rates: List[dict], job: str) -> List[dict]:
    card = "\n".join(f"{r['_id']} | {r['name']} | per {r.get('unit') or 'each'} | {r.get('description', '')}" for r in rates) or "(empty)"
    system = ("You turn a job description into quote lines for a small business. You never set or mention prices. "
              "You reply with one JSON object only.")
    prompt = f"""Rate card (id | name | unit | description):
{card}

Job description from the customer:
\"\"\"{job}\"\"\"

Pick the rate card items this job needs, with sensible quantities in each item's unit. Use only ids from the list above.
Any part of the job that no rate card item covers goes in "custom" as a short plain description (max 12 words). Do not stretch an item to cover different work.
Reply as: {{"lines": [{{"id": "<rate id>", "qty": <number>}}], "custom": [{{"description": "..."}}]}}"""
    by_id = {r["_id"]: r for r in rates}
    lines = []
    try:
        raw = await llm(model_of(doc), system, prompt)
        data = json.loads(raw[raw.find("{"): raw.rfind("}") + 1])
        for it in data.get("lines", [])[:40]:
            r = by_id.get(str(it.get("id")))
            qty = float(it.get("qty") or 1)
            if r and 0 < qty <= 100000:
                lines.append({"id": uuid.uuid4().hex[:10], "rate_id": r["_id"], "name": r["name"], "description": r.get("description", ""),
                              "unit": r.get("unit", ""), "qty": round(qty, 2), "unit_price": r["unit_price"], "custom": False})
        for it in data.get("custom", [])[:10]:
            d = undash(str(it.get("description", ""))).strip()[:200]
            if d:
                lines.append({"id": uuid.uuid4().hex[:10], "rate_id": None, "name": d, "description": CUSTOM, "unit": "", "qty": 1,
                              "unit_price": None, "custom": True})
    except Exception as e:
        logger.warning("Quote proposal failed: %s", e)
    return lines or [{"id": uuid.uuid4().hex[:10], "rate_id": None, "name": job[:200], "description": CUSTOM, "unit": "", "qty": 1,
                      "unit_price": None, "custom": True}]


async def cover_message(doc: dict, prof, job: str) -> str:
    """The quote's written cover note, in the brand voice. It never sees or states prices, quantities, totals or terms."""
    system = ("You write the short cover note a small business sends with a quote. Plain text, 2 or 3 sentences, no greeting and no sign-off "
              "(both are added for you). Never mention prices, amounts, totals, quantities, discounts, taxes, dates or payment terms. "
              "Never use em dashes or en dashes. Never mention being an AI. Reply with one JSON object only.")
    prompt = f'Business: {prof.business_name}\nThe job the customer asked about:\n"""{job[:1500]}"""\nReply as: {{"message": "..."}}'
    try:
        msg = undash(str((await voiced_json(doc, system, prompt, business=prof.business_name)).get("message") or "")).strip()[:1200]
    except Exception as e:
        logger.warning("Quote cover note failed: %s", e)
        return ""
    return "" if re.search(r"[$€£¥]|\d", msg) or SELF_REF.search(msg) else msg


async def next_number(cid: str) -> str:
    c = await db.counters.find_one_and_update({"_id": f"quote:{cid}"}, {"$inc": {"seq": 1}}, upsert=True, return_document=True)
    return f"Q-{c['seq']:04d}"


@router.get("", response_model=List[QuoteOut])
async def list_quotes(doc: dict = Depends(quote_client)):
    return [out(q) for q in await db.quotes.find({"client_id": doc["_id"]}).sort("created_at", -1).to_list(500)]


@router.post("/draft", response_model=QuoteOut, status_code=201)
async def draft(body: DraftIn, doc: dict = Depends(quote_client)):
    await enforce_trial_cap(doc, "quote-generator")
    if body.customer.email and not EMAIL_RE.match(body.customer.email.strip()):
        raise HTTPException(422, "Enter a valid customer email")
    prof = profile_of(doc)
    rates = await db.rate_items.find({"client_id": doc["_id"]}).to_list(500)
    lines = await propose(doc, rates, body.job.strip())
    message = await cover_message(doc, prof, body.job.strip()) if body.job.strip() else ""
    q = {"_id": uuid.uuid4().hex, "client_id": doc["_id"], "number": await next_number(doc["_id"]), "status": "Draft",
         "customer": body.customer.model_dump(), "job": body.job.strip(), "lines": lines, "currency": prof.currency, "tax_rate": prof.tax_rate,
         "valid_until": (datetime.now(timezone.utc).date() + timedelta(days=prof.quote_validity_days)).isoformat(), "terms": prof.payment_terms,
         "message": message, "signoff": signoff_of(doc, prof.business_name),
         "reminders_on": False, "reminders_sent": [], "token": secrets.token_urlsafe(24), "created_at": now_iso()}
    await db.quotes.insert_one(q)
    await record_usage(doc, "quote-generator")
    return out(q)


@router.get("/{qid}", response_model=QuoteOut)
async def get_quote(qid: str, doc: dict = Depends(quote_client)):
    return out(await owned(qid, doc["_id"]))


@router.put("/{qid}", response_model=QuoteOut)
async def update_quote(qid: str, body: QuoteIn, doc: dict = Depends(quote_client)):
    q = await owned(qid, doc["_id"])
    if q["status"] != "Draft":
        upd = {"reminders_on": body.reminders_on}
    else:
        lines = [ln.model_dump() for ln in body.lines]
        upd = {"customer": body.customer.model_dump(), "job": body.job, "lines": lines, "tax_rate": body.tax_rate,
               "valid_until": body.valid_until.isoformat(), "terms": body.terms, "message": undash(body.message), "reminders_on": body.reminders_on}
    await db.quotes.update_one({"_id": qid}, {"$set": {**upd, "updated_at": now_iso()}})
    return out(await owned(qid, doc["_id"]))


@router.delete("/{qid}", status_code=204)
async def delete_quote(qid: str, doc: dict = Depends(quote_client)):
    q = await owned(qid, doc["_id"])
    if q["status"] != "Draft":
        raise HTTPException(409, "Only drafts can be deleted")
    await db.quotes.delete_one({"_id": qid})
    return Response(status_code=204)


def quote_email(q: dict, prof, kind: str = "send") -> tuple:
    c = calc(q["lines"], q["tax_rate"])
    first = (q["customer"].get("name") or "").split(" ")[0]
    link = f"{PUBLIC_BASE}/q/{q['token']}"
    when = datetime.fromisoformat(q["valid_until"]).strftime("%B %-d, %Y")
    if kind == "send":
        heading = f"Your quote {q['number']}"
        paras = [f"Hi {first}," if first else "Hi,", *([q["message"]] if q.get("message") else []),
                 f"{'It' if q.get('message') else f'Thanks for asking {prof.business_name} for a quote. It'} comes to {money(c['total'], q['currency'])} and is valid until {when}.",
                 "You can read it, download a PDF and accept it online.", *([q["signoff"]] if q.get("message") and q.get("signoff") else [])]
    else:
        heading = f"A reminder about quote {q['number']}"
        paras = [f"Hi {first}," if first else "Hi,", f"Just checking you got our quote for {money(c['total'], q['currency'])}. It's valid until {when}.",
                 "If you have any questions, reply to this email."]
    return customer_email(prof, heading, paras, ("View your quote", link))


@router.post("/{qid}/send", response_model=QuoteOut)
async def send_quote(qid: str, doc: dict = Depends(quote_client)):
    q = await owned(qid, doc["_id"])
    if q["status"] != "Draft":
        raise HTTPException(409, "This quote was already sent")
    if not q["lines"]:
        raise HTTPException(422, "Add at least one line before sending.")
    if calc(q["lines"], q["tax_rate"])["missing_prices"]:
        raise HTTPException(422, MSG_UNPRICED)
    to = (q["customer"].get("email") or "").strip()
    if not EMAIL_RE.match(to):
        raise HTTPException(422, "Add the customer's email before sending.")
    prof = profile_of(doc)
    html, text = quote_email(q, prof)
    try:
        mid = await deliver(to=to, subject=f"Quote {q['number']} from {prof.business_name}", html=html, text=text,
                            reply_to=prof.email or doc["email"], from_name=prof.business_name, idempotency_key=f"quote-{qid}")
    except MailError as e:
        logger.warning("Quote send failed: %s", e)
        raise send_failed(e)
    await db.quotes.update_one({"_id": qid, "status": "Draft"}, {"$set": {"status": "Sent", "sent_at": now_iso(), "message_id": mid}})
    return out(await owned(qid, doc["_id"]))


@router.get("/{qid}/pdf")
async def portal_pdf(qid: str, doc: dict = Depends(quote_client)):
    return await _pdf(await owned(qid, doc["_id"]), doc)


async def _pdf(q: dict, doc: dict) -> Response:
    prof = profile_of(doc)
    data = await asyncio.to_thread(quote_pdf, {**q, **calc(q["lines"], q["tax_rate"])}, prof, await logo_bytes(doc), lambda v: money(v, q["currency"]) if v is not None else CUSTOM)
    return Response(content=data, media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="{q["number"]}.pdf"', **NOINDEX})


# ---------- notifications (portal) ----------
class Note(BaseModel):
    id: str
    kind: str
    text: str
    link: str
    read: bool
    created_at: str


@notes.get("", response_model=List[Note])
async def list_notes(user: User = Depends(require_client)):
    docs = await db.notifications.find({"client_id": user.id}).sort("created_at", -1).to_list(50)
    return [Note(id=d["_id"], kind=d["kind"], text=d["text"], link=d["link"], read=d["read"], created_at=d["created_at"]) for d in docs]


@notes.post("/read", status_code=204)
async def read_notes(user: User = Depends(require_client)):
    await db.notifications.update_many({"client_id": user.id, "read": False}, {"$set": {"read": True}})
    return Response(status_code=204)


async def notify(doc: dict, kind: str, text: str, link: str, subject: str):
    await db.notifications.insert_one({"_id": uuid.uuid4().hex, "client_id": doc["_id"], "kind": kind, "text": text, "link": link,
                                       "read": False, "created_at": now_iso()})
    from trial import branded_email
    html, plain = branded_email("Update", subject, doc.get("name") or "", [text], ("Open your portal", f"{PUBLIC_BASE}{link}"))
    try:
        await deliver(to=doc["email"], subject=subject, html=html, text=plain)
    except MailError as e:
        logger.warning("Client notification not sent: %s", e)


# ---------- public quote page ----------
class PublicQuote(BaseModel):
    number: str
    status: str
    business: dict
    customer_name: str
    job: str
    lines: List[LineOut]
    currency: str
    tax_rate: float
    subtotal: float
    tax: float
    total: float
    valid_until: str
    terms: str
    accepted: Optional[dict] = None
    declined: Optional[dict] = None
    expired_message: Optional[str] = None


async def by_token(token: str) -> tuple:
    q = await db.quotes.find_one({"token": token, "status": {"$ne": "Draft"}}) if len(token) >= 20 else None
    if not q:
        raise HTTPException(404, "Quote not found", headers=NOINDEX)
    return q, await db.users.find_one({"_id": q["client_id"]})


def public_out(q: dict, doc: dict) -> PublicQuote:
    o, prof = out(q), profile_of(doc)
    biz = {"name": prof.business_name, "color": prof.brand_color, "logo_url": prof.logo_url, "address": prof.address, "phone": prof.phone, "email": prof.email}
    return PublicQuote(number=o.number, status=o.status, business=biz, customer_name=o.customer.name, job=o.job, lines=o.lines, currency=o.currency,
                       tax_rate=o.tax_rate, subtotal=o.subtotal, tax=o.tax, total=o.total, valid_until=o.valid_until, terms=o.terms,
                       accepted={"name": q["accepted"]["name"], "at": q["accepted"]["at"]} if q.get("accepted") else None,
                       declined={"at": q["declined"]["at"]} if q.get("declined") else None,
                       expired_message=f"This quote has expired. Contact {prof.business_name} for an updated quote." if o.status == "Expired" else None)


@public.get("/{token}", response_model=PublicQuote)
async def public_quote(token: str, response: Response):
    q, doc = await by_token(token)
    response.headers.update(NOINDEX)
    if q["status"] == "Sent" and eff_status(q) == "Sent":
        await db.quotes.update_one({"_id": q["_id"], "status": "Sent"}, {"$set": {"status": "Viewed", "viewed_at": now_iso()}})
        q = await db.quotes.find_one({"_id": q["_id"]})
    return public_out(q, doc)


class AcceptIn(BaseModel):
    name: str = Field(default="", max_length=160)


class DeclineIn(BaseModel):
    reason: str = Field(default="", max_length=1000)


def _open(q: dict):
    st = eff_status(q)
    if st == "Expired":
        raise HTTPException(409, "This quote has expired.")
    if st not in ("Sent", "Viewed"):
        raise HTTPException(409, f"This quote is already {st.lower()}.")


@public.post("/{token}/accept", response_model=PublicQuote)
async def accept(token: str, body: AcceptIn, request: Request, response: Response):
    q, doc = await by_token(token)
    _open(q)
    name = " ".join(body.name.split())
    if len(name) < 2:
        raise HTTPException(422, "Type your full name to accept.")
    rec = {"name": name, "at": now_iso(), "ip": client_ip(request)}
    res = await db.quotes.update_one({"_id": q["_id"], "status": {"$in": ["Sent", "Viewed"]}}, {"$set": {"status": "Accepted", "accepted": rec}})
    if not res.modified_count:
        raise HTTPException(409, "This quote was already answered.")
    _spawn(notify(doc, "quote_accepted", f"{name} accepted quote {q['number']} ({money(calc(q['lines'], q['tax_rate'])['total'], q['currency'])}).",
                  f"/portal/quotes?open={q['_id']}", f"Quote {q['number']} accepted"))
    response.headers.update(NOINDEX)
    return public_out(await db.quotes.find_one({"_id": q["_id"]}), doc)


@public.post("/{token}/decline", response_model=PublicQuote)
async def decline(token: str, body: DeclineIn, response: Response):
    q, doc = await by_token(token)
    _open(q)
    reason = body.reason.strip()
    res = await db.quotes.update_one({"_id": q["_id"], "status": {"$in": ["Sent", "Viewed"]}},
                                     {"$set": {"status": "Declined", "declined": {"reason": reason, "at": now_iso()}}})
    if not res.modified_count:
        raise HTTPException(409, "This quote was already answered.")
    who = q["customer"].get("name") or "Your customer"
    _spawn(notify(doc, "quote_declined", f"{who} declined quote {q['number']}." + (f" Reason: {reason}" if reason else ""),
                  f"/portal/quotes?open={q['_id']}", f"Quote {q['number']} declined"))
    response.headers.update(NOINDEX)
    return public_out(await db.quotes.find_one({"_id": q["_id"]}), doc)


@public.get("/{token}/pdf")
async def public_pdf(token: str):
    q, doc = await by_token(token)
    return await _pdf(q, doc)


# ---------- reminders 3 and 7 days after sending ----------
async def quote_tick():
    now = datetime.now(timezone.utc)
    async for q in db.quotes.find({"status": {"$in": ["Sent", "Viewed"]}, "reminders_on": True, "reminders_sent.1": {"$exists": False}}):
        if eff_status(q) == "Expired":
            continue
        doc = await db.users.find_one({"_id": q["client_id"]})
        unit = test_unit(doc)
        sent = datetime.fromisoformat(q["sent_at"])
        step = next((d for d in STEPS if d not in q.get("reminders_sent", []) and sent + d * unit <= now), None)
        if step is None:
            continue
        claimed = await db.quotes.update_one({"_id": q["_id"], "reminders_sent": {"$ne": step}, "status": {"$in": ["Sent", "Viewed"]}},
                                             {"$addToSet": {"reminders_sent": step}})
        if not claimed.modified_count:
            continue
        prof = profile_of(doc)
        html, text = quote_email(q, prof, "reminder")
        try:
            await deliver(to=q["customer"]["email"], subject=f"Reminder: quote {q['number']} from {prof.business_name}", html=html, text=text,
                          reply_to=prof.email or doc["email"], from_name=prof.business_name, idempotency_key=f"quote-{q['_id']}-r{step}")
        except MailError as e:
            logger.warning("Quote reminder failed, will retry: %s", e)
            await db.quotes.update_one({"_id": q["_id"]}, {"$pull": {"reminders_sent": step}})


async def quote_loop():
    while True:
        try:
            await quote_tick()
        except Exception as e:
            logger.warning("Quote loop error: %s", e)
        await asyncio.sleep(20)


async def ensure_quote_indexes():
    await db.quotes.create_index("token", unique=True)
    await db.quotes.create_index([("client_id", 1), ("created_at", -1)])
    await db.rate_items.create_index("client_id")
    await db.notifications.create_index([("client_id", 1), ("created_at", -1)])
    await db.trial_usage.create_index([("client_id", 1), ("slug", 1), ("at", 1)])
