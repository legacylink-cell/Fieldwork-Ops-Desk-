import os
import re
import json
import time
import uuid
import socket
import hashlib
from pathlib import Path
import secrets
import asyncio
import logging
import ipaddress
from decimal import Decimal, ROUND_HALF_UP
from typing import Annotated, List, Optional, Literal, Dict, Any
from urllib.parse import urlparse

import httpx
from bs4 import BeautifulSoup
from fastapi import FastAPI, APIRouter, HTTPException, Query, Depends, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from report_costs import costs_for
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field
from starlette.middleware.cors import CORSMiddleware
from emergentintegrations.llm.chat import LlmChat, UserMessage

from core import db, client, BaseDocument, now_iso, EMAIL_RE, MODELS, ModelLabel, NO_DASH_RULE, US_RULE, us_spelling, undash, deep_undash, IS_PROD, env
from auth import router as auth_router, require_admin, ensure_auth_indexes
from password_reset import router as reset_router, ensure_reset_indexes
from portal import router as portal_router, public as catalog_router
from overview import router as overview_router
from decks import router as decks_router, public as decks_public, ensure_deck_indexes
from setup_requests import admin as setup_admin, mine as setup_mine, ensure_setup_indexes
from admin import router as admin_router
from billing import router as billing_router, public as billing_public, admin as billing_admin
from sales import router as sales_router
from chatbot import router as chatbot_router, widget as widget_router, demo as demo_router, ensure_chatbot_indexes, chatbot_loop
from tools import router as tools_router, ensure_tools_indexes
from sequences import router as sequences_router, leads as seq_leads_router, public as seq_public, scheduler, ensure_sequence_indexes
from seed import run_seeds, link_demo_audit
from stripe_bootstrap import bootstrap as stripe_bootstrap
from trial import router as trial_router, admin as trial_admin, trial_loop, ensure_trial_indexes
from business import router as business_router, public as business_public
from quotes import router as quotes_router, notes as notes_router, public as quotes_public, quote_loop, ensure_quote_indexes
from invoices import router as invoices_router, public as invoices_public, invoice_tick, ensure_invoice_indexes
from onboarding import router as onboarding_router, public as onboarding_public, onb_loop, ensure_onboarding_indexes
from appointments import router as appt_router, public as appt_public, test_feeds as appt_test_feeds, appt_tick, appt_sync_loop, ensure_appt_indexes
from bookings import router as bookings_router, hooks as bookings_hooks, ensure_booking_indexes
from google_calendar import router as gcal_router, public as gcal_public, ensure_google_indexes
from crm import router as crm_router, ensure_crm_indexes
from ops_report import router as ops_router, admin as ops_admin, ops_loop, ensure_ops_indexes
from triage import router as triage_router, admin as triage_admin, triage_loop, ensure_triage_indexes
from triage_actions import router as triage_actions_router
from triage_compose import router as triage_compose_router, ensure_compose_indexes
from connect import router as connect_router, public as connect_public, ensure_connect_indexes
from brand import admin as brand_admin, public as brand_public
from leads import admin as leads_admin, public as leads_public, record as record_touch, backfill as backfill_leads, ensure_indexes as ensure_lead_indexes
from account_admin import router as account_admin_router, record_deploy, ensure_safety_indexes
from kpis import router as kpis_router, public as kpis_public, ensure_kpi_indexes
from crm_import import router as crm_import_router
from unmatched import admin as unmatched_admin
from admin_delete import router as admin_delete_router
from pricing import router as pricing_router, pricing_loop
from inbound import imap_loop, inbound_status, imap_configured, _poll_and_record
from smtp_mailer import ensure_smtp_indexes, status as mailer_status
from storage import init_storage
from llm_json import parse_json

EMERGENT_LLM_KEY = os.environ['EMERGENT_LLM_KEY']

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger("fieldwork")
logging.getLogger("stripe").setLevel(logging.WARNING)

app = FastAPI(title="Fieldwork API", version="3.0.0", openapi_url="/api/openapi.json", docs_url="/api/docs", redoc_url=None)
api = APIRouter(prefix="/api")


@app.middleware("http")
async def no_store_api(request, call_next):
    resp = await call_next(request)
    if request.url.path.startswith("/api/") and "cache-control" not in resp.headers:
        resp.headers["Cache-Control"] = "no-store"
    return resp


# ---------- constants ----------
TASK_TYPES = {
    "leads": {"label": "Lead follow-up", "unit": "new leads", "pct": "0.60",
              "basis": "First reply, qualification questions and follow-up nudges can be sent automatically; calls and closing stay human."},
    "invoices": {"label": "Invoicing & payment chasing", "unit": "invoices", "pct": "0.70",
                 "basis": "Reminder emails before and after the due date are rules-based; disputes stay human."},
    "support_emails": {"label": "Support email triage & replies", "unit": "support emails", "pct": "0.50",
                       "basis": "Sorting, routing and drafting replies to repeat questions; a person approves anything unusual."},
    "scheduling": {"label": "Scheduling & reminders", "unit": "bookings", "pct": "0.75",
                   "basis": "Confirmations and reminders replace most back-and-forth; the booking itself stays with you."},
    "data_entry": {"label": "Data entry & re-keying", "unit": "records", "pct": "0.80",
                   "basis": "Turning emails, notes and spreadsheets into clean records is highly repeatable work; a person checks before saving."},
    "reporting": {"label": "Weekly reporting", "unit": "reports", "pct": "0.65",
                  "basis": "Pulling numbers together and formatting them is automated; reading them and deciding stays with you."},
}

