import asyncio
import csv
import io
import json
import logging
import re
import uuid
from datetime import datetime, timezone, timedelta, date
from decimal import Decimal
from html import escape as esc
from typing import List, Optional
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from auth import require_admin
from billing import enforce_trial_cap, record_usage, cap_msg, tool_usage
from business import profile_of, money, deliver, send_failed, PUBLIC_BASE
from core import db, now_iso, EMAIL_RE, undash
from mailer import MailError
from tool_catalog import tool_active, in_trial, TRIAL_CAPS
from tools import tool_client, llm, model_of, SELF_REF

logger = logging.getLogger("fieldwork.ops_report")
router = APIRouter(prefix="/api/portal/ops-report", tags=["ops-report"])
admin = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(require_admin)])
ops_client = tool_client("weekly-ops-report")
SLUG = "weekly-ops-report"
MSG_BAD_EMAIL = "Enter a valid email address."
MSG_CSV_FAIL = "We couldn't read your numbers this week."
MINUTES = {"chats": 4, "drafts": 5, "review_replies": 5, "followup_emails": 3, "quotes_sent": 20, "invoice_reminders": 3,
           "onboarding_sent": 30, "appt_reminders": 3, "crm_records": 6}


class SettingsIn(BaseModel):
    recipients: List[str] = Field(default_factory=list, max_length=3)
    csv_link: str = Field(default="", max_length=2000)


class CsvIn(BaseModel):
    csv: str = Field(min_length=1, max_length=200_000)


class PreviewIn(BaseModel):
    week_start: Optional[date] = None


# ---------- week math ----------
def tz_of(doc) -> ZoneInfo:
    return ZoneInfo(profile_of(doc).timezone)


def last_full_week(doc, now: Optional[datetime] = None) -> date:
    today = (now or datetime.now(timezone.utc)).astimezone(tz_of(doc)).date()
    return today - timedelta(days=today.weekday() + 7)


def bounds(doc, monday: date) -> tuple:
    tz = tz_of(doc)
    s = datetime.combine(monday, datetime.min.time(), tzinfo=tz).astimezone(timezone.utc)
    e = datetime.combine(monday + timedelta(days=7), datetime.min.time(), tzinfo=tz).astimezone(timezone.utc)
    return s, e


async def _count(coll, q):
    return await db[coll].count_documents(q)


async def raw_metrics(doc, monday: date) -> dict:
    """Every number comes from the database for Monday 00:00 to the next Monday 00:00 in the client's timezone."""
    s, e = bounds(doc, monday)
    si, ei = s.isoformat(), e.isoformat()
    cid = doc["_id"]
    rng = {"$gte": si, "$lt": ei}
    drng = {"$gte": s, "$lt": e}
    m = {}
    if tool_active(doc, "website-chatbot"):
        m["chats"] = await _count("conversations", {"client_id": cid, "created_at": rng})
        m["chat_leads"] = await _count("conversations", {"client_id": cid, "created_at": rng, "lead_captured": True})
    if tool_active(doc, "lead-follow-up"):
        m["followup_emails"] = await _count("email_log", {"client_id": cid, "kind": "sequence", "at": rng})
        m["leads_stopped"] = await _count("seq_leads", {"client_id": cid, "status": {"$in": ["Replied", "Stopped", "Unsubscribed"]}, "updated_at": rng})
    if tool_active(doc, "quote-generator"):
        from quotes import calc
        m["quotes_sent"] = await _count("quotes", {"client_id": cid, "sent_at": rng})
        acc = await db.quotes.find({"client_id": cid, "accepted.at": rng}).to_list(5000)
        m["quotes_accepted"] = len(acc)
        m["accepted_value"] = float(sum(Decimal(str(calc(q["lines"], q["tax_rate"])["total"])) for q in acc))
    if tool_active(doc, "invoice-chaser"):
        m["invoice_reminders"] = await _count("inv_sends", {"client_id": cid, "status": "Sent", "sent_at": drng})
        paid = await db.chase_invoices.find({"client_id": cid, "paid_at": rng}).to_list(5000)
        m["invoices_paid"] = len(paid)
        m["paid_amount"] = float(sum(Decimal(str(i["amount"])) for i in paid))
        end_day = (monday + timedelta(days=7)).isoformat()
        od = await db.chase_invoices.find({"client_id": cid, "due_date": {"$lt": end_day}, "created_at": {"$lt": ei},
                                           "$or": [{"paid_at": None}, {"paid_at": {"$gte": ei}}]}).to_list(5000)
        m["overdue_total"] = float(sum(Decimal(str(i["amount"])) for i in od))
    if tool_active(doc, "client-onboarding-docs"):
        m["onboarding_sent"] = await _count("onboarding_sends", {"client_id": cid, "sent_at": rng})
        m["onboarding_completed"] = await _count("onboarding_sends", {"client_id": cid, "completed_at": rng})
    if tool_active(doc, "appointment-reminders"):
        m["appt_reminders"] = await _count("appt_sends", {"client_id": cid, "status": "Sent", "sent_at": drng})
        m["appt_confirmed"] = await _count("appointments", {"client_id": cid, "confirmed_at": rng})
    if tool_active(doc, "crm-data-entry"):
        m["crm_records"] = await _count("crm_records", {"client_id": cid, "created_at": rng})
    if tool_active(doc, "email-reply-drafter"):
        m["drafts"] = await _count("tool_history", {"client_id": cid, "tool": "email", "created_at": rng})
    if tool_active(doc, "review-replies"):
        m["review_replies"] = await _count("tool_history", {"client_id": cid, "tool": "review", "created_at": rng})
    return m


