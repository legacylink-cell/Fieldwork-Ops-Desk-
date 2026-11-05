import csv
import io
import json
import logging
import re
import secrets
import uuid
from datetime import datetime, timezone, timedelta, date, time as dtime
from zoneinfo import ZoneInfo
from decimal import Decimal, ROUND_HALF_UP
from typing import List, Optional, Literal

from fastapi import APIRouter, Depends, HTTPException, Response, UploadFile, File
from pydantic import BaseModel, Field

from billing import enforce_trial_cap, record_usage, tool_usage, BY_SLUG, TRIAL_CAPS
from business import profile_of, money, customer_email, test_unit, PUBLIC_BASE
from core import db, now_iso, EMAIL_RE, undash, current_month
from mailer import send_email, MailError
from quotes import notify, NOINDEX, _spawn
from storage import put_object, get_object
from tool_catalog import in_trial
from tools import tool_client, llm, model_of, voice_of, voiced_json

logger = logging.getLogger("fieldwork.invoices")
router = APIRouter(prefix="/api/portal/chaser", tags=["invoices"])
public = APIRouter(prefix="/api/public/invoices", tags=["public"])
inv_client = tool_client("invoice-chaser")

SCHEDULE = [-3, 0, 3, 10, 21]
PLACEHOLDERS = ["customer_name", "invoice_number", "amount", "due_date", "days_overdue", "pay_link"]
DEFAULT_STEPS = [
    {"subject": "Invoice {invoice_number} is due on {due_date}", "body": "Hi {customer_name},\n\nA friendly heads-up that invoice {invoice_number} for {amount} is due on {due_date}.\n\nYou can pay here: {pay_link}\n\nThanks,"},
    {"subject": "Invoice {invoice_number} is due today", "body": "Hi {customer_name},\n\nJust a reminder that invoice {invoice_number} for {amount} is due today.\n\nPay here: {pay_link}\n\nThank you,"},
    {"subject": "Invoice {invoice_number} is now overdue", "body": "Hi {customer_name},\n\nInvoice {invoice_number} for {amount} was due on {due_date} and is now {days_overdue} days overdue. Could you take a look when you get a moment?\n\nPay here: {pay_link}\n\nThanks,"},
    {"subject": "Second reminder: invoice {invoice_number}", "body": "Hi {customer_name},\n\nWe still haven't received payment for invoice {invoice_number} ({amount}), which is {days_overdue} days overdue. Please arrange payment this week, or reply if there's a problem we can help with.\n\nPay here: {pay_link}\n\nThank you,"},
    {"subject": "Final reminder: invoice {invoice_number} is {days_overdue} days overdue", "body": "Hi {customer_name},\n\nThis is our final reminder about invoice {invoice_number} for {amount}, now {days_overdue} days overdue. Please pay today or reply to let us know when payment will be made.\n\nPay here: {pay_link}\n\nThanks,"},
]
LIVE = ("Scheduled", "Waiting", "Sending")
CENT = Decimal("0.01")
MSG_BAD_EMAIL = "Invalid customer email"
MSG_DUP = "Duplicate invoice number"
ALIASES = {
    "customer_name": ["customer_name", "customer", "name", "client", "client_name", "bill_to"],
    "customer_email": ["customer_email", "email", "client_email", "e-mail"],
    "invoice_number": ["invoice_number", "invoice", "number", "invoice_no", "invoice_#", "no"],
    "amount": ["amount", "total", "amount_due", "balance", "balance_due"],
    "currency": ["currency", "cur"],
    "issue_date": ["issue_date", "issued", "date", "invoice_date"],
    "due_date": ["due_date", "due", "date_due"],
    "pay_link": ["pay_link", "payment_link", "link", "pay_url", "url"],
}


# ---------- models ----------
class InvoiceIn(BaseModel):
    customer_name: str = Field(min_length=1, max_length=160)
    customer_email: str = Field(max_length=254)
    invoice_number: str = Field(min_length=1, max_length=60)
    amount: float = Field(gt=0, le=100_000_000)
    currency: Literal["USD", "CAD", "AUD", "NZD", "EUR", "GBP"] = "USD"
    issue_date: date
    due_date: date
    pay_link: str = Field(default="", max_length=1000)
    chase: bool = True


class InvoiceOut(BaseModel):
    id: str
    customer_name: str
    customer_email: str
    invoice_number: str
    amount: float
    currency: str
    issue_date: str
    due_date: str
    pay_link: str
    status: str
    days_overdue: int
    has_pdf: bool
    paid_at: Optional[str] = None
    claimed_at: Optional[str] = None
    steps: List[dict] = []
    created_at: str
    pause_reason: Optional[str] = None
    last_reply: Optional[dict] = None
    unsubscribed: bool = False


class Step(BaseModel):
    subject: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=4000)


class SettingsIn(BaseModel):
    schedule: List[int] = Field(min_length=1, max_length=8)
    steps: List[Step] = Field(min_length=1, max_length=8)
    send_hour: Optional[int] = Field(default=None, ge=0, le=23)


class StatusIn(BaseModel):
    action: Literal["paid", "pause", "resume", "dispute", "reopen"]


class CsvIn(BaseModel):
    csv: str = Field(min_length=1, max_length=2_000_000)
    chase: bool = True


# ---------- helpers ----------
def today() -> date:
    return datetime.now(timezone.utc).date()


def days_overdue(inv: dict) -> int:
    return max(0, (today() - date.fromisoformat(inv["due_date"])).days)


def shown_status(inv: dict) -> str:
    st = inv["status"]
    if st == "Open":
        return "Overdue" if days_overdue(inv) > 0 else "Not due"
    return {"Claimed": "Payment claimed"}.get(st, st)