EMAIL_ERROR = "Enter a valid email so we can save your report"
URL_NOTE = "We couldn't read your website, so this report is based on your answers."
LLM_ERROR = "Your report is taking longer than usual. Try again"
AUDIT_DEADLINE = 55
SITE_TEXT_LIMIT = 5000

BANNED_PATTERNS = re.compile(
    r"\b(as an ai|as a language model|language model|i am an ai|i'm an ai|i am a bot|as an assistant|ai assistant|"
    r"i cannot browse|i don't have access|i do not have access|my training|large language model)\b",
    re.IGNORECASE,
)


# ---------- models ----------
class TaskInput(BaseModel):
    volume: int = Field(ge=0, le=100000, description="Tasks per week")
    minutes: float = Field(ge=0, le=600, description="Minutes per task")


class AuditRequest(BaseModel):
    email: str = ""
    name: str = Field(default="", max_length=120)
    company_name: str = Field(default="", max_length=160)
    industry: str = Field(default="", max_length=160)
    website_url: Optional[str] = Field(default=None, max_length=500)
    team_size: int = Field(ge=1, le=100000)
    hourly_cost: float = Field(ge=1, le=2000)
    tools: List[str] = Field(default_factory=list, max_length=30)
    interest_tools: List[Annotated[str, Field(pattern=r"^[a-z0-9-]{2,40}$")]] = Field(default_factory=list, max_length=20)
    tasks: Dict[str, TaskInput]
    model: ModelLabel
    attempt_id: Optional[str] = Field(default=None, max_length=64)


class Opportunity(BaseModel):
    rank: int
    task_key: str
    label: str
    title: str
    rationale: str
    approach: str
    volume: int
    minutes: float
    automation_pct: float
    hourly_cost: float
    minutes_saved_week: float
    hours_week: float
    annual_usd: int
    math: str
    benchmark_basis: str


class RoadmapItem(BaseModel):
    title: str
    detail: str


class Roadmap(BaseModel):
    day_30: List[RoadmapItem]
    day_60: List[RoadmapItem]
    day_90: List[RoadmapItem]


class Website(BaseModel):
    url: Optional[str] = None
    read: bool = False
    title: Optional[str] = None
    note: Optional[str] = None


class Totals(BaseModel):
    hours_week: float
    annual_usd: int
    hours_year: float
    formula: str


class Report(BaseDocument):
    created_at: str
    sample: bool = False
    model_label: str
    model_id: str
    company_name: str
    industry: str
    team_size: int
    hourly_cost: float
    tools: List[str]
    inputs: Dict[str, TaskInput]
    website: Website
    headline: str
    summary: str
    pull_quote: str
    opportunities: List[Opportunity]
    not_prioritised: List[Dict[str, Any]] = Field(default_factory=list)
    totals: Totals
    roadmap: Roadmap
    generation_seconds: float
    costs: Optional[Dict[str, Any]] = None


class Lead(BaseDocument):
    name: str = ""
    email: str
    company: str = ""
    phone: str = ""
    message: str = ""
    source: Literal["audit", "contact"]
    form: Optional[str] = None
    report_id: Optional[str] = None
    attempt_id: Optional[str] = None
    status: str = "new"
    created_at: str


class ContactRequest(BaseModel):
    name: str = ""
    email: str = ""
    company: str = ""
    phone: str = ""
    message: str = ""
    form: str = Field(default="", max_length=20)


class AuditResponse(BaseModel):
    report_id: str
    url_path: str


# ---------- math ----------
def D(v) -> Decimal:
    return Decimal(str(v))


def compute_line(key: str, t: TaskInput, hourly_cost: float) -> dict:
    pct = D(TASK_TYPES[key]["pct"])
    minutes_saved = D(t.volume) * D(t.minutes) * pct
    hours = (minutes_saved / 60).quantize(Decimal("0.01"), ROUND_HALF_UP)
    annual = (minutes_saved * 52 * D(hourly_cost) / 60).quantize(Decimal("1"), ROUND_HALF_UP)
    pct_i = int(pct * 100)
    ms = float(minutes_saved.normalize())
    return {
        "task_key": key,
        "label": TASK_TYPES[key]["label"],
        "volume": t.volume,
        "minutes": t.minutes,
        "automation_pct": float(pct),
        "hourly_cost": hourly_cost,
        "minutes_saved_week": ms,
        "hours_week": float(hours),
        "annual_usd": int(annual),
        "math": f"{t.volume} × {t.minutes:g} min × {pct_i}% = {ms:g} min/wk ({float(hours):g} h/wk); "
                f"{ms:g} min ÷ 60 × 52 wks × ${hourly_cost:g}/h = ${int(annual):,}/yr",
        "benchmark_basis": TASK_TYPES[key]["basis"],
    }