LABELS = {"chats": ("Website Chatbot", "Chats"), "chat_leads": ("Website Chatbot", "Chatbot leads"),
          "followup_emails": ("Lead Follow-up", "Follow-up emails sent"), "leads_stopped": ("Lead Follow-up", "Leads replied or stopped"),
          "quotes_sent": ("Quote Generator", "Quotes sent"), "quotes_accepted": ("Quote Generator", "Quotes accepted"), "accepted_value": ("Quote Generator", "Accepted value"),
          "invoice_reminders": ("Invoice Chaser", "Invoice reminders sent"), "invoices_paid": ("Invoice Chaser", "Invoices marked paid"),
          "paid_amount": ("Invoice Chaser", "Amount marked paid"), "overdue_total": ("Invoice Chaser", "Overdue total at week end"),
          "onboarding_sent": ("Client Onboarding Docs", "Onboarding packs sent"), "onboarding_completed": ("Client Onboarding Docs", "Onboarding forms completed"),
          "appt_reminders": ("Appointment Reminders", "Reminder emails sent"), "appt_confirmed": ("Appointment Reminders", "Appointments confirmed"),
          "crm_records": ("CRM Data Entry", "CRM records added"), "drafts": ("Email Reply Drafter", "Reply drafts written"),
          "review_replies": ("Review Replies", "Review replies written")}
MONEY = {"accepted_value", "paid_amount", "overdue_total"}


def change(cur, prev):
    d = round(cur - prev, 2)
    pct = None if prev == 0 else round((cur - prev) / prev * 100)
    return d, pct


def hours(m: dict) -> float:
    return round(sum(m.get(k, 0) * v for k, v in MINUTES.items()) / 60, 1)


def parse_numbers(text: str) -> dict:
    rows = list(csv.reader(io.StringIO(text.strip().lstrip("\ufeff"))))
    out = {}
    for r in rows:
        if len(r) < 2 or not r[0].strip():
            continue
        try:
            out[r[0].strip()[:80]] = round(float(r[1].replace(",", "").replace("$", "").strip()), 2)
        except ValueError:
            continue  # header row or non-number
        if len(out) >= 20:
            break
    return out


async def your_numbers(st: dict) -> tuple:
    if st.get("csv_link"):
        try:
            from appointments import safe_get
            r = await safe_get(st["csv_link"], 15)
            nums = parse_numbers(r.text) if r.status_code == 200 and len(r.content) < 200_000 else {}
            if not nums:
                raise ValueError("no numbers")
            return nums, ""
        except Exception as e:
            logger.info("Published CSV unreadable: %s", e)
            return {}, MSG_CSV_FAIL
    return dict((st.get("upload") or {}).get("numbers") or {}), ""


async def settings_of(cid: str) -> dict:
    return await db.ops_settings.find_one({"_id": cid}) or {"recipients": [], "csv_link": ""}


# ---------- summary (model writes words only, from the computed numbers) ----------
def allowed_numbers(rows: list, hrs: float, prev_hrs: float) -> set:
    nums = {round(hrs, 1), round(prev_hrs, 1), round(abs(hrs - prev_hrs), 1)}
    for r in rows:
        for k in ("value", "prev", "change"):
            if r.get(k) is not None:
                nums |= {round(abs(r[k]), 2), round(abs(r[k]))}
        if r.get("pct") is not None:
            nums.add(abs(r["pct"]))
    return nums