async def settings_of(cid: str) -> dict:
    s = await db.inv_settings.find_one({"_id": cid})
    return s or {"schedule": SCHEDULE, "steps": DEFAULT_STEPS, "written": False}


async def is_unsub(cid: str, email: str) -> bool:
    return bool(await db.inv_unsubs.find_one({"_id": f"{cid}:{email.lower()}"}))


async def inv_out(inv: dict) -> InvoiceOut:
    sends = await db.inv_sends.find({"invoice_id": inv["_id"]}).sort("step_index", 1).to_list(20)
    steps = [{"step": s["step_index"] + 1, "status": s["status"], "due_at": s["due_at"].isoformat() if s.get("due_at") else None,
              "sent_at": s["sent_at"].isoformat() if s.get("sent_at") else None, "error": s.get("error")} for s in sends]
    return InvoiceOut(id=inv["_id"], customer_name=inv["customer_name"], customer_email=inv["customer_email"], invoice_number=inv["invoice_number"],
                      amount=inv["amount"], currency=inv["currency"], issue_date=inv["issue_date"], due_date=inv["due_date"], pay_link=inv.get("pay_link", ""),
                      status=shown_status(inv), days_overdue=days_overdue(inv), has_pdf=bool(inv.get("pdf")), paid_at=inv.get("paid_at"),
                      claimed_at=inv.get("claimed_at"), steps=steps, created_at=inv["created_at"], pause_reason=inv.get("pause_reason"),
                      last_reply=inv.get("last_reply"), unsubscribed=await is_unsub(inv["client_id"], inv["customer_email"]))


async def owned(iid: str, cid: str) -> dict:
    inv = await db.chase_invoices.find_one({"_id": iid, "client_id": cid})
    if not inv:
        raise HTTPException(404, "Invoice not found")
    return inv


DEFAULT_HOUR = 10


def tz_of(doc: dict) -> ZoneInfo:
    try:
        return ZoneInfo(profile_of(doc).timezone or "America/Chicago")
    except Exception:
        return ZoneInfo("America/Chicago")


def planned(inv: dict, offset: int, index: int, doc: dict, hour: int = DEFAULT_HOUR) -> datetime:
    """Reminder time: the step's day at the client's send hour in the client's own timezone."""
    if doc.get("test_timing"):
        return datetime.now(timezone.utc) + index * test_unit(doc)
    day = date.fromisoformat(inv["due_date"]) + timedelta(days=offset)
    return datetime.combine(day, dtime(hour), tzinfo=tz_of(doc)).astimezone(timezone.utc)


def aware(t):
    return t if t is None or t.tzinfo else t.replace(tzinfo=timezone.utc)


async def build_plan(inv: dict, doc: dict, st: dict, done: set, legacy: dict) -> list:
    """[(step_index, when, skipped)]. Past steps are skipped except the latest, which goes now. Legacy queued times never move earlier."""
    now = datetime.now(timezone.utc)
    hour = st.get("send_hour", DEFAULT_HOUR)
    todo = [(i, off) for i, off in enumerate(st["schedule"][:len(st["steps"])]) if i not in done]
    times = {i: max(planned(inv, off, k, doc, hour), legacy.get(i) or planned(inv, off, k, doc, hour)) for k, (i, off) in enumerate(todo)}
    past = [i for i, _ in todo if times[i] <= now]
    return [(i, max(times[i], now), i in past and i != past[-1]) for i, _ in todo]


def when_label(t: datetime, doc: dict) -> str:
    lt = t.astimezone(tz_of(doc))
    return lt.strftime("%A, %B %-d at %-I:%M %p ") + (lt.tzname() or "")


async def plan_for(inv: dict, doc: dict) -> dict:
    """What starting (or resuming) chasing would send, without scheduling anything."""
    st = await settings_of(inv["client_id"])
    done = {s["step_index"] for s in await db.inv_sends.find({"invoice_id": inv.get("_id"), "status": {"$in": ["Sent", "Failed", "Bounced"]}}).to_list(20)} if inv.get("_id") else set()
    rows = [r for r in await build_plan(inv, doc, st, done, {}) if not r[2]]
    now = datetime.now(timezone.utc) + timedelta(minutes=1)
    if not rows:
        return {"right_away": False, "message": "Every reminder step for this invoice has already passed or been sent, so nothing will go out.", "steps": [], "count": 0}
    right = rows[0][1] <= now
    first = "right away, because it's already overdue" if right else f"on {when_label(rows[0][1], doc)}"
    msg = f"First reminder goes to {inv['customer_email']} {first}."
    steps = [{"step": i + 1, "when": "Right away" if t <= now else when_label(t, doc)} for i, t, _ in rows]
    return {"right_away": right, "message": msg, "steps": steps, "count": len(rows)}


async def schedule(inv: dict, doc: dict):
    """(Re)build pending steps. Past steps are skipped except the latest one, which goes out now. Step N waits for N-1."""
    legacy = {s["step_index"]: aware(s.get("planned_at")) for s in await db.inv_sends.find(
        {"invoice_id": inv["_id"], "status": {"$in": list(LIVE)}, "local": {"$ne": True}}).to_list(20) if s.get("planned_at")}
    await db.inv_sends.delete_many({"invoice_id": inv["_id"], "status": {"$in": list(LIVE) + ["Stopped", "Skipped"]}})
    done = {s["step_index"] for s in await db.inv_sends.find({"invoice_id": inv["_id"]}).to_list(20)}
    st = await settings_of(inv["client_id"])
    first = True
    for i, when, skipped in await build_plan(inv, doc, st, done, legacy):
        if skipped:
            await db.inv_sends.insert_one({"_id": uuid.uuid4().hex, "client_id": inv["client_id"], "invoice_id": inv["_id"], "step_index": i,
                                           "status": "Skipped", "error": "Already past when scheduled"})
            continue
        await db.inv_sends.insert_one({"_id": uuid.uuid4().hex, "client_id": inv["client_id"], "invoice_id": inv["_id"], "step_index": i,
                                       "planned_at": when, "due_at": when if first else None, "local": True,
                                       "status": "Scheduled" if first else "Waiting", "attempts": 0})
        first = False


