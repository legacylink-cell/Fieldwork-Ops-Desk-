"""Unified admin Leads: every touchpoint from every entry point, deduped by email."""
import csv
import hashlib
import hmac
import io
import json
import logging
import os
import re
import uuid
from datetime import datetime, timezone, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field

from core import db, now_iso, EMAIL_RE, client_ip
from auth import require_admin
from tool_catalog import BUILT, free_access, paid_by_client, trial_running

logger = logging.getLogger("fieldwork")

SOURCES = {"signup": "Sign-up", "audit": "Audit", "audit_started": "Audit started", "demo": "Try it demo",
           "contact": "Contact form", "booking": "Booked call"}
STATUSES = ("New", "Contacted", "Qualified", "Won", "Lost")
BID = re.compile(r"^[A-Za-z0-9_-]{8,64}$")
ATTEMPTS_PER_HOUR = 60

admin = APIRouter(prefix="/api/admin/leads", dependencies=[Depends(require_admin)])
public = APIRouter(prefix="/api")


def browser_id(request: Optional[Request]) -> Optional[str]:
    b = (request.headers.get("x-fw-browser") or "").strip() if request else ""
    return b if BID.match(b) else None


def _iso(v) -> Optional[str]:
    return v.astimezone(timezone.utc).isoformat() if isinstance(v, datetime) else v


async def record(source: str, *, email: Optional[str] = None, request: Optional[Request] = None, key: Optional[str] = None,
                 at: Optional[str] = None, url: Optional[str] = None, name: Optional[str] = None, company: Optional[str] = None,
                 detail: Optional[dict] = None) -> None:
    """Save a touchpoint. Never raises: a lead-capture problem must not break the visitor's flow."""
    try:
        email = (email or "").strip().lower() or None
        bid = browser_id(request)
        fields = {"source": source, "email": email, "browser_id": bid, "url": (url or "").strip()[:500] or None,
                  "name": (name or "").strip()[:120] or None, "company": (company or "").strip()[:160] or None,
                  "detail": detail or None, "ip": client_ip(request) if request else None}
        fields = {k: v for k, v in fields.items() if v is not None}
        first = {"_id": uuid.uuid4().hex, "at": at or now_iso()}
        if key:
            # Merge detail keys so later saves of the same attempt add to it instead of replacing it.
            d = fields.pop("detail", None) or {}
            fields |= {f"detail.{k}": v for k, v in d.items() if v not in (None, "", {})}
            await db.touchpoints.update_one({"key": key}, {"$set": fields, "$setOnInsert": first}, upsert=True)
        else:
            await db.touchpoints.insert_one(first | fields)
        if email and bid:
            await db.touchpoints.update_many({"browser_id": bid, "email": None}, {"$set": {"email": email, "linked_at": now_iso()}})
    except Exception:
        logger.exception("Couldn't save %s touchpoint", source)


# ---------- public capture ----------
class AttemptIn(BaseModel):
    attempt_id: str = Field(min_length=8, max_length=64)
    website_url: Optional[str] = Field(default=None, max_length=500)
    company_name: Optional[str] = Field(default=None, max_length=160)
    name: Optional[str] = Field(default=None, max_length=120)
    email: Optional[str] = Field(default=None, max_length=200)
    model: Optional[str] = Field(default=None, max_length=60)
    step: Optional[str] = Field(default=None, max_length=40)
    answers: dict = Field(default_factory=dict)


@public.post("/audit/attempt", status_code=202)
async def audit_attempt(body: AttemptIn, request: Request):
    ip = client_ip(request)
    since = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
    if await db.touchpoints.count_documents({"ip": ip, "source": "audit_started", "at": {"$gte": since}}) >= ATTEMPTS_PER_HOUR:
        return {"saved": False}
    email = body.email if body.email and EMAIL_RE.match(body.email.strip()) else None
    answers = body.answers if len(json.dumps(body.answers, default=str)) <= 8000 else {}
    await record("audit_started", email=email, request=request, key=f"audit_started:{body.attempt_id}", url=body.website_url,
                 name=body.name, company=body.company_name, detail={"answers": answers, "model": body.model, "step": body.step})
    return {"saved": True}