def numbers_ok(text: str, allowed: set) -> bool:
    for n in re.findall(r"\d[\d,]*(?:\.\d+)?", text):
        v = float(n.replace(",", ""))
        if not any(abs(v - a) < 0.051 for a in allowed):
            return False
    return True


def fallback_summary(rows, hrs) -> tuple:
    top = sorted([r for r in rows if r["value"]], key=lambda r: -r["value"])[:3]
    s = [f"Here are your numbers for the week. Your tools saved an estimated {hrs} hours."]
    s += [f"{r['label']}: {r['display']}." for r in top] or ["It was a quiet week with no activity recorded."]
    return " ".join(s), []


async def write_summary(doc, rows, hrs, prev_hrs) -> tuple:
    allowed = allowed_numbers(rows, hrs, prev_hrs)
    facts = [{"metric": r["label"], "this_week": r["display"], "last_week": r["prev_display"], "change": r["change_display"]} for r in rows]
    system = ("You write a short weekly operations summary for a small business owner. Use only the numbers given, exactly as given. "
              "Never invent numbers, causes or events. Plain and friendly. Never use em dashes or en dashes. Never mention being an AI. Reply with one JSON object only.")
    prompt = f"""Business: {profile_of(doc).business_name}
Estimated hours saved: {hrs} this week, {prev_hrs} last week.
Metrics: {json.dumps(facts)}
Write a 3 to 5 sentence summary, and up to 3 short "Worth a look" notes about notable changes (empty list if nothing stands out).
Reply as: {{"summary": "...", "notes": ["..."]}}"""
    for _ in range(2):
        try:
            raw = await llm(model_of(doc), system, prompt)
            j = json.loads(raw[raw.find("{"): raw.rfind("}") + 1])
            summ = undash(str(j["summary"]))[:1200]
            notes = [undash(str(n))[:300] for n in (j.get("notes") or [])][:3]
            text = summ + " " + " ".join(notes)
            if not SELF_REF.search(text) and numbers_ok(text, allowed):
                return summ, notes
        except Exception as e:
            logger.info("Report summary attempt failed: %s", e)
    return fallback_summary(rows, hrs)


# ---------- build / send ----------
async def build(doc, monday: date) -> dict:
    prof = profile_of(doc)
    cur, prev = await raw_metrics(doc, monday), await raw_metrics(doc, monday - timedelta(days=7))
    fmt = lambda k, v: money(v, prof.currency) if k in MONEY else f"{int(v):,}"  # noqa: E731
    rows = []
    for k, v in cur.items():
        p = prev.get(k, 0)
        d, pct = change(v, p)
        sign = "+" if d > 0 else "-" if d < 0 else ""
        cd = "no change" if d == 0 else f"{sign}{money(abs(d), prof.currency) if k in MONEY else f'{int(abs(d)):,}'}" + (f" ({sign}{abs(pct)}%)" if pct is not None else "")
        tool, label = LABELS[k]
        rows.append({"key": k, "tool": tool, "label": label, "value": v, "prev": p, "change": d, "pct": pct,
                     "display": fmt(k, v), "prev_display": fmt(k, p), "change_display": cd})
    hrs, prev_hrs = hours(cur), hours(prev)
    st = await settings_of(doc["_id"])
    nums, csv_note = await your_numbers(st)
    last = await db.ops_reports.find_one({"client_id": doc["_id"], "week_start": (monday - timedelta(days=7)).isoformat()}, sort=[("created_at", -1)])
    prev_nums = {n["metric"]: n["value"] for n in (last or {}).get("your_numbers", [])}
    yours = []
    for k, v in nums.items():
        d, pct = change(v, prev_nums[k]) if k in prev_nums else (None, None)
        yours.append({"metric": k, "value": v, "prev": prev_nums.get(k), "change": d, "pct": pct})
    summary, notes = await write_summary(doc, rows, hrs, prev_hrs)
    return {"week_start": monday.isoformat(), "week_end": (monday + timedelta(days=6)).isoformat(), "metrics": rows,
            "hours_saved": hrs, "prev_hours_saved": prev_hrs, "minutes_per_action": MINUTES, "summary": summary, "notes": notes,
            "your_numbers": yours, "csv_note": csv_note, "timezone": prof.timezone}