async def stop(inv_id: str, why: str):
    await db.inv_sends.update_many({"invoice_id": inv_id, "status": {"$in": ["Scheduled", "Waiting"]}}, {"$set": {"status": "Stopped", "error": why}})


def render(text: str, inv: dict, link: str) -> str:
    vals = {"customer_name": inv["customer_name"].split(" ")[0], "invoice_number": inv["invoice_number"], "amount": money(inv["amount"], inv["currency"]),
            "due_date": date.fromisoformat(inv["due_date"]).strftime("%B %-d, %Y"), "days_overdue": str(days_overdue(inv)), "pay_link": link}
    return re.sub(r"\{(\w+)\}", lambda m: vals.get(m.group(1), m.group(0)), text)


# ---------- invoices CRUD ----------
async def hold_reason(doc: dict, email: str, chase: bool) -> Optional[str]:
    if await is_unsub(doc["_id"], email):
        return "Customer unsubscribed"
    if (await settings_of(doc["_id"])).get("paused_all"):
        return "All chasing is paused"
    return None if chase else "Saved without chasing"


async def _create(doc: dict, body: InvoiceIn) -> dict:
    inv = {"_id": uuid.uuid4().hex, "client_id": doc["_id"], **body.model_dump(exclude={"chase"}), "issue_date": body.issue_date.isoformat(),
           "due_date": body.due_date.isoformat(), "customer_email": body.customer_email.strip().lower(), "invoice_number": body.invoice_number.strip(),
           "amount": float(Decimal(str(body.amount)).quantize(CENT, rounding=ROUND_HALF_UP)), "status": "Open",
           "claim_token": secrets.token_urlsafe(24), "created_at": now_iso()}
    why = await hold_reason(doc, inv["customer_email"], body.chase)
    if why:
        inv.update(status="Paused", pause_reason=why)
    await db.chase_invoices.insert_one(inv)
    await record_usage(doc, "invoice-chaser")
    if not why:
        await schedule(inv, doc)
    return inv


def _validate(body: InvoiceIn):
    if not EMAIL_RE.match(body.customer_email.strip()):
        raise HTTPException(422, MSG_BAD_EMAIL)
    if body.pay_link and not re.match(r"^https?://", body.pay_link):
        raise HTTPException(422, "The pay link must start with https://")
    if body.due_date < body.issue_date:
        raise HTTPException(422, "The due date can't be before the issue date")


async def _trial_room(doc: dict) -> Optional[int]:
    if not in_trial(doc, "invoice-chaser"):
        return None
    return max(0, TRIAL_CAPS["invoice-chaser"]["invoices"] - await tool_usage(doc, "invoice-chaser"))


@router.get("", response_model=List[InvoiceOut])
async def list_invoices(doc: dict = Depends(inv_client)):
    return [await inv_out(i) for i in await db.chase_invoices.find({"client_id": doc["_id"]}).sort("due_date", 1).to_list(1000)]


@router.post("", response_model=InvoiceOut, status_code=201)
async def add_invoice(body: InvoiceIn, doc: dict = Depends(inv_client)):
    _validate(body)
    await enforce_trial_cap(doc, "invoice-chaser")
    if await db.chase_invoices.find_one({"client_id": doc["_id"], "invoice_number": body.invoice_number.strip()}):
        raise HTTPException(409, MSG_DUP)
    return await inv_out(await _create(doc, body))


def _date(s: str) -> date:
    s = s.strip()
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%d/%m/%Y", "%m/%d/%y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            pass
    raise ValueError


async def _parse_csv(body: CsvIn, doc: dict):
    """Valid rows as (row number, InvoiceIn), plus skipped rows and the column mapping. Nothing is saved."""
    rows = list(csv.reader(io.StringIO(body.csv.lstrip("\ufeff"))))
    if len(rows) < 2:
        raise HTTPException(422, "The CSV needs a header row and at least one invoice")
    head = [re.sub(r"\s+", "_", h.strip().lower()) for h in rows[0]]
    mapping = {f: next((head.index(a) for a in al if a in head), None) for f, al in ALIASES.items()}
    missing = [f for f in ("customer_name", "customer_email", "invoice_number", "amount", "due_date") if mapping[f] is None]
    if missing:
        raise HTTPException(422, f"Missing columns: {', '.join(missing)}")
    prof = profile_of(doc)
    room = await _trial_room(doc)
    seen = {i["invoice_number"] for i in await db.chase_invoices.find({"client_id": doc["_id"]}, {"invoice_number": 1}).to_list(5000)}
    good, skipped = [], []
    for n, r in enumerate(rows[1:501], start=2):
        if not any(c.strip() for c in r):
            continue
        get = lambda f: (r[mapping[f]].strip() if mapping[f] is not None and mapping[f] < len(r) else "")  # noqa: E731
        num = get("invoice_number")
        try:
            if num in seen:
                raise ValueError(MSG_DUP)
            if not EMAIL_RE.match(get("customer_email")):
                raise ValueError(MSG_BAD_EMAIL)
            amt = float(re.sub(r"[^\d.\-]", "", get("amount")) or "x")
            try:
                due = _date(get("due_date"))
                issue = _date(get("issue_date")) if get("issue_date") else min(due, today())
            except ValueError:
                raise ValueError("Invalid date")
            cur = (get("currency") or prof.currency).upper()
            body_in = InvoiceIn(customer_name=get("customer_name") or "Customer", customer_email=get("customer_email"), invoice_number=num,
                                amount=amt, currency=cur if cur in ("USD", "CAD", "AUD", "NZD", "EUR", "GBP") else prof.currency,
                                issue_date=issue, due_date=due, pay_link=get("pay_link") if get("pay_link").startswith("http") else "")
            if room is not None and len(good) >= room:
                raise ValueError("Free trial allowance reached")
            good.append((n, body_in))
            seen.add(num)
        except ValueError as e:
            msg = str(e) if str(e) in (MSG_DUP, MSG_BAD_EMAIL, "Invalid date", "Free trial allowance reached") else "Invalid amount or missing data"
            skipped.append({"row": n, "invoice_number": num, "reason": msg})
        except Exception:
            skipped.append({"row": n, "invoice_number": num, "reason": "Invalid amount or missing data"})
    return good, skipped, {f: (rows[0][i] if i is not None else None) for f, i in mapping.items()}


