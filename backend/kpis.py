"""Admin KPI dashboard. Server-side aggregates from stored records, cached up to 5 minutes.
Production counts live data only; admin, team, disabled and test accounts are left out."""
import csv
import io
import re
import time
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field

from auth import require_admin
from core import db, IS_PROD, env
from events import TZ, day_key
from inbound import inbound_status
from leads import SOURCES
from sales import mrr_for
from tool_catalog import BUILT, in_trial, free_access, entitlement

router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(require_admin)])
public = APIRouter(prefix="/api", tags=["public"])

PERIODS = {"7d": "Last 7 days", "30d": "Last 30 days", "90d": "Last 90 days", "month": "This month", "all": "All time"}
PREV = {"7d": "previous 7 days", "30d": "previous 30 days", "90d": "previous 90 days", "month": "same days last month"}
CACHE_SECONDS = 300
_cache: dict = {}
ACTIONS = {
    "website-chatbot": ("conversations", "created_at", {}, "chats"),
    "email-reply-drafter": ("tool_history", "created_at", {"tool": "email"}, "drafts"),
    "review-replies": ("tool_history", "created_at", {"tool": "review"}, "review replies"),
    "lead-follow-up": ("email_log", "at", {"kind": "sequence"}, "follow-up emails sent"),
    "quote-generator": ("quotes", "sent_at", {}, "quotes sent"),
    "client-onboarding-docs": ("onboarding_sends", "sent_at", {}, "onboarding packs sent"),
    "invoice-chaser": ("inv_sends", "sent_at", {"status": "Sent"}, "invoice chasers sent"),
    "appointment-reminders": ("appt_sends", "sent_at", {"status": "Sent"}, "reminders sent"),
    "crm-data-entry": ("crm_records", "created_at", {}, "CRM records"),
    "weekly-ops-report": ("ops_reports", "sent_at", {"preview": False, "status": "Sent"}, "reports sent"),
    "support-triage": ("triage_msgs", "created_at", {"processed": True}, "support messages triaged"),
}


# ---------- time windows ----------
def ts(v) -> Optional[datetime]:
    if isinstance(v, datetime):
        return v if v.tzinfo else v.replace(tzinfo=timezone.utc)
    if isinstance(v, str) and v:
        try:
            d = datetime.fromisoformat(v.replace("Z", "+00:00"))
        except ValueError:
            return None
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    return None


class Window:
    def __init__(self, period: str, now: datetime):
        self.period, self.now = period, now
        local = now.astimezone(TZ)
        self.start = self.pstart = self.pend = None
        self.unit = "month"
        if period != "all":
            if period == "month":
                s = local.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
            else:
                s = (local - timedelta(days=int(period[:-1]) - 1)).replace(hour=0, minute=0, second=0, microsecond=0)
            self.start = s.astimezone(timezone.utc)
            self.pstart, self.pend = self.start - (now - self.start), self.start
            self.unit = "week" if period == "90d" else "day"

    @property
    def lo(self):
        return self.pstart or self.start

    def cur(self, t):
        return self.start is None or t >= self.start

    def prev(self, t):
        return self.pstart is not None and self.pstart <= t < self.pend

    def key(self, t: datetime) -> str:
        loc = t.astimezone(TZ)
        if self.unit == "day":
            return loc.strftime("%Y-%m-%d")
        if self.unit == "week":
            return (loc - timedelta(days=loc.weekday())).strftime("%Y-%m-%d")
        return loc.strftime("%Y-%m")

    def labels(self, first: Optional[datetime]) -> list:
        lo = self.start or first or self.now
        out, cur = [], lo
        while cur <= self.now:
            k = self.key(cur)
            if not out or out[-1] != k:
                out.append(k)
            cur += timedelta(days=1)
        k = self.key(self.now)
        return out if out and out[-1] == k else out + [k]


def rng(field: str, w: Window) -> dict:
    if w.lo is None:
        return {field: {"$exists": True, "$ne": None}}
    hi = w.now + timedelta(seconds=1)
    return {"$or": [{field: {"$gte": w.lo.isoformat(), "$lt": hi.isoformat()}}, {field: {"$gte": w.lo, "$lt": hi}}]}