def compute_lines(req: AuditRequest) -> List[dict]:
    lines = [compute_line(k, t, req.hourly_cost) for k, t in req.tasks.items() if k in TASK_TYPES]
    return [ln for ln in lines if ln["minutes_saved_week"] > 0]


def totals_for(opps: List[dict]) -> Totals:
    hours = sum((D(o["hours_week"]) for o in opps), Decimal("0"))
    annual = sum(o["annual_usd"] for o in opps)
    return Totals(
        hours_week=float(hours),
        annual_usd=annual,
        hours_year=float(hours * 52),
        formula="Each line: tasks/week × minutes/task × automation % = minutes saved/week; ÷ 60 × 52 weeks × hourly cost = $/year. Totals are the sum of the lines above.",
    )


# ---------- website reading ----------
def _host_is_public(host: str) -> bool:
    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror:
        return False
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            return False
    return True


async def read_website(raw_url: str):
    url = raw_url.strip()
    if not re.match(r"^https?://", url, re.IGNORECASE):
        url = "https://" + url
    site = Website(url=url)
    text_out = ""
    try:
        host = urlparse(url).hostname
        if not host or not await asyncio.to_thread(_host_is_public, host):
            raise ValueError("unresolvable or non-public host")
        async with httpx.AsyncClient(timeout=httpx.Timeout(8.0), follow_redirects=True, max_redirects=4,
                                     headers={"User-Agent": "Mozilla/5.0 (compatible; FieldworkAudit/1.0)"}) as hc:
            r = await hc.get(url)
        if r.status_code >= 400 or "html" not in r.headers.get("content-type", "html"):
            raise ValueError(f"status {r.status_code}")
        soup = BeautifulSoup(r.text[:2_000_000], "lxml")
        for tag in soup(["script", "style", "noscript", "svg", "iframe", "template"]):
            tag.decompose()
        title = (soup.title.string or "").strip() if soup.title else ""
        desc_tag = soup.find("meta", attrs={"name": "description"})
        desc = desc_tag.get("content", "").strip() if desc_tag else ""
        text = re.sub(r"\s+", " ", soup.get_text(" ")).strip()
        if len(f"{title} {desc} {text}".strip()) < 60:
            raise ValueError("too little text")
        site.read = True
        site.title = title[:160] or None
        text_out = f"{title}\n{desc}\n{text}"[:SITE_TEXT_LIMIT]
    except Exception as e:
        logger.info("website read failed for %s: %s", url, e)
        site.read = False
        site.note = URL_NOTE
    return site, text_out


# ---------- LLM ----------
SYSTEM_PROMPT = f"""You are a senior operations consultant at Fieldwork, a small firm that automates back-office work for owner-run businesses. You have twenty years of running and fixing operations: dispatch desks, accounts receivable, customer service teams. You write the way you talk to an owner across their own desk: plain, specific, a little dry, no hype.

Hard rules:
- Never refer to yourself as an AI, a model, an assistant, a bot or software. Never say "As an AI", "language model" or anything similar. Never mention how this text was produced. Write as a person at Fieldwork ("we").
- Never invent numbers. You may only quote figures that appear in COMPUTED FIGURES, exactly as given. Do not calculate new totals, percentages or prices.
- No buzzwords: avoid "leverage", "synergy", "revolutionize", "unlock", "supercharge", "AI-powered", "game-changer", "seamless". No emoji. No exclamation marks.
- Recommend only what Fieldwork actually offers (see WHAT FIELDWORK OFFERS). Never say or imply that Fieldwork connects to, syncs with, logs in to or builds inside any other software (for example QuickBooks, Xero, Zoho, Salesforce, Slack, Zapier apps, Google Calendar accounts, Gmail or Outlook mailboxes, job software). You may mention the business's own tools only as a source of CSV exports, calendar links or forwarding rules, as described below.
- If something needs work beyond the tools, call it a done-for-you project that we would scope and quote by hand. Always say "we", never "our team". Do not describe how that project would connect to other software.
- {NO_DASH_RULE}
- Reply with a single JSON object and nothing else.

WHAT FIELDWORK OFFERS (self-serve tools in the client portal):
- Website Chatbot: answers website visitors from the pages and FAQs the business gives it, saves name and email as a lead.
- Email Reply Drafter: drafts a reply in the business's voice from a pasted or forwarded email. The owner sends it.
- Review Replies: drafts replies to pasted or forwarded review notifications. The owner posts them.
- Lead Follow-up: sends the business's own 1 to 4 step email sequence to new leads from website forms (a private web address), forwarded lead emails, the chatbot, CSV or by hand. A lead's reply stops the rest automatically and is forwarded to the business; unsubscribes stop it too.
- Quote Generator: quotes priced only from the business's rate card, sent as a page the customer accepts online, with optional reminders.
- Client Onboarding Docs: welcome pack and online intake form for new customers.
- Invoice Chaser: reminder emails before and after the due date for invoices added by hand or imported from CSV. It does not create invoices and does not connect to accounting software.
- Appointment Reminders: reads a private calendar link (ICS) every 15 minutes or appointments added by hand or CSV, emails reminders with Confirm and Reschedule links. A customer reply pauses that appointment's reminders. It does not book appointments.
- CRM Data Entry: turns an email, note or call summary into contact, company, deal and next-step fields, with CSV import, and optional one-way sending to HubSpot or Pipedrive only.
- Weekly Ops Report: Monday 8am email with last week's numbers from the Fieldwork tools, plus extra numbers from a CSV or published sheet link.
- Support Triage: sorts and summarizes support email forwarded to a private address, drafts replies, alerts for urgent mail. Nothing is sent without a click.
Done-for-you projects: custom work we scope after the audit and quote in writing."""