def _secret() -> Optional[str]:
    v = (os.environ.get("CALCOM_WEBHOOK_SECRET") or "").strip()
    return None if not v or v.lower() == "unset" else v


@public.post("/leads/calcom")
async def calcom_webhook(request: Request):
    raw = await request.body()
    secret = _secret()
    if secret:
        sig = request.headers.get("x-cal-signature-256", "")
        if not hmac.compare_digest(sig, hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()):
            raise HTTPException(401, "Signature doesn't match")
    try:
        data = json.loads(raw or b"{}")
    except ValueError:
        raise HTTPException(400, "Expected JSON")
    event, p = data.get("triggerEvent"), data.get("payload") or {}
    if event not in ("BOOKING_CREATED", "BOOKING_RESCHEDULED"):
        return {"ok": True, "ignored": event}
    for a in p.get("attendees") or []:
        if a.get("email") and EMAIL_RE.match(a["email"].strip()):
            await record("booking", email=a["email"], key=f"booking:{p.get('uid') or p.get('bookingId') or p.get('startTime') or uuid.uuid4().hex}:{a['email'].lower()}",
                         name=a.get("name"), detail={"title": p.get("title"), "start": p.get("startTime"), "event": event,
                                                     "verified": bool(secret)})
    return {"ok": True}


# ---------- backfill ----------
async def _seed(key: str, doc: dict):
    doc = {k: v for k, v in doc.items() if v not in (None, "")}
    await db.touchpoints.update_one({"key": key}, {"$setOnInsert": {"_id": uuid.uuid4().hex, "key": key} | doc}, upsert=True)


async def backfill() -> int:
    """Copy everything captured before Phase 16 into touchpoints. Idempotent: existing keys are never overwritten."""
    n = 0
    async for u in db.users.find({"role": "client"}, {"email": 1, "name": 1, "company": 1, "created_at": 1}):
        await _seed(f"signup:{u['_id']}", {"source": "signup", "email": u["email"].lower(), "name": u.get("name"), "company": u.get("company"),
                                         "at": _iso(u.get("created_at")), "detail": {"backfilled": True}})
        n += 1
    async for lead in db.leads.find({}):
        base = {"email": (lead.get("email") or "").lower() or None, "name": lead.get("name"), "company": lead.get("company"), "at": _iso(lead.get("created_at"))}
        if lead.get("source") == "contact":
            await _seed(f"contact:{lead['_id']}", base | {"source": "contact", "detail": {"message": (lead.get("message") or "")[:1000], "phone": lead.get("phone")}})
        else:
            rid = lead.get("report_id")
            rep = await db.reports.find_one({"_id": rid}, {"website": 1, "created_at": 1}) if rid else None
            url = ((rep or {}).get("website") or {}).get("url")
            await _seed(f"audit_started:{lead.get('attempt_id') or lead['_id']}", base | {"source": "audit_started", "url": url})
            if rid:
                await _seed(f"audit:{rid}", base | {"source": "audit", "url": url, "at": _iso((rep or {}).get("created_at")) or base["at"],
                                                    "detail": {"report_id": rid}})
        n += 1
    async for d in db.demo_runs.find({}):
        await _seed(f"demo:{d['_id']}", {"source": "demo", "url": d.get("url"), "at": _iso(d.get("at")), "ip": d.get("ip")})
        n += 1
    return n


async def ensure_indexes():
    await db.touchpoints.create_index("key", unique=True, partialFilterExpression={"key": {"$type": "string"}})
    await db.touchpoints.create_index([("email", 1), ("at", -1)])
    await db.touchpoints.create_index("browser_id")
    await db.touchpoints.create_index("at")


# ---------- admin view ----------
def account_status(u: Optional[dict]) -> str:
    if not u:
        return "No account"
    if u.get("role") != "client":
        return "Team"
    slugs = [t["slug"] for t in BUILT]
    if any(paid_by_client(u, s) for s in slugs):
        return "Paying"
    if any(free_access(u, s) for s in slugs):
        return "Free access"
    if trial_running(u):
        return "Trial"
    if u.get("trial"):
        return "Trial ended"
    return "Not verified" if u.get("email_verified") is False else "Account"