def num_change(n: dict) -> str:
    if n.get("change") is None:
        return ""
    if n["change"] == 0:
        return "no change"
    pct = f" ({abs(n['pct'])}%)" if n.get("pct") is not None else ""
    return f"{'+' if n['change'] > 0 else '-'}{abs(n['change']):,}{pct}"


def report_email(prof, r: dict, link: str) -> tuple:
    wk = f"{date.fromisoformat(r['week_start']).strftime('%b %-d')} to {date.fromisoformat(r['week_end']).strftime('%b %-d, %Y')}"
    td = 'style="padding:8px 6px;border-bottom:1px solid #E6E1D8;font-family:Arial,sans-serif;font-size:14px"'
    rows = "".join(f"<tr><td {td}>{esc(m['label'])}</td><td {td} align=\"right\"><b>{esc(m['display'])}</b></td><td {td} align=\"right\" style=\"color:#5C564E\">{esc(m['change_display'])}</td></tr>" for m in r["metrics"])
    yours = "".join(f"<tr><td {td}>{esc(n['metric'])}</td><td {td} align=\"right\"><b>{n['value']:,}</b></td><td {td} align=\"right\">{num_change(n)}</td></tr>" for n in r["your_numbers"])
    notes = "".join(f"<li style=\"margin:0 0 6px 0\">{esc(n)}</li>" for n in r["notes"])
    logo = (f'<img src="{esc(prof.logo_url, quote=True)}" alt="{esc(prof.business_name, quote=True)}" style="max-height:44px;max-width:200px;display:block">'
            if prof.logo_url else f'<span style="font-family:Georgia,serif;font-size:22px">{esc(prof.business_name)}</span>')
    html = f"""<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#F4F2EE"><tr><td align="center" style="padding:28px 14px">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:600px;background:#FFFFFF;border-top:4px solid {prof.brand_color}">
<tr><td style="padding:24px 28px 4px 28px">{logo}</td></tr>
<tr><td style="padding:12px 28px;font-family:Georgia,serif;color:#141312"><h1 style="margin:0 0 4px 0;font-weight:400;font-size:26px">Your week, {wk}</h1>
<p style="margin:0 0 16px 0;font-family:Arial,sans-serif;font-size:14px;color:#5C564E">Estimated hours saved: <b style="color:#141312">{r['hours_saved']}</b> (estimate; last week {r['prev_hours_saved']})</p>
<p style="margin:0 0 16px 0;font-size:16px;line-height:1.6">{esc(r['summary'])}</p>
{f'<p style="margin:0 0 6px 0;font-family:Arial,sans-serif;font-size:12px;letter-spacing:1px;color:{prof.brand_color}">WORTH A LOOK</p><ul style="margin:0 0 16px 18px;padding:0;font-size:15px">{notes}</ul>' if notes else ''}
<table role="presentation" width="100%" cellpadding="0" cellspacing="0">{rows or f'<tr><td {td}>No tool activity this week.</td></tr>'}</table>
{f'<p style="margin:20px 0 6px 0;font-family:Arial,sans-serif;font-size:12px;letter-spacing:1px;color:{prof.brand_color}">YOUR NUMBERS</p><table role="presentation" width="100%" cellpadding="0" cellspacing="0">{yours}</table>' if yours else ''}
{f'<p style="margin:16px 0 0 0;font-family:Arial,sans-serif;font-size:14px;color:#BF3A1D">{esc(r["csv_note"])}</p>' if r['csv_note'] else ''}
<p style="margin:22px 0 8px 0"><a href="{esc(link, quote=True)}" style="display:inline-block;padding:12px 22px;background:{prof.brand_color};color:#FFFFFF;font-family:Arial,sans-serif;font-weight:bold;text-decoration:none">View the full report</a></p></td></tr>
<tr><td style="padding:14px 28px 20px 28px;border-top:1px solid #E6E1D8;font-family:Arial,sans-serif;font-size:12px;color:#9A938A">Hours saved is an estimate from fixed minutes per action. Sent with Fieldwork</td></tr>
</table></td></tr></table>"""
    text = "\n".join([f"Your week, {wk}", f"Estimated hours saved: {r['hours_saved']} (estimate; last week {r['prev_hours_saved']})", "", r["summary"], ""]
                     + [f"- {n}" for n in r["notes"]] + [""] + [f"{m['label']}: {m['display']} ({m['change_display']})" for m in r["metrics"]]
                     + (["\nYour numbers:"] + [f"{n['metric']}: {n['value']:,} {num_change(n)}".strip() for n in r["your_numbers"]] if r["your_numbers"] else [])
                     + ([r["csv_note"]] if r["csv_note"] else []) + ["", f"View the full report: {link}"])
    return html, text, f"Your week at {prof.business_name}: {wk}"