def _get(d: dict, path: str):
    for p in path.split("."):
        d = d.get(p) if isinstance(d, dict) else None
    return d


async def events(coll: str, field: str, q: dict, w: Window, val: str = None) -> list:
    proj = {field: 1, **({val: 1} if val else {})}
    out = []
    async for d in db[coll].find({"$and": [q, rng(field, w)]}, proj):
        t = ts(_get(d, field))
        if t:
            out.append((t, (_get(d, val) or 0) if val else 1))
    return out


# ---------- formatting (server-side so the page and the CSV always agree) ----------
def show(v, fmt: str) -> str:
    if v is None:
        return "n/a"
    if fmt == "usd":
        return f"${v / 100:,.0f}"
    if fmt == "pct":
        return f"{v:.1f}%"
    if fmt == "min":
        return f"{v:,.0f} min"
    return f"{v:,.0f}"


def change(v, p, fmt: str, period: str) -> Optional[str]:
    if p is None or v is None or period == "all":
        return None
    vs = f"vs {PREV[period]}"
    if fmt == "pct":
        return f"{v - p:+.1f} pts {vs}"
    if p == 0:
        return f"No change {vs}" if v == 0 else f"New, none in the {PREV[period]}"
    return f"{(v - p) / p * 100:+.0f}% {vs}"


def M(key, label, help_, w: Window, value, prev=None, fmt="int", trend=None, alert=None, now_only=False) -> dict:
    return {"key": key, "label": label, "help": help_, "fmt": fmt, "value": value, "prev": None if now_only else prev,
            "display": show(value, fmt), "prev_display": None if now_only or prev is None else show(prev, fmt),
            "change": "Current value" if now_only else change(value, prev, fmt, w.period), "trend": trend, "alert": alert}


def from_events(key, label, help_, evs: list, w: Window, fmt="int", alert_fn=None) -> dict:
    cur = sum(v for t, v in evs if w.cur(t))
    prev = sum(v for t, v in evs if w.prev(t)) if w.pstart else None
    first = min((t for t, _ in evs), default=None)
    b = {k: 0 for k in w.labels(first)}
    for t, v in evs:
        if w.cur(t):
            k = w.key(t)
            if k in b:
                b[k] += v
    m = M(key, label, help_, w, cur, prev, fmt, [[k, v] for k, v in b.items()])
    if alert_fn:
        m["alert"] = alert_fn(cur)
    return m


def rate(key, label, help_, num: dict, den: dict, w: Window) -> dict:
    v = num["value"] / den["value"] * 100 if den["value"] else None
    p = num["prev"] / den["prev"] * 100 if den.get("prev") else None
    return M(key, label, help_, w, v, p, "pct")


# ---------- who counts ----------
async def excluded() -> tuple:
    owner = (env("OWNER_ADMIN_EMAIL") or "").lower()
    own_domain = owner.split("@")[-1] if "@" in owner else "fieldworkopsdesk.com"
    ors = [{"role": "admin"}, {"disabled_at": {"$exists": True}}, {"is_test": True},
           {"email": {"$regex": f"@{re.escape(own_domain)}$", "$options": "i"}}]
    if IS_PROD:
        ors.append({"created_env": {"$exists": True, "$ne": "production"}})
    ids, emails = [], []
    async for u in db.users.find({"$or": ors}, {"email": 1}):
        ids.append(u["_id"])
        emails.append(u["email"])
    return ids, emails, own_domain