def _interest_names(slugs: List[str]) -> str:
    from tool_catalog import BUILT
    names = {t["slug"]: t["name"] for t in BUILT}
    return ", ".join(names[s] for s in slugs if s in names)


def build_prompt(req: AuditRequest, lines: List[dict], site: Website, site_text: str) -> str:
    fig = "\n".join(
        f"- task_key={ln['task_key']} | {ln['label']} | {ln['volume']}/wk × {ln['minutes']:g} min × {int(ln['automation_pct']*100)}% "
        f"=> {ln['hours_week']:g} h/wk, ${ln['annual_usd']:,}/yr" for ln in lines
    )
    site_block = f"WEBSITE TEXT (from {site.url}, truncated):\n{site_text}" if site.read else "WEBSITE: not available. Base everything on the answers."
    return f"""Write an automation audit for this business.

BUSINESS: {req.company_name or 'unnamed business'}
INDUSTRY / WHAT THEY DO: {req.industry or 'not stated'}
TEAM SIZE: {req.team_size}
LOADED HOURLY COST: ${req.hourly_cost:g}/h
TOOLS THEY USE: {', '.join(req.tools) or 'not stated'}
FIELDWORK TOOLS THEY PICKED IN OUR ROI CALCULATOR (interest only, not a purchase): {_interest_names(req.interest_tools) or 'none'}

COMPUTED FIGURES (fixed, calculated by us; do not change):
{fig}

{site_block}

Return JSON with exactly this shape:
{{
  "headline": "one plain sentence, max 14 words, specific to this business",
  "summary": "two short paragraphs, max 110 words total, separated by \\n\\n. What you'd fix first and why, referencing what they do.",
  "pull_quote": "one memorable sentence, max 22 words, an operator's observation about their week",
  "opportunities": [
    {{"task_key": "one of the task_keys above", "title": "max 8 words", "rationale": "max 40 words: why this is worth doing for them", "approach": "max 40 words: which Fieldwork tool does it and how the business feeds it, or that it would be a done-for-you project"}}
  ],
  "roadmap": {{
    "day_30": [{{"title": "max 8 words", "detail": "max 30 words"}}],
    "day_60": [{{"title": "...", "detail": "..."}}],
    "day_90": [{{"title": "...", "detail": "..."}}]
  }}
}}

Rules for opportunities: choose which task_keys are worth automating and rank them, best first (weigh savings, ease and risk). Use only task_keys listed above, each at most once. Skip a task only if it is genuinely a poor fit. Roadmap: 2 or 3 items per stage, in the order you'd actually do them, referring to this business by name or trade."""


def _extract_json(text: str) -> dict:
    return parse_json(text)


def scrub(text: Any) -> str:
    text = undash(str(text or "").strip())
    if not BANNED_PATTERNS.search(text):
        return text
    sentences = re.split(r"(?<=[.!?])\s+", text)
    return " ".join(s for s in sentences if not BANNED_PATTERNS.search(s)).strip()


async def call_model(label: str, system: str, prompt: str, timeout: float) -> dict:
    provider, model_id = MODELS[label]
    chat = LlmChat(api_key=EMERGENT_LLM_KEY, session_id=f"audit-{uuid.uuid4()}", system_message=f"{system}\n{US_RULE}").with_model(provider, model_id)
    raw = await asyncio.wait_for(chat.send_message(UserMessage(text=prompt)), timeout=timeout)
    return _extract_json(us_spelling(raw if isinstance(raw, str) else str(raw)))


def merge_opportunities(data: dict, lines: List[dict]):
    by_key = {ln["task_key"]: ln for ln in lines}
    chosen, seen = [], set()
    for item in data.get("opportunities") or []:
        key = str(item.get("task_key", "")).strip()
        if key in by_key and key not in seen:
            seen.add(key)
            chosen.append({**by_key[key], "title": scrub(item.get("title")) or by_key[key]["label"],
                           "rationale": scrub(item.get("rationale")), "approach": scrub(item.get("approach"))})
    if not chosen:
        raise ValueError("model selected no valid opportunities")
    for i, o in enumerate(chosen, 1):
        o["rank"] = i
    rest = [{k: ln[k] for k in ("task_key", "label", "hours_week", "annual_usd")} for k2, ln in by_key.items() if k2 not in seen]
    return chosen, rest