async def make_and_send(doc, monday: date, preview: bool, rid: Optional[str] = None) -> dict:
    data = await build(doc, monday)
    prof = profile_of(doc)
    rid = rid or uuid.uuid4().hex
    to = [doc["email"]] + ([] if preview else (await settings_of(doc["_id"])).get("recipients", []))
    html, text, subject = report_email(prof, data, f"{PUBLIC_BASE}/portal/ops-report?open={rid}")
    sent, mids, failed = [], [], []
    for addr in to:
        try:
            mids.append(await deliver(to=addr, subject=("[Preview] " if preview else "") + subject, html=html, text=text, from_name=prof.business_name,
                                      reply_to=prof.email or doc["email"], idempotency_key=f"ops-{rid}-{addr}"))
            sent.append(addr)
        except MailError as e:
            if e.transient and not sent:
                await db.ops_reports.update_one({"_id": rid}, {"$set": {**data, "status": "Failed", "error": str(e)}})
                raise
            failed.append({"to": addr, "error": str(e)})
    status = "Sent" if sent else "Not delivered"
    err = "; ".join(f"{f['to']}: {f['error']}" for f in failed)
    await db.ops_reports.update_one({"_id": rid}, {"$set": {**data, "status": status, "sent_to": sent, "failed": failed, "error": err,
                                                            "message_ids": mids, "sent_at": now_iso()}})
    return await db.ops_reports.find_one({"_id": rid})


def out(r: dict) -> dict:
    return {k: r.get(k) for k in ("week_start", "week_end", "metrics", "hours_saved", "prev_hours_saved", "minutes_per_action", "summary", "notes",
                                  "your_numbers", "csv_note", "status", "sent_to", "sent_at", "preview", "created_at", "error", "timezone")} | {"id": r["_id"]}


async def run_weekly(doc, monday: date) -> Optional[dict]:
    """Idempotent per client per week: a unique (client_id, week_start, kind) claim before anything is sent."""
    rid = uuid.uuid4().hex
    try:
        await db.ops_reports.insert_one({"_id": rid, "client_id": doc["_id"], "week_start": monday.isoformat(), "kind": "weekly", "preview": False,
                                         "status": "Sending", "created_at": now_iso()})
    except Exception:
        return None
    if in_trial(doc, SLUG) and await tool_usage(doc, SLUG) >= TRIAL_CAPS[SLUG]["reports"]:
        await db.ops_reports.update_one({"_id": rid}, {"$set": {"status": "Skipped", "error": cap_msg(SLUG), "week_end": (monday + timedelta(days=6)).isoformat()}})
        return await db.ops_reports.find_one({"_id": rid})
    try:
        r = await make_and_send(doc, monday, False, rid)
        if r["status"] == "Sent":
            await record_usage(doc, SLUG)
        return r
    except MailError:
        await db.ops_reports.update_one({"_id": rid}, {"$set": {"status": "Retrying"}})
        return await db.ops_reports.find_one({"_id": rid})


async def ops_loop():
    while True:
        try:
            now = datetime.now(timezone.utc)
            for doc in await db.users.find({"role": "client", "$or": [{f"tools.{SLUG}": {"$exists": True}}, {f"free_access.{SLUG}": {"$exists": True}},
                                                                       {"trial.status": "running"}]}).to_list(5000):
                if not tool_active(doc, SLUG) or doc.get("suspended"):
                    continue
                local = now.astimezone(tz_of(doc))
                if local.weekday() == 0 and local.hour >= 8:
                    monday = local.date() - timedelta(days=7)
                    ex = await db.ops_reports.find_one({"client_id": doc["_id"], "week_start": monday.isoformat(), "kind": "weekly"})
                    if ex and ex["status"] == "Retrying":
                        try:
                            r = await make_and_send(doc, monday, False, ex["_id"])
                            if r["status"] == "Sent":
                                await record_usage(doc, SLUG)
                        except MailError:
                            pass
                    elif not ex:
                        await run_weekly(doc, monday)
        except Exception:
            logger.exception("Weekly report loop failed")
        await asyncio.sleep(60)