# ---------- sections ----------
async def growth(w, ids, emails, dom) -> tuple:
    tq = {"email": {"$nin": emails, "$not": re.compile(f"@{re.escape(dom)}$", re.I)}}
    visits = []
    async for d in db.visits_daily.find({}):
        t = datetime.strptime(d["_id"], "%Y-%m-%d").replace(tzinfo=TZ)
        if w.lo is None or t >= w.lo.astimezone(TZ).replace(hour=0, minute=0, second=0, microsecond=0):
            visits.append((t, d.get("n", 0)))
    first = []
    async for g in db.touchpoints.aggregate([{"$match": tq | {"email": {"$ne": None, "$nin": emails}}},
                                             {"$group": {"_id": "$email", "at": {"$min": "$at"}}}]):
        if g["_id"] and not g["_id"].endswith("@" + dom) and (t := ts(g["at"])) and (w.lo is None or t >= w.lo):
            first.append((t, 1))
    tp = [d async for d in db.touchpoints.find({"$and": [tq, rng("at", w)]}, {"source": 1, "at": 1})]
    by = lambda s: [(ts(d["at"]), 1) for d in tp if d.get("source") == s and ts(d.get("at"))]  # noqa: E731
    uq = {"role": "client", "_id": {"$nin": ids}}
    m = {
        "visits": from_events("visits", "Site visits", "Public page loads counted on our own server. No cookies, no personal data, bots and signed-in users left out.", visits, w),
        "leads": from_events("leads", "New leads", "People who gave us their email for the first time in this period, from any form, audit, demo, booking or sign-up.", first, w),
        "audits_started": from_events("audits_started", "Audits started", "Free audits someone began filling in, finished or not.", by("audit_started"), w),
        "audits_completed": from_events("audits_completed", "Audits completed", "Audit reports actually generated. The sample report is left out.",
                                        await events("reports", "created_at", {"sample": {"$ne": True}}, w), w),
        "demo_runs": from_events("demo_runs", "Try it demo runs", "Times a visitor built the live chatbot demo on the Try it page.", by("demo"), w),
        "signups": from_events("signups", "Sign-ups", "New client accounts created.", await events("users", "created_at", uq, w), w),
        "verified": from_events("verified", "Verified sign-ups", "New client accounts that confirmed their email address.",
                                await events("users", "created_at", uq | {"email_verified": True}, w), w),
        "booked": from_events("booked", "Booked calls", "Discovery calls booked through the booking page.", by("booking"), w),
    }
    m["completion"] = rate("completion", "Audit completion rate", "Of the audits started, the share that produced a report.", m["audits_completed"], m["audits_started"], w)
    order = ["visits", "leads", "audits_started", "audits_completed", "completion", "demo_runs", "signups", "verified", "booked"]
    sources = [from_events(f"source_{s}", label, f"Lead activity from {label.lower()} in this period. One person can appear in more than one source.", by(s), w)
               for s, label in SOURCES.items()]
    return [m[k] for k in order], sources, m


async def first_sales(w, ids) -> list:
    out = []
    async for g in db.payments.aggregate([{"$match": {"kind": "sale", "livemode": IS_PROD, "client_id": {"$nin": ids}}},
                                          {"$group": {"_id": "$client_id", "at": {"$min": "$created"}}}]):
        if (t := ts(g["at"])) and (w.lo is None or t >= w.lo):
            out.append((t, 1))
    return out


async def sales(w, ids, clients) -> list:
    base = {"livemode": IS_PROD, "currency": "usd", "client_id": {"$nin": ids}}
    money = await events("payments", "created", base | {"kind": "payment"}, w, "amount")
    refunds = await events("payments", "created", base | {"kind": "refund"}, w, "amount")
    cancels = await events("payments", "created", base | {"kind": "cancel"}, w, "amount")
    new_paying = from_events("new_paying", "New paying clients", "Clients who made their first payment in this period.", await first_sales(w, ids), w)
    mrr = sum(mrr_for(d, IS_PROD) for d in clients)
    paying_now = sum(1 for d in clients if mrr_for(d, IS_PROD))
    lost = sum(v for t, v in cancels if w.cur(t))
    ended = {"value": 0, "prev": 0}
    conv = {"value": 0, "prev": 0}
    sold = set(await db.payments.distinct("client_id", {"kind": "sale", "livemode": IS_PROD}))
    for d in clients:
        t = ts((d.get("trial") or {}).get("ends_at"))
        if not t or t > w.now:
            continue
        for k, ok in (("value", w.cur(t)), ("prev", w.prev(t))):
            if ok:
                ended[k] += 1
                conv[k] += d["_id"] in sold
    if not w.pstart:
        ended["prev"] = conv["prev"] = None
    return [
        new_paying,
        rate("trial_to_paid", "Trial to paid", "Of the free trials that ended in this period, the share whose account has paid for a tool.", conv, ended, w),
        from_events("revenue", "Revenue collected", "Money received in this period, minus refunds. Same rules as the Sales strip.",
                    money + [(t, -v) for t, v in refunds], w, "usd"),
        M("mrr", "Monthly recurring revenue", "What renewing paid tools bring in each month right now, after the bundle discount. Trials and free access are left out.", w, mrr, fmt="usd", now_only=True),
        M("arpc", "Average monthly revenue per paying client", "Monthly recurring revenue divided by the number of clients paying right now.", w,
          round(mrr / paying_now) if paying_now else None, fmt="usd", now_only=True),
        from_events("cancellations", "Cancellations", "Paid tool subscriptions that ended in this period.", [(t, 1) for t, _ in cancels], w),
        M("churn", "Churn of MRR", "Monthly revenue lost to cancellations in this period, as a share of today's MRR plus what was lost.", w,
          lost / (mrr + lost) * 100 if (mrr + lost) else None, fmt="pct", now_only=True),
        from_events("refunds", "Refunds", "Money refunded in this period.", refunds, w, "usd"),
        from_events("failed_payments", "Failed payments", "Renewal or first payments that a card declined in this period.",
                    await events("payments", "created", base | {"kind": "failed"}, w), w),
    ]


