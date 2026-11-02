import os
import logging
import secrets
from datetime import datetime, timezone, timedelta

from core import db, now_iso, deep_undash, IS_PROD
from auth import hash_password, new_user_id
from models import User

logger = logging.getLogger("fieldwork.seed")

CATALOG = [
    ("Lead Follow-up", "lead-follow-up", "Every new enquiry gets a reply within five minutes, a follow-up on day two and day five, and lands in your CRM with the source noted.", 1200, 79, 4, "Sales"),
    ("Invoice Chaser", "invoice-chaser", "Polite, escalating reminders on day 3, 10 and 21 after due date, sent from your accounting system. Stops the moment the invoice is paid.", 1500, 59, 5, "Finance"),
    ("Review Replies", "review-replies", "Draft replies to every Google and Facebook review in your voice, ready for one-click approval. Bad reviews get flagged to you first.", 600, 39, 2, "Reputation"),
    ("Appointment Reminders", "appointment-reminders", "Confirmations at booking, reminders 24 hours and 2 hours before, and a one-tap reschedule link. Fewer no-shows, fewer phone calls.", 900, 49, 4, "Scheduling"),
    ("CRM Data Entry", "crm-data-entry", "Form submissions, email enquiries and order details written straight into your CRM, deduplicated, with nobody retyping anything.", 1800, 89, 6, "Admin"),
    ("Client Onboarding Docs", "client-onboarding-docs", "Welcome pack, contract and intake form generated and sent the moment a deal is marked won, filled in from the CRM record.", 1400, 49, 3, "Admin"),
    ("Quote Generator", "quote-generator", "Turn a short job description into a priced, branded quote from your own rate card. You review, adjust and send.", 2200, 99, 5, "Sales"),
    ("Support Triage", "support-triage", "Incoming support email sorted, tagged and routed, with draft replies for the repeat questions and urgent ones pushed to the top.", 2000, 129, 7, "Support"),
    ("Weekly Ops Report", "weekly-ops-report", "Monday at 8 a.m.: jobs done, invoices out, cash in, overdue items and the week ahead, pulled from your tools into one page.", 1100, 49, 3, "Reporting"),
]


async def seed_catalog():
    await db.catalog.create_index("slug", unique=True)
    if await db.catalog.count_documents({}):
        return
    now = now_iso()
    await db.catalog.insert_many([
        {"name": n, "slug": s, "description": d, "setup_price": sp, "monthly_price": mp, "hours_per_week": h,
         "category": c, "hidden": False, "sort": i, "created_at": now, "updated_at": now}
        for i, (n, s, d, sp, mp, h, c) in enumerate(CATALOG)
    ])
    logger.info("Seeded catalog")


async def sync_catalog():
    """Honest menu: the catalog mirrors the tool list; only built tools are visible. Removed tools are deleted."""
    from tool_catalog import TOOLS, REMOVED
    from pricing import load_pricing
    await load_pricing()
    await db.catalog.update_many({"slug": {"$in": REMOVED}}, {"$set": {"hidden": True, "removed": True}})
    cats = {"website-chatbot": "Support", "email-reply-drafter": "Support"}
    now = now_iso()
    for i, t in enumerate(TOOLS):
        upd = {"name": t["name"], "setup_price": t["setup"], "monthly_price": t["monthly"], "hidden": not t["built"], "sort": i, "updated_at": now}
        ins = {"category": cats.get(t["slug"], "Admin"), "hours_per_week": 3, "created_at": now}
        if t["summary"]:
            upd["description"] = t["summary"]
        else:
            ins["description"] = t["name"]
        await db.catalog.update_one({"slug": t["slug"]}, {"$set": upd, "$setOnInsert": ins}, upsert=True)
    await db.catalog.update_many({"slug": {"$nin": [t["slug"] for t in TOOLS]}}, {"$set": {"hidden": True}})