@router.post("/import/preview")
async def import_preview(body: CsvIn, doc: dict = Depends(inv_client)):
    good, skipped, mapping = await _parse_csv(body, doc)
    right = later = held = 0
    for _, b in good:
        if await hold_reason(doc, b.customer_email.strip().lower(), True):
            held += 1
            continue
        p = await plan_for({"client_id": doc["_id"], "due_date": b.due_date.isoformat(), "customer_email": b.customer_email}, doc)
        right, later = right + (1 if p["right_away"] else 0), later + (0 if p["right_away"] or not p["count"] else 1)
    parts = [f"{len(good)} invoice{'s' if len(good) != 1 else ''} ready to import", f"{right} would get a reminder right away", f"{later} later"]
    if held:
        parts.append(f"{held} stay paused (unsubscribed customer or chasing paused)")
    return {"ready": len(good), "right_away": right, "later": later, "held": held, "skipped": len(skipped), "reasons": skipped, "mapping": mapping,
            "summary": ", ".join(parts) + (f". {len(skipped)} row{'s' if len(skipped) != 1 else ''} will be skipped." if skipped else ".")}


@router.post("/import")
async def import_csv(body: CsvIn, doc: dict = Depends(inv_client)):
    good, skipped, mapping = await _parse_csv(body, doc)
    for _, b in good:
        b.chase = body.chase
        await _create(doc, b)
    imported = len(good)
    return {"imported": imported, "skipped": len(skipped), "summary": f"Imported {imported}, skipped {len(skipped)}", "reasons": skipped, "mapping": mapping}


@router.get("/settings")
async def get_settings(doc: dict = Depends(inv_client)):
    s = await settings_of(doc["_id"])
    return {"schedule": s["schedule"], "steps": s["steps"], "written": s.get("written", False), "placeholders": PLACEHOLDERS,
            "send_hour": s.get("send_hour", DEFAULT_HOUR), "timezone": profile_of(doc).timezone, "paused_all": bool(s.get("paused_all"))}


@router.put("/settings")
async def put_settings(body: SettingsIn, doc: dict = Depends(inv_client)):
    if len(body.schedule) != len(body.steps) or body.schedule != sorted(body.schedule) or any(not -60 <= d <= 365 for d in body.schedule):
        raise HTTPException(422, "Give each step a day offset, in order, between 60 days before and 365 days after the due date")
    upd = {"schedule": body.schedule, "steps": [undash_step(s.model_dump()) for s in body.steps], "updated_at": now_iso()}
    if body.send_hour is not None:
        upd["send_hour"] = body.send_hour
    await db.inv_settings.update_one({"_id": doc["_id"]}, {"$set": upd}, upsert=True)
    async for inv in db.chase_invoices.find({"client_id": doc["_id"], "status": "Open"}):
        await schedule(inv, doc)
    return await get_settings(doc)


def undash_step(s: dict) -> dict:
    return {"subject": undash(s["subject"]), "body": undash(s["body"])}


BANNED = re.compile(r"\b(legal action|lawyer|attorney|court|collections? agency|sue|lawsuit|late fee|interest charge|penalt)", re.I)