async def tools(w, ids, clients) -> list:
    cap_docs = [d async for d in db.kpi_events.find({"$and": [{"kind": "cap_hit", "client_id": {"$nin": ids}}, rng("at", w)]}, {"slug": 1, "at": 1})]
    rows = []
    for t in BUILT:
        s = t["slug"]
        coll, field, q, unit = ACTIONS[s]
        act = from_events(f"actions_{s}", unit, f"How many {unit} {t['name']} handled in this period.", await events(coll, field, q | {"client_id": {"$nin": ids}}, w), w)
        hits = [(ts(d["at"]), 1) for d in cap_docs if d.get("slug") == s and ts(d.get("at"))]
        rows.append({"slug": s, "name": t["name"],
                     "trial": sum(1 for d in clients if in_trial(d, s)),
                     "paying": sum(1 for d in clients if entitlement(d, s).get("source") == "stripe" and entitlement(d, s).get("status") in ("active", "canceling") and not in_trial(d, s)),
                     "free": sum(1 for d in clients if free_access(d, s)),
                     "actions": act, "unit": unit, "cap_hits": sum(1 for x, _ in hits if w.cur(x))})
    return rows


async def health(w, ids) -> list:
    mail = [(datetime.strptime(d["_id"], "%Y-%m-%d").replace(tzinfo=TZ), d) async for d in db.mail_stats.find({})]
    sent = from_events("emails_sent", "Emails sent", "Emails our mailer handed over successfully in this period.", [(t, d.get("sent", 0)) for t, d in mail], w)
    failed = from_events("emails_failed", "Failed sends", "Emails the mailer could not send and did not retry. Counted since the KPI page was added.", [(t, d.get("failed", 0)) for t, d in mail], w)
    total = sent["value"] + failed["value"]
    if total and failed["value"] / total > 0.05:
        failed["alert"] = {"text": f"{failed['value'] / total * 100:.0f}% of sends failed. Check the email card for the last error.", "href": "/admin#email"}
    inb = await inbound_status()
    routes = {}
    async for d in db.inbound_seen.find({"$and": [{"status": "done"}, rng("at", w)]}, {"route": 1, "at": 1}):
        if t := ts(d.get("at")):
            routes.setdefault(d.get("route") or "other", []).append((t, 1))
    route_m = [from_events(f"inbound_{r}", f"Inbound: {label}", f"Forwarded emails the inbox reader filed as {label.lower()} in this period.", routes.get(r, []), w)
               for r, label in (("support", "Support"), ("leads", "Leads"), ("drafts", "Drafts"), ("reviews", "Reviews"))]
    from unmatched import open_count
    n = await open_count()
    route_m.append(M("inbound_unmatched", "Inbound: Unmatched", "Forwarded emails sent to a support+, leads+, drafts+ or reviews+ address whose tag is unknown or revoked, "
                     "and not yet assigned or dismissed. Plain mail to hello@ is not counted.", w, n, now_only=True,
                     alert={"text": f"{n} forwarded email{'s' if n != 1 else ''} need{'' if n != 1 else 's'} review.", "href": "/admin#unmatched"} if n else None))
    last = ts(inb.get("last_poll"))
    mins = (w.now - last).total_seconds() / 60 if last else None
    inbox = M("inbox", "Last inbox check", "Minutes since the inbox reader last checked hello@ for forwarded mail. It should check every 2 minutes.", w, mins, fmt="min", now_only=True)
    if not inb.get("configured"):
        inbox["alert"] = {"text": "Inbox reading isn't set up, so forwarded mail is not being picked up.", "href": "/admin#email"}
        inbox["display"] = "Not set up"
    elif mins is None or mins > 15:
        inbox["alert"] = {"text": "The inbox hasn't been checked in over 15 minutes. Use Check inbox now and look at the last error.", "href": "/admin#email"}
    checkout = await events("kpi_events", "at", {"kind": "checkout_error"}, w) + \
        await events("payment_transactions", "updated_at", {"status": "failed", "user_id": {"$nin": ids}}, w)
    co = from_events("checkout_failures", "Checkout failures", "Times Get started could not open Stripe checkout, or a checkout payment failed.", checkout, w,
                     alert_fn=lambda v: {"text": f"{v} checkout(s) failed. Run the checkout check on the Stripe card.", "href": "/admin#stripe"} if v else None)
    backlog = await db.seq_sends.count_documents({"status": "Scheduled", "due_at": {"$lte": w.now}, "client_id": {"$nin": ids}})
    waiting = await db.triage_msgs.count_documents({"status": "Open", "client_id": {"$nin": ids}})
    rc = await db.google_calendar.count_documents({"status": "reconnect", "_id": {"$nin": ids}})
    gcal = M("google_reconnect", "Google Calendar needs reconnecting", "Clients whose Google Calendar connection stopped refreshing. Their existing reminders still send; "
             "new events stop syncing until they reconnect. Each gets one email and at most one reminder.", w, rc, now_only=True,
             alert={"text": f"{rc} client{'s' if rc != 1 else ''} need{'' if rc != 1 else 's'} to reconnect Google Calendar.", "href": "/admin#admin-clients"} if rc else None)
    return [sent, failed,
            from_events("bounces", "Bounces", "Emails that came back undeliverable in this period. Counted since the KPI page was added.", await events("kpi_events", "at", {"kind": "bounce"}, w), w),
            *route_m, inbox, co,
            from_events("ai_failures", "AI generation failures", "Times a draft, reply or chat answer could not be written by the AI model. Counted since the KPI page was added.",
                        await events("kpi_events", "at", {"kind": "ai_fail"}, w), w),
            M("followup_backlog", "Follow-up queue backlog", "Follow-up emails that are due now but not sent yet.", w, backlog, now_only=True),
            M("support_waiting", "Support messages awaiting reply", "Triaged support emails still open across all clients.", w, waiting, now_only=True), gcal]