def clean_roadmap(rm: dict) -> Roadmap:
    out = {}
    for stage in ("day_30", "day_60", "day_90"):
        items = [RoadmapItem(title=scrub(i.get("title")), detail=scrub(i.get("detail")))
                 for i in (rm or {}).get(stage, []) if isinstance(i, dict)]
        items = [i for i in items if i.title]
        if not items:
            raise ValueError(f"roadmap stage {stage} empty")
        out[stage] = items[:4]
    return Roadmap(**out)


async def generate_report(req: AuditRequest, sample: bool = False) -> Report:
    started = time.monotonic()
    lines = compute_lines(req)
    if not lines:
        raise HTTPException(422, "Add at least one task with a weekly volume and minutes per task.")
    site, site_text = Website(), ""
    if req.website_url and req.website_url.strip():
        site, site_text = await read_website(req.website_url)
    prompt = build_prompt(req, lines, site, site_text)
    data = None
    for attempt in range(2):
        try:
            remaining = AUDIT_DEADLINE - (time.monotonic() - started)
            data = await call_model(req.model, SYSTEM_PROMPT, prompt, remaining)
            opps, rest = merge_opportunities(data, lines)
            roadmap = clean_roadmap(data.get("roadmap"))
            break
        except asyncio.TimeoutError:
            logger.warning("LLM timeout (%s)", req.model)
            raise HTTPException(503, LLM_ERROR)
        except Exception as e:
            logger.warning("LLM attempt %s failed (%s): %s", attempt + 1, req.model, e)
            if attempt == 1 or AUDIT_DEADLINE - (time.monotonic() - started) < 20:
                raise HTTPException(503, LLM_ERROR)
    return Report(
        _id=secrets.token_urlsafe(9),
        created_at=now_iso(),
        sample=sample,
        model_label=req.model,
        model_id=MODELS[req.model][1],
        company_name=req.company_name,
        industry=req.industry,
        team_size=req.team_size,
        hourly_cost=req.hourly_cost,
        tools=req.tools,
        inputs={k: v for k, v in req.tasks.items() if k in TASK_TYPES},
        website=site,
        headline=scrub(data.get("headline")) or f"Where {req.company_name or 'your team'}'s week is going",
        summary=scrub(data.get("summary")),
        pull_quote=scrub(data.get("pull_quote")),
        opportunities=[Opportunity(**o) for o in opps],
        not_prioritised=rest,
        totals=totals_for(opps),
        roadmap=roadmap,
        generation_seconds=round(time.monotonic() - started, 1),
    )


# ---------- routes ----------
@api.get("/")
async def root():
    return {"service": "fieldwork", "status": "ok"}


@api.get("/seo/config")
async def seo_config():
    return {"public_base_url": os.environ["PUBLIC_BASE_URL"].rstrip("/")}


@api.get("/health")
async def health():
    return {"status": "ok"}


@api.get("/audit/config")
async def audit_config():
    return {
        "models": list(MODELS.keys()),
        "task_types": [{"key": k, "label": v["label"], "unit": v["unit"], "automation_pct": float(v["pct"]), "basis": v["basis"]}
                       for k, v in TASK_TYPES.items()],
        "messages": {"email_error": EMAIL_ERROR, "url_note": URL_NOTE, "llm_error": LLM_ERROR},
    }


async def upsert_audit_lead(req: AuditRequest, report_id: Optional[str] = None) -> None:
    lead = Lead(name=req.name.strip(), email=req.email.strip().lower(), company=req.company_name.strip(),
                source="audit", attempt_id=req.attempt_id, report_id=report_id, created_at=now_iso())
    doc = lead.to_mongo()
    if req.attempt_id:
        created = doc.pop("created_at")
        if report_id is None:
            doc.pop("report_id")
        await db.leads.update_one({"attempt_id": req.attempt_id, "source": "audit"},
                                  {"$set": doc, "$setOnInsert": {"created_at": created}}, upsert=True)
    else:
        await db.leads.insert_one(doc)


@api.post("/audit", response_model=AuditResponse)
async def create_audit(req: AuditRequest, request: Request):
    if not EMAIL_RE.match(req.email.strip()):
        raise HTTPException(422, EMAIL_ERROR)
    if not req.attempt_id:
        req.attempt_id = str(uuid.uuid4())
    await upsert_audit_lead(req)
    who = dict(email=req.email, request=request, url=req.website_url, name=req.name, company=req.company_name)
    await record_touch("audit_started", key=f"audit_started:{req.attempt_id}", detail={"step": "submitted", "model": req.model}, **who)
    report = await generate_report(req)
    await db.reports.insert_one(report.to_mongo())
    await upsert_audit_lead(req, report.id)
    await record_touch("audit", key=f"audit:{report.id}", detail={"report_id": report.id}, **who)
    return AuditResponse(report_id=report.id, url_path=f"/report/{report.id}")


@api.get("/reports/sample", response_model=AuditResponse)
async def sample_report():
    doc = await db.reports.find_one({"sample": True}, {"_id": 1}, sort=[("created_at", -1)])
    if not doc:
        raise HTTPException(404, "Sample report is still being prepared.")
    return AuditResponse(report_id=doc["_id"], url_path=f"/report/{doc['_id']}")


