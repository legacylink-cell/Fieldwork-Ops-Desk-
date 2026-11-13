"""Portal Overview: one card per accessible tool, driven by the same access check the tools use."""
import asyncio
from datetime import datetime, timezone, timedelta

from fastapi import APIRouter, Depends

from core import db
from auth import require_client
from models import User
from tool_catalog import BUILT, entitlement, free_access, in_trial, tool_active, PAID
from ops_report import MINUTES
from report_costs import TASK_TOOL

router = APIRouter(prefix="/api/portal", tags=["portal"])

MINS = {**MINUTES, "triage_emails": 4}
WINDOW_DAYS = 30
PATHS = {"website-chatbot": "/portal/chatbot", "email-reply-drafter": "/portal/tools/email", "review-replies": "/portal/tools/reviews",
         "lead-follow-up": "/portal/tools/follow-ups", "quote-generator": "/portal/quotes", "client-onboarding-docs": "/portal/onboarding",
         "invoice-chaser": "/portal/chaser", "appointment-reminders": "/portal/appointments", "crm-data-entry": "/portal/crm",
         "weekly-ops-report": "/portal/ops-report", "support-triage": "/portal/triage"}


def access_of(doc: dict, slug: str):
    e = entitlement(doc, slug)
    if e.get("status") in PAID:
        return {"kind": "paid", "label": "Ends at period end" if e["status"] == "canceling" else "Paid"}
    if f := free_access(doc, slug):
        return {"kind": "free", "label": f"Free access until {f['until']}" if f.get("until") else "Free access"}
    if in_trial(doc, slug):
        return {"kind": "trial", "label": "Free trial"}
    return None


def n(v, one, many=None):
    return f"{v:,} {one if v == 1 else (many or one + 's')}"


def card(running, step, stats, setup_path=None):
    return {"state": "Running" if running else "Needs setup", "next_step": None if running else step, "stats": stats, "setup_path": setup_path}


async def c(coll, q):
    return await db[coll].count_documents(q)


async def chatbot(cid, r, _):
    bot = await db.bots.find_one({"client_id": cid}, {"site_url": 1, "domains": 1}) or {}
    chats, leads = await asyncio.gather(c("conversations", {"client_id": cid, "created_at": r}), c("conversations", {"client_id": cid, "created_at": r, "lead_captured": True}))
    step = "Add your website so the chatbot can learn from it" if not bot.get("site_url") else "Add your site's domain and paste the embed snippet"
    return card(bool(bot.get("site_url") and bot.get("domains")), step, [n(chats, "chat") + " in 30 days", n(leads, "lead") + " captured"]), {"chats": chats}


async def history(cid, r, tool, noun):
    total, recent = await asyncio.gather(c("tool_history", {"client_id": cid, "tool": tool}), c("tool_history", {"client_id": cid, "tool": tool, "created_at": r}))
    return total, recent


async def drafter(cid, r, _):
    total, recent = await history(cid, r, "email", "draft")
    return card(total > 0, "Paste a customer email and draft your first reply", [n(recent, "reply", "replies") + " drafted in 30 days"]), {"drafts": recent}


async def reviews(cid, r, _):
    total, recent = await history(cid, r, "review", "reply")
    return card(total > 0, "Paste a review and draft your first reply", [n(recent, "review reply", "review replies") + " drafted in 30 days"]), {"review_replies": recent}


async def followup(cid, r, _):
    seq, active, sent = await asyncio.gather(db.sequences.find_one({"client_id": cid, "on": True}, {"_id": 1}), c("seq_leads", {"client_id": cid, "status": "Active"}),
                                             c("email_log", {"client_id": cid, "kind": "sequence", "at": r}))
    return card(bool(seq), "Review your sequence and switch it on", [n(active, "lead") + " in a sequence now", n(sent, "email") + " sent in 30 days"]), {"followup_emails": sent}


async def quotes(cid, r, _):
    rates, sent, acc = await asyncio.gather(c("rate_items", {"client_id": cid}), c("quotes", {"client_id": cid, "sent_at": r}), c("quotes", {"client_id": cid, "accepted.at": r}))
    return card(rates > 0, "Add your rate card so quotes are priced from your own prices", [n(sent, "quote") + " sent in 30 days", f"{acc:,} accepted"]), {"quotes_sent": sent}


async def onboarding(cid, r, _):
    tpl, sent, done = await asyncio.gather(c("onboarding_templates", {"client_id": cid}), c("onboarding_sends", {"client_id": cid, "sent_at": r}),
                                           c("onboarding_sends", {"client_id": cid, "completed_at": r}))
    return card(tpl > 0, "Create your first welcome pack and intake form", [n(sent, "pack") + " sent in 30 days", f"{done:,} completed"]), {"onboarding_sent": sent}


