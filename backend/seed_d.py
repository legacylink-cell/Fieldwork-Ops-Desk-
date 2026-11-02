"""Phase 10 seeds: Support Triage comped for Northside with 6 sample triaged messages (written here, no model call)."""
import uuid
from datetime import datetime, timezone, timedelta

from core import db, now_iso, current_month, IS_PROD

EMAIL = "maya@northsidedental.co"
SAMPLES = [
    ("Jamie Fox", "delivered+jamie@resend.dev", "Tooth knocked out at soccer, can you see us today?", "Urgent", "High",
     "Child knocked out a front tooth at soccer this morning and needs to be seen today.",
     "Hi, my son just knocked out a front tooth at soccer practice. We have the tooth in milk. Can you see him today? This is urgent.",
     "Hi Jamie,\n\nI'm so sorry about your son's tooth. Please keep it in milk and call us right away on [To confirm: emergency phone line] so we can fit him in as soon as possible.\n\nWarmly,\nMaya"),
    ("Lena Ortiz", "delivered+lena@resend.dev", "Question about my last invoice", "Billing", "Normal",
     "Asks why her last invoice shows two cleaning charges.",
     "Hello, my last invoice shows two cleaning charges but I only had one visit on the 3rd. Could you check?",
     "Hi Lena,\n\nThanks for flagging this. I'll check your account and come back to you with the details of the two charges by [To confirm: date].\n\nWarmly,\nMaya"),
    ("Owen Park", "delivered+owen@resend.dev", "Do you open on Saturdays?", "Question", "Low",
     "Wants to know if the practice opens on Saturdays.",
     "Hi there, do you have any Saturday appointments? Weekdays are hard for me with work.",
     "Hi Owen,\n\nThanks for asking. Our Saturday hours are [To confirm: Saturday opening hours]. Reply with a time that suits you and we'll find a slot.\n\nWarmly,\nMaya"),
    ("Ruth Bell", "delivered+ruth@resend.dev", "Very unhappy with my wait time", "Complaint", "High",
     "Waited over an hour past her appointment time and is unhappy.",
     "I waited over an hour past my appointment yesterday and nobody told me why. This is not acceptable.",
     "Hi Ruth,\n\nI'm truly sorry you waited so long yesterday without an explanation. That isn't the experience we want for you. I'd like to understand what happened and make it right, so I'll call you on [To confirm: Ruth's phone number] today.\n\nWarmly,\nMaya"),
    ("Sam Reid", "delivered+samr@resend.dev", "Dental plan for our 12 staff", "Sales lead", "Normal",
     "Office manager asking about a dental plan for 12 staff.",
     "Hi, I manage an office of 12 people and we're looking for a local dental plan for staff. Could you send options?",
     "Hi Sam,\n\nThanks for thinking of us. We'd be glad to put together options for your team of 12. Could you share a good time for a short call? Pricing for group plans is [To confirm: group plan pricing].\n\nWarmly,\nMaya"),
    ("Smile Supplies", "delivered+news@resend.dev", "October newsletter: new whitening kits", "Other", "Low",
     "Supplier newsletter about new whitening kits. No reply needed.",
     "Our October range is here: new whitening kits, floss picks and more. Browse the catalogue today.",
     ""),
]


async def seed_phase10():
    if IS_PROD:
        return
    u = await db.users.find_one({"email": EMAIL})
    if not u:
        return
    uid = u["_id"]
    await db.users.update_one({"_id": uid, "tools.support-triage": {"$exists": False}},
                              {"$set": {"tools.support-triage": {"status": "active", "source": "comp", "updated_at": now_iso()}}})
    if not await db.triage_settings.find_one({"_id": uid}):
        await db.triage_settings.insert_one({"_id": uid, "tag": "northside-7k2p", "alerts_on": True, "created_at": now_iso()})
    if await db.triage_msgs.count_documents({"client_id": uid}):
        return
    now = datetime.now(timezone.utc)
    for i, (name, frm, subj, cat, pri, summ, body, draft) in enumerate(SAMPLES):
        at = (now - timedelta(hours=2 + i * 5)).isoformat()
        await db.triage_msgs.insert_one({"_id": uuid.uuid4().hex, "client_id": uid, "message_id": f"seed-triage-{i}@northside.example", "from_name": name,
                                         "from_email": frm, "subject": subj, "received_at": at, "body": body, "attachments": [], "category": cat,
                                         "priority": pri, "summary": summ, "draft": draft, "status": "Done" if cat == "Other" else "Open",
                                         "processed": True, "source": "seed", "created_at": at, "month": current_month()})