@api.get("/reports/{report_id}", response_model=Report, response_model_by_alias=False)
async def get_report(report_id: str):
    report = Report.from_mongo(deep_undash(await db.reports.find_one({"_id": report_id})))
    if not report:
        raise HTTPException(404, "Report not found")
    report.costs = costs_for([o.model_dump() for o in report.opportunities])
    return report


@api.post("/contact", response_model=Lead, response_model_by_alias=False, status_code=201)
async def create_contact(req: ContactRequest, request: Request):
    errors = {}
    if not req.name.strip():
        errors["name"] = "Tell us your name."
    if not EMAIL_RE.match(req.email.strip()):
        errors["email"] = "Enter a valid email address."
    if not req.company.strip() and req.form != "home":
        errors["company"] = "Which business is this for?"
    if not req.message.strip():
        errors["message"] = "Tell us a little about what's eating your week."
    if errors:
        raise HTTPException(422, {"errors": errors})
    lead = Lead(name=req.name.strip()[:120], email=req.email.strip().lower(), company=req.company.strip()[:160],
                phone=req.phone.strip()[:40], message=req.message.strip()[:5000], source="contact", form=("home" if req.form == "home" else "contact"), created_at=now_iso())
    res = await db.leads.insert_one(lead.to_mongo())
    lead.id = str(res.inserted_id)
    await record_touch("contact", email=lead.email, request=request, key=f"contact:{lead.id}", name=lead.name, company=lead.company,
                       detail={"message": lead.message[:1000], "phone": lead.phone})
    return lead


@api.get("/leads", response_model=List[Lead], response_model_by_alias=False, dependencies=[Depends(require_admin)])
async def list_leads(source: Optional[Literal["audit", "contact"]] = None, limit: int = Query(100, ge=1, le=500)):
    q = {"source": source} if source else {}
    docs = await db.leads.find(q).sort("created_at", -1).to_list(limit)
    return [Lead.from_mongo(d) for d in docs]


app.include_router(api)
app.include_router(auth_router)
app.include_router(reset_router)
app.include_router(portal_router)
app.include_router(overview_router)
app.include_router(catalog_router)
app.include_router(admin_router)
app.include_router(billing_router)
app.include_router(billing_public)
app.include_router(billing_admin)
app.include_router(sales_router)
app.include_router(trial_router)
app.include_router(trial_admin)
app.include_router(business_router)
app.include_router(business_public)
app.include_router(quotes_router)
app.include_router(notes_router)
app.include_router(quotes_public)
app.include_router(invoices_router)
app.include_router(invoices_public)
app.include_router(onboarding_router)
app.include_router(onboarding_public)
app.include_router(bookings_router)
app.include_router(bookings_hooks)
app.include_router(gcal_router)
app.include_router(gcal_public)
app.include_router(appt_router)
app.include_router(appt_public)
app.include_router(appt_test_feeds)
app.include_router(crm_router)
app.include_router(ops_router)
app.include_router(ops_admin)
app.include_router(triage_compose_router)
app.include_router(triage_actions_router)
app.include_router(triage_router)
app.include_router(triage_admin)
app.include_router(connect_router)
app.include_router(leads_admin)
app.include_router(account_admin_router)
app.include_router(kpis_router)
app.include_router(decks_router)
app.include_router(decks_public)
app.include_router(setup_admin)
app.include_router(setup_mine)
app.include_router(kpis_public)
app.include_router(crm_import_router)
app.include_router(unmatched_admin)
app.include_router(admin_delete_router)
app.include_router(pricing_router)
app.include_router(brand_admin)
app.include_router(brand_public)
app.include_router(leads_public)
app.include_router(connect_public)


@app.get("/api/admin/mailer", dependencies=[Depends(require_admin)])
async def admin_mailer():
    s = await mailer_status()
    imap = await db.mailer_state.find_one({"_id": "imap"}) or {}
    return {**s, "imap_last_poll": imap.get("last_poll"), "imap_error": imap.get("last_error"), "inbound": await inbound_status()}


@app.post("/api/admin/inbound/check", dependencies=[Depends(require_admin)])
async def admin_inbound_check(reprocess: bool = True):
    """Poll the mailbox now. With reprocess, mail from the last 14 days that was skipped or unmatched is tried again (duplicates are ignored)."""
    if not imap_configured():
        raise HTTPException(409, "Inbox reading isn't set up. Add IMAP_USER and IMAP_PASSWORD in Secrets, then try again.")
    try:
        res = await _poll_and_record(reprocess=reprocess)
    except Exception as e:
        raise HTTPException(502, f"Couldn't check the inbox: {type(e).__name__}: {str(e)[:200]}")
    by = {}
    for r in res:
        k = r.get("route") or r.get("action") or "other"
        by[k] = by.get(k, 0) + 1
    return {"processed": len(res), "by_route": by, "status": await inbound_status()}
app.include_router(chatbot_router)
app.include_router(widget_router)
app.include_router(demo_router)
app.include_router(tools_router)
app.include_router(sequences_router)
app.include_router(seq_leads_router)
app.include_router(seq_public)