async def people(q: str = "", source: str = "", status: str = "") -> list:
    rows = {}
    async for t in db.touchpoints.find({"email": {"$ne": None}}, {"ip": 0}).sort("at", 1):
        r = rows.setdefault(t["email"], {"email": t["email"], "name": None, "company": None, "website": None, "sources": [],
                                         "first_seen": t.get("at"), "last_activity": t.get("at"), "touchpoints": 0})
        for f, k in (("name", "name"), ("company", "company"), ("website", "url")):
            r[f] = t.get(k) or r[f]
        if t["source"] not in r["sources"]:
            r["sources"].append(t["source"])
        r["last_activity"] = max(r["last_activity"] or "", t.get("at") or "")
        r["touchpoints"] += 1
    emails = list(rows)
    users = {u["email"].lower(): u async for u in db.users.find({"email": {"$in": emails}})}
    meta = {m["_id"]: m async for m in db.lead_meta.find({"_id": {"$in": emails}})}
    out = []
    for e, r in rows.items():
        m = meta.get(e) or {}
        r |= {"account": account_status(users.get(e)), "status": m.get("status") or "New", "notes": m.get("notes") or "",
              "source_labels": [SOURCES.get(s, s) for s in r["sources"]]}
        hay = " ".join(str(r.get(k) or "") for k in ("email", "name", "company", "website")).lower()
        if (q and q.lower() not in hay) or (source and source not in r["sources"]) or (status and r["status"] != status):
            continue
        out.append(r)
    return sorted(out, key=lambda r: r["last_activity"] or "", reverse=True)


@admin.get("")
async def list_people(q: str = Query("", max_length=200), source: str = Query("", max_length=20), status: str = Query("", max_length=20)):
    base = os.environ["PUBLIC_BASE_URL"].rstrip("/")
    return {"people": await people(q, source, status), "sources": SOURCES, "statuses": list(STATUSES),
            "webhook_url": f"{base}/api/leads/calcom", "webhook_secret_set": bool(_secret())}


@admin.get("/anonymous")
async def anonymous(limit: int = Query(300, ge=1, le=1000)):
    docs = await db.touchpoints.find({"email": None}, {"ip": 0, "key": 0}).sort("at", -1).to_list(limit)
    return [d | {"id": d.pop("_id"), "source_label": SOURCES.get(d["source"], d["source"])} for d in docs]


@admin.get("/export.csv")
async def export(q: str = Query("", max_length=200), source: str = Query("", max_length=20), status: str = Query("", max_length=20)):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Email", "Name", "Company", "Website", "Sources", "Account", "Status", "First seen", "Last activity", "Notes"])
    for r in await people(q, source, status):
        w.writerow([r["email"], r["name"] or "", r["company"] or "", r["website"] or "", "; ".join(r["source_labels"]), r["account"],
                    r["status"], r["first_seen"] or "", r["last_activity"] or "", r["notes"]])
    return Response(buf.getvalue(), media_type="text/csv", headers={"Content-Disposition": 'attachment; filename="fieldwork-leads.csv"'})


@admin.get("/person/{email}")
async def timeline(email: str):
    e = email.strip().lower()
    docs = await db.touchpoints.find({"email": e}, {"ip": 0, "key": 0}).sort("at", -1).to_list(500)
    if not docs:
        raise HTTPException(404, "Lead not found")
    return [d | {"id": d.pop("_id"), "source_label": SOURCES.get(d["source"], d["source"])} for d in docs]


class MetaIn(BaseModel):
    status: str = Field(default="New", max_length=20)
    notes: str = Field(default="", max_length=5000)


@admin.put("/person/{email}")
async def set_meta(email: str, body: MetaIn):
    e = email.strip().lower()
    if body.status not in STATUSES:
        raise HTTPException(422, "Pick New, Contacted, Qualified, Won or Lost")
    if not await db.touchpoints.find_one({"email": e}, {"_id": 1}):
        raise HTTPException(404, "Lead not found")
    await db.lead_meta.update_one({"_id": e}, {"$set": {"status": body.status, "notes": body.notes.strip(), "updated_at": now_iso()}}, upsert=True)
    return {"email": e, "status": body.status, "notes": body.notes.strip()}