def funnel(g: dict, new_paying: dict, trials: dict) -> list:
    steps = [("Visits", g["visits"]), ("Leads", g["leads"]), ("Sign-ups", g["signups"]), ("Trials started", trials), ("Paid clients", new_paying)]
    out = []
    for i, (label, m) in enumerate(steps):
        prev = steps[i - 1][1]["value"] if i else None
        conv = None if i == 0 else (f"{m['value'] / prev * 100:.1f}%" if prev else "n/a")
        out.append({"label": label, "value": m["value"], "display": m["display"], "change": m["change"], "conversion": conv})
    return out


async def build(period: str) -> dict:
    w = Window(period, datetime.now(timezone.utc))
    ids, emails, dom = await excluded()
    clients = [d async for d in db.users.find({"role": "client", "_id": {"$nin": ids}}, {"tools": 1, "trial": 1, "free_access": 1, "created_at": 1})]
    g_list, sources, g = await growth(w, ids, emails, dom)
    trials = from_events("trials", "Trials started", "Free trials that began in this period.",
                         await events("users", "trial.started_at", {"role": "client", "_id": {"$nin": ids}}, w), w)
    s = await sales(w, ids, clients)
    h = await health(w, ids)
    sections = {"growth": g_list, "lead_sources": sources, "funnel": funnel(g, s[0], trials), "sales": s, "tools": await tools(w, ids, clients), "health": h}
    alerts = [m for m in h if m.get("alert")]
    return {"period": period, "label": PERIODS[period], "compare": PREV.get(period), "unit": w.unit,
            "start": w.start.isoformat() if w.start else None, "end": w.now.isoformat(), "prev_start": w.pstart.isoformat() if w.pstart else None,
            "updated_at": w.now.isoformat(), "preview": not IS_PROD, "excluded_accounts": len(ids), "alerts": len(alerts), "sections": sections}