# ---------- portal ----------
@router.get("/settings")
async def get_settings(doc: dict = Depends(ops_client)):
    st = await settings_of(doc["_id"])
    up = st.get("upload") or {}
    return {"recipients": st.get("recipients", []), "csv_link": st.get("csv_link", ""), "upload": {"numbers": up.get("numbers", {}), "uploaded_at": up.get("uploaded_at")},
            "timezone": profile_of(doc).timezone, "minutes_per_action": MINUTES, "next_week_start": last_full_week(doc).isoformat()}


@router.put("/settings")
async def put_settings(body: SettingsIn, doc: dict = Depends(ops_client)):
    rec = []
    for r in body.recipients:
        r = r.strip().lower()
        if not r:
            continue
        if not EMAIL_RE.match(r):
            raise HTTPException(422, MSG_BAD_EMAIL)
        if r not in rec:
            rec.append(r)
    link = body.csv_link.strip()
    if link and not re.match(r"^https?://", link):
        raise HTTPException(422, "The CSV link must start with https://")
    await db.ops_settings.update_one({"_id": doc["_id"]}, {"$set": {"recipients": rec[:3], "csv_link": link}}, upsert=True)
    return await get_settings(doc)


@router.post("/numbers")
async def upload_numbers(body: CsvIn, doc: dict = Depends(ops_client)):
    nums = parse_numbers(body.csv)
    if not nums:
        raise HTTPException(422, "Use a CSV with two columns: metric,value")
    await db.ops_settings.update_one({"_id": doc["_id"]}, {"$set": {"upload": {"numbers": nums, "uploaded_at": now_iso()}}}, upsert=True)
    return await get_settings(doc)


@router.delete("/numbers")
async def clear_numbers(doc: dict = Depends(ops_client)):
    await db.ops_settings.update_one({"_id": doc["_id"]}, {"$unset": {"upload": ""}})
    return await get_settings(doc)


@router.post("/preview")
async def send_preview(body: PreviewIn, doc: dict = Depends(ops_client)):
    monday = body.week_start or last_full_week(doc)
    monday = monday - timedelta(days=monday.weekday())
    await enforce_trial_cap(doc, SLUG)
    rid = uuid.uuid4().hex
    await db.ops_reports.insert_one({"_id": rid, "client_id": doc["_id"], "week_start": monday.isoformat(), "kind": f"preview-{rid}", "preview": True,
                                     "status": "Sending", "created_at": now_iso()})
    try:
        r = await make_and_send(doc, monday, True, rid)
        if r["status"] == "Sent":
            await record_usage(doc, SLUG)
        return out(r)
    except MailError as e:
        raise send_failed(e)


@router.get("/reports")
async def archive(doc: dict = Depends(ops_client)):
    rows = await db.ops_reports.find({"client_id": doc["_id"]}, {"metrics": 0, "your_numbers": 0}).sort([("week_start", -1), ("created_at", -1)]).to_list(200)
    return [{"id": r["_id"], "week_start": r["week_start"], "week_end": r.get("week_end"), "preview": r.get("preview", False), "status": r.get("status"),
             "hours_saved": r.get("hours_saved"), "sent_to": r.get("sent_to", []), "created_at": r["created_at"]} for r in rows]


@router.get("/reports/{rid}")
async def one(rid: str, doc: dict = Depends(ops_client)):
    r = await db.ops_reports.find_one({"_id": rid, "client_id": doc["_id"]})
    if not r:
        raise HTTPException(404, "Report not found")
    return out(r)


@admin.post("/clients/{cid}/ops-report/run")
async def admin_run(cid: str, body: PreviewIn):
    """Test hook: run the scheduled Monday send now for a week (default the last full week). Idempotent like the scheduler."""
    doc = await db.users.find_one({"_id": cid})
    if not doc or not tool_active(doc, SLUG):
        raise HTTPException(404, "Client not found or tool not active")
    monday = body.week_start or last_full_week(doc)
    r = await run_weekly(doc, monday - timedelta(days=monday.weekday()))
    if r is None:
        return {"sent": False, "message": "Already sent for that week"}
    return {"sent": r["status"] == "Sent", **out(r)}


async def ensure_ops_indexes():
    await db.ops_reports.create_index([("client_id", 1), ("week_start", 1), ("kind", 1)], unique=True)