async def seed_admin():
    if IS_PROD:
        return
    email = os.environ["ADMIN_EMAIL"].lower()
    if await db.users.find_one({"email": email}):
        return
    user = User(_id=new_user_id(), email=email, name="Fieldwork team", company="Fieldwork", role="admin",
                providers=["password"], created_at=now_iso())
    doc = user.to_mongo()
    doc["password_hash"] = hash_password(os.environ["ADMIN_PASSWORD"])
    await db.users.insert_one(doc)
    logger.info("Seeded admin %s", email)


def _months_back(n: int):
    d = datetime.now(timezone.utc).replace(day=1)
    out = []
    for _ in range(n):
        out.append(d.strftime("%Y-%m"))
        d = (d - timedelta(days=1)).replace(day=1)
    return list(reversed(out))


async def seed_demo_client():
    if IS_PROD:
        return
    email = os.environ["DEMO_CLIENT_EMAIL"].lower()
    if await db.users.find_one({"email": email}):
        return
    uid = new_user_id()
    user = User(_id=uid, email=email, name="Tom Halden", company="Halden & Sons Plumbing", role="client",
                providers=["password"], created_at=now_iso())
    doc = user.to_mongo()
    doc["password_hash"] = hash_password(os.environ["DEMO_CLIENT_PASSWORD"])
    await db.users.insert_one(doc)

    now = now_iso()
    base = {"client_id": uid, "created_at": now, "updated_at": now}
    today = datetime.now(timezone.utc).date()
    await db.projects.insert_many([
        {**base, "name": "Invoice & payment-reminder flow", "status": "Live", "due_date": None,
         "description": "QuickBooks invoices raised from completed jobs, with reminders on day 3, 10 and 21."},
        {**base, "name": "Job intake to calendar sync", "status": "Building", "due_date": (today + timedelta(days=21)).isoformat(),
         "description": "One intake sheet that writes the calendar booking and a draft invoice. No more retyping job details."},
    ])
    await db.automations.insert_many([
        {**base, "name": "QuickBooks payment reminders", "status": "Live", "hours_per_week": 6.3,
         "description": "Escalating reminders for overdue invoices.", "started_on": (today - timedelta(days=150)).isoformat()},
        {**base, "name": "Booking confirmations & reminders", "status": "Live", "hours_per_week": 4.5,
         "description": "Confirmation at booking, reminder the day before.", "started_on": (today - timedelta(days=110)).isoformat()},
        {**base, "name": "New-enquiry first reply", "status": "Live", "hours_per_week": 3.8,
         "description": "Replies to web enquiries within five minutes with availability.", "started_on": (today - timedelta(days=70)).isoformat()},
    ])
    hours = [18, 31, 42, 47, 55, 58]
    await db.savings.insert_many([
        {**base, "month": m, "hours": h, "dollars": h * 34, "note": "Measured from reminder logs and booking volume"}
        for m, h in zip(_months_back(6), hours)
    ])
    await db.invoices.insert_many([
        {**base, "number": "FW-1041", "date": (today - timedelta(days=160)).isoformat(), "amount": 4500, "status": "Paid",
         "description": "Invoice & reminder flow: build"},
        {**base, "number": "FW-1058", "date": (today - timedelta(days=40)).isoformat(), "amount": 149, "status": "Paid",
         "description": "Fieldwork tools, monthly"},
        {**base, "number": "FW-1063", "date": (today - timedelta(days=6)).isoformat(), "amount": 1850, "status": "Due",
         "description": "Job intake sync: milestone 1"},
    ])
    t0 = datetime.now(timezone.utc) - timedelta(days=3)
    await db.messages.insert_many([
        {"client_id": uid, "sender": "admin", "sender_name": "Fieldwork team", "read_by_admin": True, "read_by_client": True,
         "body": "Reminders have been live a full month now. Overdue balance is down by about a third. We'll send September's numbers on Friday.",
         "created_at": t0.isoformat()},
        {"client_id": uid, "sender": "client", "sender_name": "Tom Halden", "read_by_admin": True, "read_by_client": True,
         "body": "Great. Jen says the phone's a lot quieter on Mondays.", "created_at": (t0 + timedelta(hours=5)).isoformat()},
    ])
    logger.info("Seeded demo client %s", email)


