"""Phase 9 seeds for Northside Dental: 3 tools comped, 5 upcoming appointments (2 without email), 4 CRM records, 2 past weeks of activity."""
import logging
import secrets
import uuid
from datetime import datetime, timezone, timedelta

from core import db, now_iso, IS_PROD

logger = logging.getLogger("fieldwork.seed")
EMAIL = "maya@northsidedental.co"
SLUGS = ("appointment-reminders", "crm-data-entry", "weekly-ops-report")


async def seed_phase9():
    if IS_PROD:
        return
    u = await db.users.find_one({"email": EMAIL})
    if not u:
        return
    uid = u["_id"]
    for slug in SLUGS:
        await db.users.update_one({"_id": uid, f"tools.{slug}": {"$exists": False}},
                                  {"$set": {f"tools.{slug}": {"status": "active", "source": "comp", "updated_at": now_iso()}}})
    if not (u.get("business") or {}).get("timezone"):
        await db.users.update_one({"_id": uid}, {"$set": {"business.timezone": "America/Chicago"}})
    now = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    if not await db.appointments.count_documents({"client_id": uid, "seed": True}):
        rows = [("Jordan Lee", "delivered+jordan@resend.dev", 1, 15, "Check-up and clean"), ("Casey Morgan", "", 2, 17, "Filling"),
                ("Riley Chen", "delivered+riley@resend.dev", 3, 14, "Whitening"), ("Avery Brooks", "", 4, 16, "Night guard fitting"),
                ("Sam Patel", "delivered+sam.p@resend.dev", 6, 15, "New patient exam")]
        for name, email, days, hour, notes in rows:
            await db.appointments.insert_one({
                "_id": uuid.uuid4().hex, "client_id": uid, "source": "manual", "status": "Scheduled", "token": secrets.token_urlsafe(24), "seed": True,
                "customer_name": name, "customer_email": email, "start": (now + timedelta(days=days)).replace(hour=hour), "duration_min": 30,
                "location": "214 Mill Road, Riverside", "notes": notes, "title": "", "created_at": now_iso()})
        # seeded appointments never email anyone on their own: no reminder rows are created for them
    if not await db.crm_records.count_documents({"client_id": uid}):
        recs = [("Dana", "Ortiz", "dana@brightwatercafe.example", "Brightwater Cafe", "Staff dental plan", 1800, "Proposal", "Send plan options", 3),
                ("Marco", "", "marco@lindellplumbing.example", "Lindell Plumbing", "", None, "", "Call back about family check-ups", 1),
                ("Priya", "Shah", "priya@shahlaw.example", "Shah Law", "Corporate whitening day", 950, "Qualified", "", None),
                ("Tom", "Reyes", "tom.reyes@example.com", "", "", None, "", "", None)]
        for i, (fn, ln, em, co, deal, val, stage, step, due) in enumerate(recs):
            await db.crm_records.insert_one({
                "_id": uuid.uuid4().hex, "client_id": uid, "first_name": fn, "last_name": ln, "email": em, "phone": "", "job_title": "", "company": co,
                "website": "", "deal_name": deal, "deal_value": val, "deal_stage": stage, "next_step": step,
                "next_step_due": (now.date() + timedelta(days=due)).isoformat() if due else None, "notes": "",
                "created_at": (now - timedelta(days=2 + i * 4)).isoformat()})
    if not await db.ops_seed.find_one({"_id": uid}):
        await seed_weeks(u, now)
        await db.ops_seed.insert_one({"_id": uid, "at": now_iso()})
        logger.info("Seeded Northside Phase 9 data")


async def seed_weeks(u: dict, now: datetime):
    """Two past Mon-Sun weeks of activity (in the client's timezone) so the report has week-over-week numbers."""
    from zoneinfo import ZoneInfo
    uid = u["_id"]
    tz = ZoneInfo(((u.get("business") or {}).get("timezone")) or "America/Chicago")
    today = now.astimezone(tz).date()
    last_monday = today - timedelta(days=today.weekday() + 7)
    plan = {last_monday - timedelta(days=7): {"chats": 18, "leads": 3, "emails": 9, "drafts": 6, "reviews": 2, "crm": [3], "appt": 8, "conf": 4},
            last_monday: {"chats": 24, "leads": 5, "emails": 14, "drafts": 4, "reviews": 3, "crm": [0, 1, 2], "appt": 11, "conf": 7}}
    crm = await db.crm_records.find({"client_id": uid, "seed9": {"$ne": True}}).sort("created_at", -1).to_list(4)
    for monday, n in plan.items():
        def at(i, total):
            d = datetime.combine(monday, datetime.min.time(), tzinfo=tz) + timedelta(hours=9 + (i * 157) % (24 * 7 - 12))
            return d.astimezone(timezone.utc)
        for i in range(n["chats"]):
            await db.conversations.insert_one({"client_id": uid, "bot_id": "seed", "visitor_id": f"seed9-{monday}-{i}", "origin": "northsidedental.example",
                                               "month": at(i, 0).strftime("%Y-%m"), "lead_captured": i < n["leads"], "seed9": True,
                                               "created_at": at(i, 0).isoformat(), "updated_at": at(i, 0).isoformat()})
        for i in range(n["emails"]):
            await db.email_log.insert_one({"client_id": uid, "month": at(i, 0).strftime("%Y-%m"), "kind": "sequence", "message_id": "seed9",
                                           "to": "delivered+seed@resend.dev", "at": at(i, 0).isoformat(), "seed9": True})
        for i in range(n["drafts"] + n["reviews"]):
            await db.tool_history.insert_one({"client_id": uid, "tool": "email" if i < n["drafts"] else "review", "input": {}, "output": "Seed",
                                              "model": "seed", "seconds": 0, "created_at": at(i, 0).isoformat(), "seed9": True})
        for i in n["crm"]:
            if i < len(crm):
                await db.crm_records.update_one({"_id": crm[i]["_id"]}, {"$set": {"created_at": at(i + 2, 0).isoformat()}})
        for i in range(n["appt"]):
            aid = uuid.uuid4().hex
            st = at(i, 0) + timedelta(hours=26)
            await db.appointments.insert_one({"_id": aid, "client_id": uid, "source": "manual", "status": "Confirmed" if i < n["conf"] else "Reminded",
                                              "token": secrets.token_urlsafe(24), "customer_name": f"Past patient {i}", "customer_email": "delivered+past@resend.dev",
                                              "start": st, "duration_min": 30, "location": "", "notes": "", "title": "", "seed9": True,
                                              "confirmed_at": (at(i, 0) + timedelta(hours=1)).isoformat() if i < n["conf"] else None, "created_at": at(i, 0).isoformat()})
            await db.appt_sends.insert_one({"_id": uuid.uuid4().hex, "client_id": uid, "appt_id": aid, "offset": 1440, "status": "Sent", "attempts": 1,
                                            "sent_at": at(i, 0), "message_id": "seed9", "month": at(i, 0).strftime("%Y-%m")})