def cors_origins() -> list:
    out = {o.strip().rstrip("/") for o in os.environ.get("CORS_ORIGINS", "").split(",") if o.strip() and o.strip() != "*"}
    out |= {os.environ[k].rstrip("/") for k in ("PUBLIC_BASE_URL", "APP_PUBLIC_URL") if os.environ.get(k)}
    # The www and bare-domain versions of a site both serve the app, so accept both.
    twins = set()
    for o in out:
        scheme, _, host = o.partition("://")
        if host and "." in host and not host.endswith(("preview.emergentagent.com", "emergent.host")) and not host.startswith("localhost"):
            twins.add(f"{scheme}://{host[4:]}" if host.startswith("www.") else f"{scheme}://www.{host}")
    return sorted(out | twins)


app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=cors_origins(),
    allow_methods=["*"],
    allow_headers=["*"],
)


async def _backfill_leads():
    try:
        logger.info("Leads backfill: %d records checked", await backfill_leads())
    except Exception:
        logger.exception("Leads backfill failed")


AUDIT_FIELD_MSG = {"greater_than_equal": "Enter {ge} or more", "less_than_equal": "Enter {le} or less", "int_from_float": "Enter a whole number",
                   "int_parsing": "Enter a whole number", "float_parsing": "Enter a number", "missing": "This is required"}


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    if request.url.path != "/api/audit":
        return JSONResponse(status_code=422, content={"detail": jsonable_encoder(exc.errors())})
    fields = []
    for e in exc.errors():
        loc = [str(x) for x in e.get("loc", []) if x != "body"]
        ctx = e.get("ctx") or {}
        msg = AUDIT_FIELD_MSG.get(e.get("type"), "Check this answer").format(**{k: f"{(int(v) if isinstance(v, float) and v.is_integer() else v):,}" if isinstance(v, (int, float)) else v for k, v in ctx.items()})
        fields.append({"field": ".".join(loc), "message": msg})
    first = fields[0] if fields else {"field": "", "message": "Check your answers"}
    return JSONResponse(status_code=422, content={"detail": f"{first['message']} ({first['field']}).", "fields": fields})


@app.exception_handler(Exception)
async def unhandled_error(request: Request, exc: Exception):
    ref = uuid.uuid4().hex[:8]
    logger.exception("Unhandled error %s on %s %s", ref, request.method, request.url.path)
    return JSONResponse(status_code=500, content={"detail": f"Something on our side failed (ref {ref}). Try again in a minute. If it keeps happening, email hello@fieldworkopsdesk.com with that reference.", "ref": ref})


TEST_ONLY = re.compile(r"^/api/(test-feeds|widget-test/|admin/triage/(inject|digest/)|admin/clients/[^/]+/(ops-report/run|trial/ends-at))")


@app.middleware("http")
async def edge_rules(request: Request, call_next):
    path = request.url.path
    if IS_PROD and TEST_ONLY.match(path):
        return JSONResponse({"detail": "Not Found"}, status_code=404)
    if path.startswith(("/api/widget/", "/api/leads/in/")):
        # The chat widget runs on clients' own sites without cookies, so any origin may read it.
        if request.method == "OPTIONS":
            return Response(status_code=204, headers={"Access-Control-Allow-Origin": "*", "Access-Control-Allow-Methods": "GET, POST",
                                                      "Access-Control-Allow-Headers": "Content-Type", "Access-Control-Max-Age": "600"})
        resp = await call_next(request)
        resp.headers["Access-Control-Allow-Origin"] = "*"
        if "access-control-allow-credentials" in resp.headers:
            del resp.headers["access-control-allow-credentials"]
        return resp
    return await call_next(request)


def _build_id() -> str:
    h = hashlib.sha1()
    for p in sorted(Path(__file__).parent.glob("*.py")):
        h.update(p.name.encode() + p.read_bytes())
    return h.hexdigest()[:10]


BUILD = _build_id()
STARTED_AT = now_iso()


@app.get("/api/meta")
async def meta():
    return {"test_tools": not IS_PROD, "build": BUILD, "started_at": STARTED_AT, "cleanup_panel": CLEANUP_ON}


CLEANUP_ON = IS_PROD or env("ALLOW_PROD_CLEANUP").lower() == "true"
PHRASES = {"default": "DELETE TEST DATA", "full": "RESET ALL DATA"}


class CleanupIn(BaseModel):
    confirm: str = ""
    mode: Literal["default", "full"] = "default"


def _cleanup(user, apply: bool, mode: str = "default"):
    from pymongo import MongoClient
    from cleanup import run
    sync = MongoClient(os.environ["MONGO_URL"])
    try:
        db_ = sync[os.environ["DB_NAME"]]
        owner = {"is_owner": user.email == os.environ["OWNER_ADMIN_EMAIL"].lower(), "owner_email": os.environ["OWNER_ADMIN_EMAIL"].lower()}
        if apply:
            return run(db_, apply=True, everything=mode == "full", by=user.email) | owner
        return {"default": run(db_), **({} if IS_PROD else {"full": run(db_, everything=True)})} | owner
    finally:
        sync.close()