@router.post("/settings/write")
async def write_reminders(doc: dict = Depends(inv_client)):
    st = await settings_of(doc["_id"])
    sched = st["schedule"]
    prof = profile_of(doc)
    labels = [f"{abs(d)} days before the due date" if d < 0 else "on the due date" if d == 0 else f"{d} days after the due date" for d in sched]
    system = ("You write payment reminder emails for a small business, in its own voice. Plain, polite, human. "
              "Never mention legal action, lawyers, courts, collections or credit agencies. Never add late fees, interest or penalties. "
              "Never use em dashes or en dashes. Never mention being an AI. Reply with one JSON object only.")
    prompt = f"""Business: {prof.business_name}
Payment terms (the only terms you may refer to): {prof.payment_terms or 'none given'}

Write {len(sched)} reminder emails, one per step: {'; '.join(f'step {i + 1}: sent {lb}' for i, lb in enumerate(labels))}.
The tone gets gradually firmer at later steps but stays polite. Each email is under 110 words.
Use these placeholders exactly where they fit: {{customer_name}}, {{invoice_number}}, {{amount}}, {{due_date}}, {{days_overdue}} (only after the due date), {{pay_link}}.
Every step must include {{invoice_number}}, {{amount}} and {{pay_link}}.
Reply as: {{"steps": [{{"subject": "...", "body": "..."}}]}}"""
    try:
        data = await voiced_json(doc, system, prompt, business=prof.business_name)
        steps = [undash_step({"subject": str(s["subject"])[:200], "body": str(s["body"])[:4000]}) for s in data["steps"]][:len(sched)]
    except Exception as e:
        logger.warning("Reminder writing failed: %s", e)
        raise HTTPException(502, "We couldn't write your reminders just now. Try again.")
    if len(steps) != len(sched) or any(BANNED.search(s["subject"] + " " + s["body"]) for s in steps):
        raise HTTPException(502, "We couldn't write your reminders just now. Try again.")
    for s in steps:
        if "{pay_link}" not in s["body"]:
            s["body"] += "\n\nPay here: {pay_link}"
    await db.inv_settings.update_one({"_id": doc["_id"]}, {"$set": {"schedule": sched, "steps": steps, "written": True, "updated_at": now_iso()}}, upsert=True)
    return {"schedule": sched, "steps": steps, "written": True, "placeholders": PLACEHOLDERS}


@router.get("/dashboard")
async def dashboard(doc: dict = Depends(inv_client)):
    invs = await db.chase_invoices.find({"client_id": doc["_id"]}).to_list(5000)
    D = lambda x: Decimal(str(x))  # noqa: E731
    out = {"outstanding": D(0), "overdue": D(0), "collected_this_month": D(0)}
    buckets = {"not_due": D(0), "d1_30": D(0), "d31_60": D(0), "d61_plus": D(0)}
    counts = {k: 0 for k in buckets}
    month = current_month()
    for i in invs:
        if i["status"] == "Paid":
            if (i.get("paid_at") or "")[:7] == month:
                out["collected_this_month"] += D(i["amount"])
            continue
        out["outstanding"] += D(i["amount"])
        d = days_overdue(i)
        if d > 0:
            out["overdue"] += D(i["amount"])
        k = "not_due" if d == 0 else "d1_30" if d <= 30 else "d31_60" if d <= 60 else "d61_plus"
        buckets[k] += D(i["amount"])
        counts[k] += 1
    return {**{k: float(v) for k, v in out.items()}, "buckets": {k: {"amount": float(v), "count": counts[k]} for k, v in buckets.items()},
            "currency": profile_of(doc).currency}


class PlanIn(BaseModel):
    customer_email: str = Field(max_length=254)
    due_date: date


@router.post("/plan")
async def new_plan(body: PlanIn, doc: dict = Depends(inv_client)):
    email = body.customer_email.strip().lower()
    why = await hold_reason(doc, email, True)
    p = await plan_for({"client_id": doc["_id"], "due_date": body.due_date.isoformat(), "customer_email": email}, doc)
    return {**p, "held": why, "message": f"{why}: this invoice will be saved as Paused and nothing will be sent." if why else p["message"]}


@router.post("/pause-all")
async def pause_all(doc: dict = Depends(inv_client)):
    await db.inv_settings.update_one({"_id": doc["_id"]}, {"$set": {"paused_all": True, "updated_at": now_iso()},
                                                          "$setOnInsert": {"schedule": SCHEDULE, "steps": DEFAULT_STEPS}}, upsert=True)
    n = 0
    async for inv in db.chase_invoices.find({"client_id": doc["_id"], "status": "Open"}):
        await db.chase_invoices.update_one({"_id": inv["_id"]}, {"$set": {"status": "Paused", "pause_reason": "All chasing is paused", "updated_at": now_iso()}})
        await stop(inv["_id"], "All chasing is paused")
        n += 1
    return {"paused": n}


async def _resumable(doc: dict) -> list:
    return [i async for i in db.chase_invoices.find({"client_id": doc["_id"], "status": "Paused", "pause_reason": "All chasing is paused"})
            if not await is_unsub(doc["_id"], i["customer_email"])]


@router.get("/resume-all/plan")
async def resume_all_plan(doc: dict = Depends(inv_client)):
    invs = await _resumable(doc)
    plans = [await plan_for(i, doc) for i in invs]
    right = sum(1 for p in plans if p["right_away"])
    later = sum(1 for p in plans if not p["right_away"] and p["count"])
    if not invs:
        msg = "No invoices are waiting to resume. Turning chasing back on only affects new invoices."
    else:
        msg = (f"{len(invs)} invoice{'s' if len(invs) != 1 else ''} will start chasing again: "
               f"{right} {'gets' if right == 1 else 'get'} a reminder right away, {later} later.")
    return {"count": len(invs), "right_away": right, "later": later, "message": msg}


@router.post("/resume-all")
async def resume_all(doc: dict = Depends(inv_client)):
    await db.inv_settings.update_one({"_id": doc["_id"]}, {"$set": {"paused_all": False, "updated_at": now_iso()}})
    invs = await _resumable(doc)
    for inv in invs:
        await db.chase_invoices.update_one({"_id": inv["_id"]}, {"$set": {"status": "Open", "pause_reason": None, "updated_at": now_iso()}})
        await schedule({**inv, "status": "Open"}, doc)
    return {"resumed": len(invs)}


SAMPLE = {"customer_name": "Jordan Smith", "invoice_number": "INV-1042", "amount": 1250.0, "currency": "USD", "claim_token": "sample", "reply_tag": "sample"}