async def chaser(cid, r, dr):
    total, chasing, sent = await asyncio.gather(c("chase_invoices", {"client_id": cid}), c("chase_invoices", {"client_id": cid, "status": "Open"}),
                                                c("inv_sends", {"client_id": cid, "status": "Sent", "sent_at": dr}))
    return card(total > 0, "Add or import your unpaid invoices", [n(chasing, "invoice") + " being chased now", n(sent, "reminder") + " sent in 30 days"]), {"invoice_reminders": sent}


async def appointments(cid, r, dr):
    now = datetime.now(timezone.utc)
    st, g, upcoming, queued, sent = await asyncio.gather(
        db.appt_settings.find_one({"_id": cid}, {"feed_url": 1, "bookings": 1}), db.google_calendar.find_one({"_id": cid}, {"status": 1}),
        c("appointments", {"client_id": cid, "start": {"$gte": now}, "status": {"$ne": "Cancelled"}}),
        c("appt_sends", {"client_id": cid, "status": "Scheduled"}), c("appt_sends", {"client_id": cid, "status": "Sent", "sent_at": dr}))
    st = st or {}
    linked = bool(st.get("feed_url") or any((st.get("bookings") or {}).values()) or (g and g.get("status") != "reconnect"))
    return card(linked or upcoming > 0, "Connect your calendar or add your first appointment",
                [n(queued, "reminder") + " scheduled", n(sent, "reminder") + " sent in 30 days"], "/portal/appointments#appt-calendar"), {"appt_reminders": sent}


async def crm(cid, r, _):
    total, recent = await asyncio.gather(c("crm_records", {"client_id": cid}), c("crm_records", {"client_id": cid, "created_at": r}))
    return card(total > 0, "Paste an email or call note to save your first contact", [n(recent, "record") + " saved in 30 days", n(total, "record") + " in all"]), {"crm_records": recent}


async def ops(cid, r, _):
    sent = await c("ops_reports", {"client_id": cid, "kind": "weekly", "created_at": r})
    return card(True, None, [n(sent, "report") + " sent in 30 days", "Next one Monday at 8am your time"]), {}


async def triage(cid, r, _):
    total, recent, open_ = await asyncio.gather(c("triage_msgs", {"client_id": cid}), c("triage_msgs", {"client_id": cid, "created_at": r}),
                                                c("triage_msgs", {"client_id": cid, "status": "Open"}))
    return card(total > 0, "Forward your support inbox to your private Fieldwork address",
                [n(recent, "email") + " sorted in 30 days", f"{open_:,} open now"]), {"triage_emails": recent}


BUILDERS = {"website-chatbot": chatbot, "email-reply-drafter": drafter, "review-replies": reviews, "lead-follow-up": followup,
            "quote-generator": quotes, "client-onboarding-docs": onboarding, "invoice-chaser": chaser, "appointment-reminders": appointments,
            "crm-data-entry": crm, "weekly-ops-report": ops, "support-triage": triage}


async def alerts_for(doc: dict) -> list:
    cid, now = doc["_id"], datetime.now(timezone.utc)
    soon = now + timedelta(days=2)
    out = []
    if tool_active(doc, "invoice-chaser"):
        k = await c("chase_invoices", {"client_id": cid, "status": "Paused", "pause_reason": "Customer replied"})
        if k:
            out.append({"key": "invoice-replies", "text": f"{n(k, 'customer')} replied about an invoice. Reminders for them are paused.", "path": "/portal/chaser"})
    if tool_active(doc, "appointment-reminders"):
        up = {"client_id": cid, "start": {"$gte": now}, "status": {"$ne": "Cancelled"}}
        replied, no_email, g = await asyncio.gather(c("appointments", {**up, "pause_reason": "Customer replied"}),
                                                    c("appointments", {**up, "start": {"$gte": now, "$lt": soon}, "customer_email": {"$in": ["", None]}}),
                                                    db.google_calendar.find_one({"_id": cid}, {"status": 1}))
        if g and g.get("status") == "reconnect":
            out.append({"key": "google-reconnect", "text": "Google Calendar needs reconnecting. New events are not syncing.", "path": "/portal/appointments#appt-calendar"})
        if replied:
            out.append({"key": "appt-replies", "text": f"{n(replied, 'customer')} replied to a reminder. Their reminders are paused.", "path": "/portal/appointments"})
        if no_email:
            out.append({"key": "appt-no-email", "text": f"{n(no_email, 'appointment')} in the next 2 days {'has' if no_email == 1 else 'have'} no customer email.", "path": "/portal/appointments"})
    if tool_active(doc, "support-triage"):
        urgent = await c("triage_msgs", {"client_id": cid, "status": "Open", "$or": [{"category": "Urgent"}, {"priority": "High"}]})
        if urgent:
            out.append({"key": "triage-urgent", "text": f"{n(urgent, 'urgent support email')} waiting.", "path": "/portal/triage"})
    return out