async def link_demo_audit(report_id: str):
    if IS_PROD:
        return
    email = os.environ["DEMO_CLIENT_EMAIL"].lower()
    await db.leads.update_one({"attempt_id": "seed-demo-audit"},
                              {"$setOnInsert": {"name": "Tom Halden", "email": email, "company": "Halden & Sons Plumbing",
                                                "phone": "", "message": "", "source": "audit", "report_id": report_id,
                                                "attempt_id": "seed-demo-audit", "status": "new", "created_at": now_iso()}},
                              upsert=True)


async def seed_owner_admin():
    """Owner admin with an unknown random password; the owner sets theirs via Forgot password. Never overwritten."""
    email = os.environ["OWNER_ADMIN_EMAIL"].lower()
    if await db.users.find_one({"email": email}):
        return
    user = User(_id=new_user_id(), email=email, name="Fieldwork team", company="Fieldwork", role="admin",
                providers=["password"], email_verified=True, created_at=now_iso())
    await db.users.insert_one(user.to_mongo() | {"password_hash": hash_password(secrets.token_urlsafe(48))})
    logger.info("Created owner admin account")


from cleanup import SEED_EMAILS as KNOWN_TEST_EMAILS  # noqa: E402


def test_account_query() -> dict:
    """Explicit allowlist of the old seed accounts only. Never pattern-based and never env-driven, so a real client can't match."""
    owner = os.environ["OWNER_ADMIN_EMAIL"].lower()
    return {"email": {"$in": sorted({e.lower() for e in KNOWN_TEST_EMAILS} - {owner})}}


async def disable_test_accounts():
    """Disable (never delete) the known old seed accounts: no admin role, no password, suspended, sessions revoked."""
    q = test_account_query() | {"$and": [{"$or": [{"role": "admin"}, {"password_hash": {"$exists": True}}, {"suspended": {"$ne": True}}]}]}
    hit = [u["email"] async for u in db.users.find(q, {"email": 1})]
    if not hit:
        return
    r = await db.users.update_many({"email": {"$in": hit}}, {"$set": {"role": "client", "suspended": True, "disabled_at": now_iso()},
                                                         "$unset": {"password_hash": ""}, "$inc": {"token_version": 1}})
    await db.safety_log.insert_one({"at": now_iso(), "event": "disabled_seed_accounts", "emails": hit})
    logger.warning("Disabled %d old seed accounts: %s", r.modified_count, hit)


async def owner_claimed() -> bool:
    """The real owner has set their own password here, so this database is live."""
    return bool(await db.users.find_one({"email": os.environ["OWNER_ADMIN_EMAIL"].lower(), "role": "admin",
                                         "owner_claimed_at": {"$exists": True}}, {"_id": 1}))


async def run_seeds():
    await seed_owner_admin()
    if IS_PROD or await owner_claimed():
        # Live database: catalog sync only. No demo or test data, ever.
        await disable_test_accounts()
        await seed_catalog()
        await sync_catalog()
        await db.users.update_many({"test_timing": True}, {"$set": {"test_timing": False}})
        return
    await seed_admin()
    await seed_catalog()
    await seed_demo_client()
    await migrate_plans()
    await sync_catalog()
    await seed_chatbot_client("NORTHSIDE", "Maya Okafor", "Northside Dental", ALL_FOUR, None, NORTHSIDE, 0)
    await seed_chatbot_client("BRIGHTLINE", "Sam Reyes", "Brightline Bikes", ["website-chatbot"], 2, BRIGHTLINE, 2)
    await seed_chatbot_client("JUNIPER", "Ana Ruiz", "Juniper & Fern Florist", ALL_FOUR, None, JUNIPER, 0)
    await seed_tools()
    from seed_b import seed_part_b
    await seed_part_b()
    from seed_c import seed_phase9
    await seed_phase9()
    from seed_d import seed_phase10
    await seed_phase10()
    await undash_stored()