async def cached(period: str, fresh: bool = False) -> dict:
    hit = _cache.get(period)
    if hit and not fresh and time.monotonic() - hit[0] < CACHE_SECONDS:
        return hit[1]
    data = await build(period)
    _cache[period] = (time.monotonic(), data)
    return data


PeriodQ = Query("30d", pattern="^(7d|30d|90d|month|all)$")


@router.get("/kpis")
async def get_kpis(period: str = PeriodQ, refresh: bool = False):
    return await cached(period, refresh)


@router.get("/kpis.csv")
async def kpis_csv(period: str = PeriodQ):
    d = await cached(period)
    buf = io.StringIO()
    wr = csv.writer(buf)
    wr.writerow(["Period", d["label"], "Updated", d["updated_at"], "Preview data" if d["preview"] else "Live data"])
    wr.writerow(["Section", "Metric", "Value", "Previous", "Change"])
    for sec, title in (("growth", "Growth"), ("lead_sources", "Lead sources"), ("sales", "Sales"), ("health", "Operations health")):
        for m in d["sections"][sec]:
            wr.writerow([title, m["label"], m["display"], m["prev_display"] or "", m["change"] or ""])
    for f in d["sections"]["funnel"]:
        wr.writerow(["Funnel", f["label"], f["display"], "", f"conversion {f['conversion']}" if f["conversion"] else ""])
    wr.writerow([])
    wr.writerow(["Tool", "On trial", "Paying", "Free access", "Actions", "Action type", "Actions previous", "Trial cap hits"])
    for t in d["sections"]["tools"]:
        wr.writerow([t["name"], t["trial"], t["paying"], t["free"], t["actions"]["display"], t["unit"], t["actions"]["prev_display"] or "", t["cap_hits"]])
    name = f"fieldwork-kpis-{period}-{day_key()}.csv"
    return Response(buf.getvalue(), media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="{name}"'})


# ---------- public, cookie-less visit counter ----------
BOT = re.compile(r"bot|crawl|spider|slurp|preview|headless|lighthouse|python|curl|wget|httpclient|scan|monitor|facebookexternalhit|embedly|"
                 r"whatsapp|telegram|discord|skype|axios|node-fetch|go-http|java/|okhttp|phantom|selenium|puppeteer|playwright", re.I)
PATH = re.compile(r"^/[a-z0-9-]{0,60}$")
PRIVATE = ("/admin", "/portal", "/login", "/register", "/signup", "/reset-password", "/verify", "/forgot")


class VisitIn(BaseModel):
    path: str = Field(max_length=300)


@public.post("/visit", status_code=204)
async def visit(body: VisitIn, request: Request):
    """Adds one to today's page-load count. Stores only the day, the first path segment and a number."""
    ua = request.headers.get("user-agent") or ""
    signed_in = request.cookies.get("access_token") or request.cookies.get("refresh_token")
    p = "/" + body.path.split("?")[0].split("#")[0].strip("/").lower().split("/")[0]
    if ua and not BOT.search(ua) and not signed_in and PATH.match(p) and not p.startswith(PRIVATE) and "prefetch" not in (request.headers.get("sec-purpose") or ""):
        await db.visits_daily.update_one({"_id": day_key()}, {"$inc": {"n": 1, f"paths.{p}": 1}}, upsert=True)
    return Response(status_code=204)


async def ensure_kpi_indexes():
    await db.kpi_events.create_index([("kind", 1), ("at", 1)])
    await db.touchpoints.create_index([("source", 1), ("at", 1)])