def build_email(inv: dict, step: dict, prof, unsub_url: Optional[str]) -> tuple:
    """(subject, html, text): exactly what the customer receives for this step."""
    pay = inv.get("pay_link") or ""
    body_txt = step["body"] if pay else "\n".join(ln for ln in step["body"].split("\n") if "{pay_link}" not in ln)
    paras = [p.strip() for p in render(body_txt, inv, pay).split("\n\n") if p.strip()]
    if inv.get("pdf"):
        paras.append(f"Your invoice: {PUBLIC_BASE}/api/public/invoices/{inv['claim_token']}/pdf")
    subject = render(step["subject"], inv, pay)
    html, text = customer_email(prof, subject, paras, ("Pay now", pay) if pay else None,
                                ("Already paid?", "Let us know", f"{PUBLIC_BASE}/invoice-paid/{inv['claim_token']}"), unsub=unsub_url)
    return subject, html, text


def _sample(i: int, st: dict) -> dict:
    off = st["schedule"][i] if i < len(st["schedule"]) else 0
    return {**SAMPLE, "due_date": (today() - timedelta(days=off)).isoformat(), "pay_link": "https://pay.example.com/inv-1042"}


@router.get("/settings/preview")
async def settings_preview(doc: dict = Depends(inv_client)):
    st = await settings_of(doc["_id"])
    prof = profile_of(doc)
    out = []
    for i, step in enumerate(st["steps"]):
        subject, html, _ = build_email(_sample(i, st), step, prof, f"{PUBLIC_BASE}/stop-reminders/sample")
        out.append({"step": i + 1, "subject": subject, "html": html, "to": "Jordan Smith (sample customer)"})
    return out


@router.post("/settings/test/{step}")
async def settings_test(step: int, doc: dict = Depends(inv_client)):
    st = await settings_of(doc["_id"])
    if not 1 <= step <= len(st["steps"]):
        raise HTTPException(404, "Step not found")
    since = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
    if await db.inv_tests.count_documents({"client_id": doc["_id"], "at": {"$gte": since}}) >= 20:
        raise HTTPException(429, "That's 20 test emails today. Try again tomorrow.")
    prof = profile_of(doc)
    subject, html, text = build_email(_sample(step - 1, st), st["steps"][step - 1], prof, f"{PUBLIC_BASE}/stop-reminders/sample")
    to = doc["email"]
    try:
        await send_email(to=to, subject=f"[Test] {subject}", html=html, text=text, reply_to=to, from_name=prof.business_name)
    except MailError as e:
        if getattr(e, "transient", False):
            raise HTTPException(429, "Sending is busy right now. Try the test again in a minute.", headers={"Retry-After": "60"})
        raise HTTPException(422, f"We couldn't deliver the test to your account email, {to}. If that address is wrong, reply to any Fieldwork email or use the Contact page and we'll update it.")
    await db.inv_tests.insert_one({"_id": uuid.uuid4().hex, "client_id": doc["_id"], "step": step, "at": now_iso()})
    return {"sent_to": to, "message": f"Test of step {step} sent to {to}. It doesn't count toward your reminders."}


@router.get("/{iid}/plan")
async def resume_plan(iid: str, doc: dict = Depends(inv_client)):
    inv = await owned(iid, doc["_id"])
    why = await hold_reason(doc, inv["customer_email"], True)
    if why:
        fix = "Resume all chasing first." if why == "All chasing is paused" else "Reminders can't be turned back on for this email address."
        return {"right_away": False, "count": 0, "steps": [], "held": why, "message": f"{why}. {fix}"}
    return {**await plan_for(inv, doc), "held": None}


@router.get("/{iid}", response_model=InvoiceOut)
async def get_invoice(iid: str, doc: dict = Depends(inv_client)):
    return await inv_out(await owned(iid, doc["_id"]))


@router.post("/{iid}/status", response_model=InvoiceOut)
async def set_status(iid: str, body: StatusIn, doc: dict = Depends(inv_client)):
    inv = await owned(iid, doc["_id"])
    new = {"paid": "Paid", "pause": "Paused", "dispute": "Disputed", "resume": "Open", "reopen": "Open"}[body.action]
    if new == "Open":
        why = await hold_reason(doc, inv["customer_email"], True)
        if why == "Customer unsubscribed":
            raise HTTPException(409, "This customer unsubscribed from reminders, so chasing can't be turned back on for their email address.")
        if why:
            raise HTTPException(409, "All chasing is paused. Use Resume all chasing first.")
    upd = {"status": new, "updated_at": now_iso(), "pause_reason": "Paused by you" if new == "Paused" else None}
    if new == "Paid":
        upd["paid_at"] = now_iso()
    await db.chase_invoices.update_one({"_id": iid}, {"$set": upd})
    if new == "Open":
        await schedule({**inv, **upd}, doc)
    else:
        await stop(iid, new)
    return await inv_out(await owned(iid, doc["_id"]))


@router.delete("/{iid}", status_code=204)
async def delete_invoice(iid: str, doc: dict = Depends(inv_client)):
    await owned(iid, doc["_id"])
    await stop(iid, "Deleted")
    await db.chase_invoices.delete_one({"_id": iid})
    return Response(status_code=204)


@router.post("/{iid}/pdf", response_model=InvoiceOut)
async def upload_pdf(iid: str, file: UploadFile = File(...), doc: dict = Depends(inv_client)):
    await owned(iid, doc["_id"])
    data = await file.read(10 * 1024 * 1024 + 1)
    if not (file.filename or "").lower().endswith(".pdf") or not data.startswith(b"%PDF") or len(data) > 10 * 1024 * 1024:
        raise HTTPException(422, "Use a PDF under 10 MB.")
    res = await put_object(f"invoices/{doc['_id']}/{iid}-{uuid.uuid4().hex[:8]}.pdf", data, "application/pdf")
    await db.chase_invoices.update_one({"_id": iid}, {"$set": {"pdf": {"path": res["path"], "size": len(data), "name": file.filename[:120]}}})
    return await inv_out(await owned(iid, doc["_id"]))