async def undash_stored():
    # Seeded and generated content must never show long dashes to users.
    for coll in ("bots", "reports", "catalog", "faqs", "sequences", "tool_history", "conversations", "demo_bots", "bot_pages"):
        async for d in db[coll].find():
            clean = deep_undash(d)
            if clean != d:
                await db[coll].replace_one({"_id": d["_id"]}, clean)
                logger.info("Removed long dashes from %s/%s", coll, d["_id"])


NORTHSIDE_VOICE = {
    "description": "Northside Dental is a family dental practice at 214 Mill Road, Riverside. Open Monday to Friday 8am to 6pm and Saturday 9am to 1pm, closed Sundays. Phone 555-0142-7788, email hello@northsidedental.example. Dr. Priya Shah and Dr. Leon Marsh. Same-day emergency appointments if you call before 11am.",
    "tone": "Friendly", "signoff": "Maya", "avoid": ["cheap"]}
NORTHSIDE_SEQUENCE = [
    {"subject": "Thanks for getting in touch with Northside Dental", "delay_value": 5, "delay_unit": "minutes",
     "body": "Hi {first_name},\n\nThanks for reaching out to Northside Dental. If you'd like to book, just reply with a day and time that suits you, or call us on 555-0142-7788.\n\nSpeak soon,\nMaya"},
    {"subject": "Still looking for a time?", "delay_value": 2, "delay_unit": "days",
     "body": "Hi {first_name},\n\nJust checking whether you found a time that works. We're open weekdays 8am to 6pm and Saturday mornings. Reply to this email and we'll hold a slot for you.\n\nMaya"},
]
JUNIPER_VOICE = {
    "description": "Juniper & Fern is a florist at 9 Quay Lane. Weddings, events and same-day bouquets ordered before noon. Phone 555-0199-2040.",
    "tone": "Warm", "signoff": "Ana", "avoid": ["cheap", "deal"]}


async def seed_tools():
    if IS_PROD:
        return
    for key, voice, steps in (("NORTHSIDE", NORTHSIDE_VOICE, NORTHSIDE_SEQUENCE), ("JUNIPER", JUNIPER_VOICE, None)):
        user = await db.users.find_one({"email": os.environ[f"{key}_EMAIL"].lower()})
        if not user:
            continue
        if not user.get("brand_voice"):
            await db.users.update_one({"_id": user["_id"]}, {"$set": {"brand_voice": voice}})
        if steps and not await db.sequences.find_one({"client_id": user["_id"]}):
            now = now_iso()
            await db.sequences.insert_one({"client_id": user["_id"], "name": "New-patient follow-up", "on": False, "steps": steps,
                                           "last_test": None, "created_at": now, "updated_at": now})
            logger.info("Seeded sample sequence for %s", user["email"])


NORTHSIDE = {
    "bot": {"name": "Robin", "greeting": "Hi, I'm Robin from Northside Dental. Ask me about appointments, prices or opening hours.", "accent": "#1F6F5C", "tone": "Friendly"},
    "pages": [
        {"url": "https://northsidedental.example/", "title": "Northside Dental | family dentist in Riverside",
         "text": "Northside Dental is a family dental practice at 214 Mill Road, Riverside. Open Monday to Friday 8am to 6pm and Saturday 9am to 1pm. Closed Sundays. Call 555-0142-7788 or email hello@northsidedental.example. Dr. Priya Shah and Dr. Leon Marsh lead a team of four hygienists. We see children from age 2. Free parking behind the building."},
        {"url": "https://northsidedental.example/prices", "title": "Prices | Northside Dental",
         "text": "New patient exam and X-rays $95. Hygiene clean $85. White filling from $140. Teeth whitening $350 per course. Emergency appointments same day when booked before 11am, $120. We accept Delta Dental, Cigna and MetLife insurance. Payment plans available for treatment over $500."},
    ],
    "faqs": [("Do you take walk-ins?", "We don't take walk-ins, but emergency appointments are available the same day if you call before 11am."),
             ("How long is a hygiene appointment?", "About 40 minutes.")],
}
BRIGHTLINE = {
    "bot": {"name": "Jess", "greeting": "Hey, I'm Jess at Brightline Bikes. Need a service or a new ride?", "accent": "#2B59C3", "tone": "Concise"},
    "pages": [{"url": "https://brightlinebikes.example/", "title": "Brightline Bikes | repairs and e-bikes",
               "text": "Brightline Bikes, 88 Harbour Street. Bike servicing from $65, e-bike servicing from $95. Open Tuesday to Sunday 10am to 6pm. Email shop@brightlinebikes.example."}],
    "faqs": [("Do you service e-bikes?", "Yes, e-bike servicing starts at $95.")],
}
JUNIPER = {
    "bot": {"name": "Fern", "greeting": "Hello, I'm Fern at Juniper & Fern. Flowers for something special?", "accent": "#7A4E2D", "tone": "Friendly"},
    "pages": [{"url": "https://juniperandfern.example/", "title": "Juniper & Fern | florist",
               "text": "Juniper & Fern, 9 Quay Lane. Wedding and event flowers, same-day bouquets when ordered before noon. Phone 555-0199-2040."}],
    "faqs": [("Do you deliver?", "Yes, same day across town when you order before noon.")],
}