DEFAULT_PICKS = ["invoice-chaser", "appointment-reminders", "lead-follow-up"]
ORDER = {"Running": 0, "Needs setup": 1}


async def latest_audit(email: str):
    leads = await db.leads.find({"email": email, "source": "audit", "report_id": {"$ne": None}}, {"report_id": 1}).to_list(200)
    ids = list({x["report_id"] for x in leads if x.get("report_id")})
    if not ids:
        return None
    return await db.reports.find_one({"_id": {"$in": ids}, "sample": {"$ne": True}}, {"opportunities": 1, "created_at": 1, "company_name": 1},
                                     sort=[("created_at", -1)])


async def popular() -> tuple:
    counts = await asyncio.gather(*[db.users.count_documents({"role": "client", f"tools.{t['slug']}.status": {"$in": list(PAID)}}) for t in BUILT])
    ranked = [t["slug"] for n_, t in sorted(zip(counts, BUILT), key=lambda x: -x[0]) if n_ > 0][:3]
    return (ranked, True) if len(ranked) == 3 else (DEFAULT_PICKS, False)


def plan_item(slug, by_card, extra):
    card = by_card.get(slug)
    t = next(x for x in BUILT if x["slug"] == slug)
    base = {"slug": slug, "name": t["name"], "summary": t["summary"], "setup_request": (card or {}).get("setup_request"), **extra}
    if card:
        return {**base, "has_access": True, "state": card["state"], "next_step": card["next_step"] or "It's running. Open it to check this week's activity.",
                "path": card["setup_path"] or card["path"] if card["state"] != "Running" else card["path"]}
    return {**base, "has_access": False, "state": "Not on yet", "next_step": "Start a free trial or add it from the menu.", "path": f"/portal/automations#{slug}"}


async def plan_for(doc: dict, cards: list) -> dict:
    by_card = {c["slug"]: c for c in cards}
    rep = await latest_audit(doc["email"])
    if rep:
        items, seen = [], set()
        for o in rep.get("opportunities") or []:
            slug = TASK_TOOL.get(o.get("task_key"))
            if slug and slug not in seen and any(x["slug"] == slug for x in BUILT):
                seen.add(slug)
                items.append(plan_item(slug, by_card, {"annual_usd": o.get("annual_usd", 0), "hours_week": o.get("hours_week", 0), "task_label": o.get("label", "")}))
            if len(items) == 3:
                break
        if items:
            return {"kind": "audit", "report_path": f"/report/{rep['_id']}", "report_date": rep["created_at"], "items": items}
    picks, from_data = await popular()
    return {"kind": "start", "basis": "popular" if from_data else "default", "audit_path": "/audit", "items": [plan_item(s, by_card, {}) for s in picks]}


async def build(doc: dict) -> dict:
    now = datetime.now(timezone.utc)
    start = now - timedelta(days=WINDOW_DAYS)
    r, dr = {"$gte": start.isoformat()}, {"$gte": start}
    mine = [(t, a) for t in BUILT if (a := access_of(doc, t["slug"]))]
    built, alerts = await asyncio.gather(asyncio.gather(*[BUILDERS[t["slug"]](doc["_id"], r, dr) for t, _ in mine]), alerts_for(doc))
    reqs = {r["tool"]: r["status"] for r in await db.setup_requests.find({"client_id": doc["_id"]}, {"tool": 1, "status": 1}).sort("paid_at", 1).to_list(100)}
    tools, counts = [], {}
    for (t, a), (cd, m) in zip(mine, built):
        counts.update(m)
        tools.append({"slug": t["slug"], "name": t["name"], "summary": t["summary"], "access": a, "path": PATHS[t["slug"]], **cd,
                      "setup_request": reqs.get(t["slug"])})
    minutes = sum(counts.get(k, 0) * v for k, v in MINS.items())
    used = {k: v for k, v in MINS.items() if k in counts}
    others = [{"slug": t["slug"], "name": t["name"]} for t in BUILT if not access_of(doc, t["slug"])]
    plan = await plan_for(doc, tools)
    in_plan = {i["slug"] for i in plan["items"]}
    rest = sorted([t for t in tools if t["slug"] not in in_plan], key=lambda t: ORDER.get(t["state"], 2))
    return {"tools": tools, "rest": rest, "plan": plan, "others": [o for o in others if o["slug"] not in in_plan], "alerts": alerts,
            "running": sum(1 for t in tools if t["state"] == "Running"), "needs_setup": sum(1 for t in tools if t["state"] != "Running"),
            "savings": {"hours": round(minutes / 60, 1), "window_days": WINDOW_DAYS, "actions": sum(counts.get(k, 0) for k in used), "minutes_per_action": used}}


@router.get("/overview")
async def overview(user: User = Depends(require_client)):
    return await build(await db.users.find_one({"_id": user.id}))