# ---------- public: invoice PDF + "I've already paid" ----------
async def by_token(token: str) -> dict:
    inv = await db.chase_invoices.find_one({"claim_token": token}) if len(token) >= 20 else None
    if not inv:
        raise HTTPException(404, "Not found", headers=NOINDEX)
    return inv


@public.get("/{token}/pdf")
async def public_pdf(token: str):
    inv = await by_token(token)
    if not inv.get("pdf"):
        raise HTTPException(404, "Not found", headers=NOINDEX)
    data, _ = await get_object(inv["pdf"]["path"])
    return Response(content=data, media_type="application/pdf", headers={"Content-Disposition": f'inline; filename="{inv["invoice_number"]}.pdf"', **NOINDEX})


@public.get("/{token}")
async def public_info(token: str, response: Response):
    inv = await by_token(token)
    prof = profile_of(await db.users.find_one({"_id": inv["client_id"]}))
    response.headers.update(NOINDEX)
    return {"business": {"name": prof.business_name, "color": prof.brand_color, "logo_url": prof.logo_url, "email": prof.email},
            "invoice_number": inv["invoice_number"], "amount": money(inv["amount"], inv["currency"]), "status": shown_status(inv)}


@public.post("/{token}/paid")
async def claim_paid(token: str, response: Response):
    inv = await by_token(token)
    response.headers.update(NOINDEX)
    if inv["status"] in ("Open", "Paused"):
        await db.chase_invoices.update_one({"_id": inv["_id"]}, {"$set": {"status": "Claimed", "claimed_at": now_iso()}})
        await stop(inv["_id"], "Payment claimed")
        doc = await db.users.find_one({"_id": inv["client_id"]})
        _spawn(notify(doc, "invoice_claimed", f"{inv['customer_name']} says invoice {inv['invoice_number']} ({money(inv['amount'], inv['currency'])}) is paid. "
                      "Reminders are paused. Check your account and mark it Paid, or resume reminders.",
                      f"/portal/chaser?open={inv['_id']}", f"Invoice {inv['invoice_number']}: payment claimed"))
    prof = profile_of(await db.users.find_one({"_id": inv["client_id"]}))
    return {"message": f"Thanks for letting us know. We've told {prof.business_name} and paused reminders while they check.", "business": prof.business_name}


@public.post("/{token}/unsubscribe")
async def unsubscribe(token: str, response: Response):
    inv = await by_token(token)
    response.headers.update(NOINDEX)
    cid, email = inv["client_id"], inv["customer_email"]
    doc = await db.users.find_one({"_id": cid})
    prof = profile_of(doc)
    if not await is_unsub(cid, email):
        await db.inv_unsubs.insert_one({"_id": f"{cid}:{email}", "client_id": cid, "email": email, "invoice_id": inv["_id"], "at": now_iso()})
        n = 0
        async for i in db.chase_invoices.find({"client_id": cid, "customer_email": email, "status": {"$in": ["Open", "Paused", "Claimed", "Disputed"]}}):
            upd = {"pause_reason": "Customer unsubscribed", "updated_at": now_iso()}
            if i["status"] == "Open":
                upd["status"] = "Paused"
            await db.chase_invoices.update_one({"_id": i["_id"]}, {"$set": upd})
            await stop(i["_id"], "Customer unsubscribed")
            n += 1
        _spawn(notify(doc, "invoice_unsubscribed", f"{inv['customer_name']} ({email}) unsubscribed from payment reminders. Reminders to this address have stopped on "
                      f"{n} invoice{'s' if n != 1 else ''}. Contact them directly if anything is still owed.",
                      f"/portal/chaser?open={inv['_id']}", f"{inv['customer_name']} unsubscribed from reminders"))
    return {"message": f"You won't get any more payment reminders from {prof.business_name}.", "business": prof.business_name}


async def handle_reply(tag: str, m: dict) -> dict:
    """A customer replied to a reminder: pause that invoice, show the reply, and forward it to the client."""
    inv = await db.chase_invoices.find_one({"reply_tag": tag})
    if not inv:
        return {"action": "ignored", "reason": "unknown reminder"}
    from replies import first_time, reply_of, tell_client
    if not await first_time("inv_replies", m["message_id"], invoice_id=inv["_id"], client_id=inv["client_id"]):
        return {"action": "duplicate"}
    reply = reply_of(m)
    upd = {"last_reply": reply, "updated_at": now_iso()}
    if inv["status"] == "Open":
        upd.update(status="Paused", pause_reason="Customer replied")
    await db.chase_invoices.update_one({"_id": inv["_id"]}, {"$set": upd})
    await stop(inv["_id"], "Customer replied")
    doc = await db.users.find_one({"_id": inv["client_id"]})
    await tell_client(doc, reply, kind="invoice_reply", who=inv["customer_name"], path=f"/portal/chaser?open={inv['_id']}", button="Open the invoice",
                      notice=f"{inv['customer_name']} replied about invoice {inv['invoice_number']}. Reminders are paused.",
                      intro=f"{inv['customer_name']} ({reply['from']}) replied to a payment reminder for invoice {inv['invoice_number']}. "
                            "We paused reminders for this invoice. Reply to this email to answer them directly, and resume chasing in your portal when you're ready.")
    return {"action": "chaser_reply", "client_id": doc["_id"], "invoice_id": inv["_id"]}