ALL_FOUR = ["website-chatbot", "email-reply-drafter", "review-replies", "lead-follow-up"]
PLAN_TOOLS = {"starter": ["website-chatbot"], "growth": ALL_FOUR, "pro": ALL_FOUR}


def comped(slugs) -> dict:
    return {s: {"status": "active", "source": "comp", "updated_at": now_iso()} for s in slugs}


async def migrate_plans():
    """REQ-127: plans are gone. Comped plan holders keep the matching tools; plan fields are removed."""
    async for u in db.users.find({"plan": {"$exists": True}}, {"plan": 1, "plan_status": 1, "tools": 1}):
        upd = {}
        if u.get("plan_status") == "Active" and u.get("plan") in PLAN_TOOLS and not u.get("tools"):
            upd["tools"] = comped(PLAN_TOOLS[u["plan"]])
        await db.users.update_one({"_id": u["_id"]}, {"$set": upd, "$unset": {"plan": "", "plan_status": "", "billing_source": "", "stripe_status": "", "plan_updated_at": ""}} if upd
                                  else {"$unset": {"plan": "", "plan_status": "", "billing_source": "", "stripe_status": "", "plan_updated_at": ""}})
    logger.info("Plan migration done")


async def seed_chatbot_client(key, name, company, tools, limit_override, data, convos):
    if IS_PROD:
        return
    from chatbot import new_public_id
    email = os.environ[f"{key}_EMAIL"].lower()
    if await db.users.find_one({"email": email}):
        return
    uid = new_user_id()
    user = User(_id=uid, email=email, name=name, company=company, role="client", providers=["password"], tools=comped(tools),
                chat_limit_override=limit_override, tools_model="Claude Sonnet 5.5", created_at=now_iso())
    doc = user.to_mongo() | {"password_hash": hash_password(os.environ[f"{key}_PASSWORD"])}
    await db.users.insert_one(doc)
    now = now_iso()
    await db.bots.insert_one({"client_id": uid, "public_id": new_public_id(), **data["bot"], "site_url": data["pages"][0]["url"],
                              "pages": data["pages"], "domains": [], "created_at": now, "updated_at": now})
    await db.faqs.insert_many([{"client_id": uid, "question": q, "answer": a, "created_at": now} for q, a in data["faqs"]])
    if convos:
        month = datetime.now(timezone.utc).strftime("%Y-%m")
        await db.conversations.insert_many([
            {"client_id": uid, "bot_id": "seed", "visitor_id": f"seed-{i}", "origin": "brightlinebikes.example", "month": month,
             "messages": [{"role": "visitor", "text": "Are you open Mondays?", "at": now}, {"role": "bot", "text": "We're closed Mondays. Open Tuesday to Sunday, 10am to 6pm.", "at": now}],
             "lead_captured": False, "created_at": now, "updated_at": now} for i in range(convos)])
    logger.info("Seeded chatbot client %s", email)