@app.get("/api/admin/prod-cleanup")
async def prod_cleanup_preview(user=Depends(require_admin)):
    if not CLEANUP_ON:
        return {"enabled": False}
    return {"enabled": True, **await asyncio.to_thread(_cleanup, user, False)}


@app.post("/api/admin/prod-cleanup")
async def prod_cleanup_apply(body: CleanupIn, user=Depends(require_admin)):
    if not CLEANUP_ON:
        raise HTTPException(404, "Not Found")
    if user.email != os.environ["OWNER_ADMIN_EMAIL"].lower():
        raise HTTPException(403, f"Only {os.environ['OWNER_ADMIN_EMAIL']} can run the cleanup")
    if body.mode == "full" and IS_PROD:
        raise HTTPException(403, "The full reset is switched off in production. Only marked test data can be removed here.")
    if body.confirm.strip() != PHRASES[body.mode]:
        raise HTTPException(422, f'Type "{PHRASES[body.mode]}" to confirm')
    r = await asyncio.to_thread(_cleanup, user, True, body.mode)
    logger.warning("Production cleanup (%s) by %s deleted %d: %s; remaining %s", body.mode, user.email, r["total"], r["counts"], r["remaining"])
    return r

SAMPLE_REQUEST = AuditRequest(
    email="sample@fieldwork.example",
    company_name="Halden & Sons Plumbing",
    industry="Residential plumbing and boiler servicing, 3 vans, mostly repeat customers and landlord contracts",
    team_size=9,
    hourly_cost=34,
    tools=["QuickBooks", "Gmail", "Google Sheets", "Google Calendar"],
    tasks={
        "leads": TaskInput(volume=35, minutes=12),
        "invoices": TaskInput(volume=60, minutes=9),
        "support_emails": TaskInput(volume=80, minutes=6),
        "scheduling": TaskInput(volume=45, minutes=8),
        "data_entry": TaskInput(volume=120, minutes=4),
        "reporting": TaskInput(volume=2, minutes=90),
    },
    model="Claude Sonnet 5.5",
)


SAMPLE_VERSION = 5


async def seed_sample_report():
    """Additive: a new sample is written when the audit prompt changes; older samples are kept, the newest is shown."""
    try:
        doc = await db.reports.find_one({"sample": True, "sample_version": SAMPLE_VERSION}, {"_id": 1})
        if not doc:
            report = await generate_report(SAMPLE_REQUEST, sample=True)
            for _ in range(2):
                if "our team" not in report.model_dump_json().lower():
                    break
                report = await generate_report(SAMPLE_REQUEST, sample=True)
            await db.reports.insert_one({**report.to_mongo(), "sample_version": SAMPLE_VERSION})
            logger.info("Seeded sample report %s", report.id)
            doc = {"_id": report.id}
        if not IS_PROD:
            await link_demo_audit(doc["_id"])
    except Exception as e:
        logger.error("Sample report seed failed: %s", e)


@app.on_event("startup")
async def on_startup():
    await ensure_lead_indexes()
    asyncio.create_task(_backfill_leads())
    await db.leads.create_index("created_at")
    await db.leads.create_index("attempt_id", sparse=True)
    await db.leads.create_index("email")
    await db.reports.create_index("sample")
    for coll in ("projects", "automations", "savings", "invoices", "messages", "requests"):
        await db[coll].create_index("client_id")
    await ensure_auth_indexes()
    await ensure_reset_indexes()
    await ensure_chatbot_indexes()
    await ensure_tools_indexes()
    await ensure_sequence_indexes()
    await ensure_trial_indexes()
    await ensure_quote_indexes()
    await ensure_invoice_indexes()
    await ensure_onboarding_indexes()
    await ensure_appt_indexes()
    await ensure_booking_indexes()
    await ensure_google_indexes()
    await ensure_crm_indexes()
    await ensure_connect_indexes()
    await db.payments.create_index([("livemode", 1), ("kind", 1), ("created", 1)])
    await ensure_ops_indexes()
    await ensure_triage_indexes()
    await ensure_compose_indexes()
    await ensure_deck_indexes()
    await ensure_setup_indexes()
    await ensure_smtp_indexes()
    await init_storage()
    await ensure_safety_indexes()
    await ensure_kpi_indexes()
    await record_deploy(BUILD)
    await run_seeds()
    scheduler.extra.append(invoice_tick)
    scheduler.extra.append(appt_tick)
    scheduler.start()
    asyncio.create_task(appt_sync_loop())
    asyncio.create_task(ops_loop())
    asyncio.create_task(triage_loop())
    asyncio.create_task(chatbot_loop())
    asyncio.create_task(imap_loop())
    asyncio.create_task(trial_loop())
    asyncio.create_task(quote_loop())
    asyncio.create_task(onb_loop())
    asyncio.create_task(seed_sample_report())
    asyncio.create_task(stripe_bootstrap())
    asyncio.create_task(pricing_loop())


@app.on_event("shutdown")
async def shutdown_db_client():
    await scheduler.stop()
    client.close()