# ---------- sending (shares the follow-up scheduler's pacing and cooldown) ----------
def due_q(now):
    return {"$or": [{"status": "Scheduled", "due_at": {"$lte": now}},
                    {"status": "Sending", "claimed_at": {"$lte": now - timedelta(minutes=10)}}]}


async def month_sent(cid: str) -> int:
    return await db.inv_sends.count_documents({"client_id": cid, "status": "Sent", "month": current_month()})


async def release_next(inv_id: str, index: int):
    nxt = await db.inv_sends.find_one({"invoice_id": inv_id, "status": "Waiting", "step_index": {"$gt": index}}, sort=[("step_index", 1)])
    if nxt:
        p = nxt["planned_at"] if nxt["planned_at"].tzinfo else nxt["planned_at"].replace(tzinfo=timezone.utc)
        await db.inv_sends.update_one({"_id": nxt["_id"], "status": "Waiting"},
                                      {"$set": {"status": "Scheduled", "due_at": max(p, datetime.now(timezone.utc))}})


async def deliver_one(send: dict):
    inv = await db.chase_invoices.find_one({"_id": send["invoice_id"]})
    doc = await db.users.find_one({"_id": send["client_id"]})
    from tool_catalog import tool_active
    if not inv or inv["status"] != "Open" or not doc or not tool_active(doc, "invoice-chaser") or doc.get("suspended"):
        await db.inv_sends.update_one({"_id": send["_id"]}, {"$set": {"status": "Stopped", "error": (inv or {}).get("status", "Removed")}})
        return
    st = await settings_of(inv["client_id"])
    if send["step_index"] >= len(st["steps"]):
        await db.inv_sends.update_one({"_id": send["_id"]}, {"$set": {"status": "Stopped", "error": "Step removed"}})
        return
    if st.get("paused_all") or await is_unsub(inv["client_id"], inv["customer_email"]):
        await db.inv_sends.update_one({"_id": send["_id"]}, {"$set": {"status": "Stopped", "error": "Paused"}})
        return
    prof = profile_of(doc)
    tag = inv.get("reply_tag")
    if not tag:
        tag = secrets.token_hex(8)
        await db.chase_invoices.update_one({"_id": inv["_id"]}, {"$set": {"reply_tag": tag}})
    from connect import address
    subject, html, text = build_email(inv, st["steps"][send["step_index"]], prof, f"{PUBLIC_BASE}/stop-reminders/{inv['claim_token']}")
    attempts = send.get("attempts", 0) + 1
    try:
        # Replies come back through our inbox so chasing pauses; the client still gets every reply forwarded.
        mid = await send_email(to=inv["customer_email"], subject=subject, html=html, text=text,
                               reply_to=address("chaser", tag), from_name=prof.business_name, idempotency_key=f"inv-{send['_id']}-{attempts}")
    except MailError as e:
        if e.retry_at:
            await db.inv_sends.update_one({"_id": send["_id"], "claim": send["claim"]}, {"$set": {"status": "Scheduled", "due_at": e.retry_at, "error": str(e)}})
            return
        if e.transient and attempts < 6:
            await db.inv_sends.update_one({"_id": send["_id"], "claim": send["claim"]}, {"$set": {
                "status": "Scheduled", "due_at": datetime.now(timezone.utc) + timedelta(minutes=2 ** attempts), "attempts": attempts, "error": "Retrying"}})
            raise
        await db.inv_sends.update_one({"_id": send["_id"], "claim": send["claim"]}, {"$set": {"status": "Failed", "attempts": attempts, "error": str(e)}})
        await release_next(inv["_id"], send["step_index"])
        return
    await db.inv_sends.update_one({"_id": send["_id"], "claim": send["claim"]}, {"$set": {
        "status": "Sent", "sent_at": datetime.now(timezone.utc), "message_id": mid, "attempts": attempts, "error": None, "month": current_month()}})
    await release_next(inv["_id"], send["step_index"])


async def invoice_tick(sched):
    import asyncio
    loop = asyncio.get_running_loop()
    if loop.time() < sched.cooldown_until:
        return
    for cid in await db.inv_sends.distinct("client_id", due_q(datetime.now(timezone.utc))):
        while not sched.stopping and await month_sent(cid) < BY_SLUG["invoice-chaser"]["limits"]["reminders"]:
            await sched.pace()
            claim = uuid.uuid4().hex
            send = await db.inv_sends.find_one_and_update({"client_id": cid, **due_q(datetime.now(timezone.utc))},
                                                          {"$set": {"status": "Sending", "claimed_at": datetime.now(timezone.utc), "claim": claim}},
                                                          sort=[("due_at", 1), ("step_index", 1)], return_document=True)
            if not send:
                break
            try:
                await deliver_one(send)
                sched.busy_streak = 0
            except MailError:
                wait = min(60 * 2 ** sched.busy_streak, 300)
                sched.busy_streak += 1
                sched.cooldown_until = loop.time() + wait
                return
            except Exception:
                logger.exception("Invoice reminder crashed for %s", send["_id"])


async def ensure_invoice_indexes():
    await db.chase_invoices.create_index([("client_id", 1), ("invoice_number", 1)], unique=True)
    await db.chase_invoices.create_index("claim_token", unique=True)
    await db.inv_sends.create_index([("invoice_id", 1), ("step_index", 1)], unique=True)
    await db.inv_sends.create_index([("status", 1), ("due_at", 1)])
    await db.chase_invoices.create_index("reply_tag", sparse=True)
    await db.inv_unsubs.create_index("client_id")
