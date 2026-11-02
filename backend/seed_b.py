"""Phase 8 Part B seeds for Northside Dental: business profile, logo, rate card, a sample Sent quote, new tools comped."""
import io
import logging
import secrets
import uuid
from datetime import datetime, timezone, timedelta

from PIL import Image, ImageDraw, ImageFont

from core import db, now_iso, IS_PROD
from storage import put_object

logger = logging.getLogger("fieldwork.seed")
EMAIL = "maya@northsidedental.co"
PROFILE = {"business_name": "Northside Dental", "brand_color": "#1F6F5C", "address": "214 Mill Road, Riverside", "phone": "555-0142-7788",
           "email": "hello@northsidedental.example", "currency": "USD", "tax_rate": 0.0,
           "payment_terms": "Payment due on the day of treatment. We accept card and HSA cards. Quotes are an estimate for the treatment described; we confirm the plan with you at your appointment.",
           "quote_validity_days": 30}
RATES = [("New patient exam and X-rays", "visit", 145, "Full exam, 4 bitewing X-rays and a treatment plan"),
         ("Hygiene clean", "visit", 85, "Scale and polish with a hygienist"),
         ("Composite filling", "tooth", 180, "Tooth-colored filling, one surface"),
         ("Teeth whitening", "course", 350, "In-office whitening, one session"),
         ("Night guard", "each", 420, "Custom-fitted night guard, 2 visits"),
         ("Emergency appointment", "visit", 120, "Same-day assessment and pain relief")]


def make_logo() -> bytes:
    im = Image.new("RGBA", (600, 180), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.ellipse((10, 10, 170, 170), fill=(31, 111, 92, 255))
    import os
    import reportlab
    fonts = os.path.join(os.path.dirname(reportlab.__file__), "fonts")
    try:
        big = ImageFont.truetype(os.path.join(fonts, "VeraBd.ttf"), 96)
        small = ImageFont.truetype(os.path.join(fonts, "VeraBd.ttf"), 54)
    except OSError:
        big = small = ImageFont.load_default(size=60)
    d.text((90, 92), "N", font=big, fill="white", anchor="mm")
    d.text((195, 92), "Northside", font=small, fill=(20, 19, 18, 255), anchor="lm")
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


async def seed_part_b():
    if IS_PROD:
        return
    u = await db.users.find_one({"email": EMAIL})
    if not u:
        return
    uid = u["_id"]
    for slug in ("quote-generator", "invoice-chaser", "client-onboarding-docs"):
        await db.users.update_one({"_id": uid, f"tools.{slug}": {"$exists": False}},
                                  {"$set": {f"tools.{slug}": {"status": "active", "source": "comp", "updated_at": now_iso()}}})
    if not u.get("business"):
        await db.users.update_one({"_id": uid}, {"$set": {"business": PROFILE}})
    if not u.get("logo"):
        try:
            data = make_logo()
            lid = uuid.uuid4().hex
            res = await put_object(f"logos/{uid}/{lid}.png", data, "image/png")
            await db.users.update_one({"_id": uid}, {"$set": {"logo": {"id": lid, "path": res["path"], "content_type": "image/png", "ext": "png",
                                                                        "size": len(data), "width": 600, "height": 180, "uploaded_at": now_iso()}}})
        except Exception as e:
            logger.warning("Seed logo upload failed: %s", e)
    if not await db.rate_items.count_documents({"client_id": uid}):
        await db.rate_items.insert_many([{"_id": uuid.uuid4().hex, "client_id": uid, "name": n, "unit": un, "unit_price": p, "description": de,
                                          "created_at": now_iso()} for n, un, p, de in RATES])
    if not await db.quotes.count_documents({"client_id": uid}):
        rates = {r["name"]: r for r in await db.rate_items.find({"client_id": uid}).to_list(50)}
        pick = [("New patient exam and X-rays", 1), ("Hygiene clean", 1), ("Composite filling", 2)]
        lines = [{"id": uuid.uuid4().hex[:10], "rate_id": rates[n]["_id"], "name": n, "description": rates[n]["description"], "unit": rates[n]["unit"],
                  "qty": q, "unit_price": rates[n]["unit_price"], "custom": False} for n, q in pick]
        now = datetime.now(timezone.utc)
        await db.counters.update_one({"_id": f"quote:{uid}"}, {"$set": {"seq": 1}}, upsert=True)
        await db.quotes.insert_one({
            "_id": uuid.uuid4().hex, "client_id": uid, "number": "Q-0001", "status": "Sent",
            "customer": {"name": "Jordan Lee", "email": "delivered+jordan@resend.dev", "phone": "555-0199-2210", "address": ""},
            "job": "New patient check-up and clean, plus two small fillings found on the last X-ray.", "lines": lines, "currency": "USD",
            "tax_rate": 0.0, "valid_until": (now.date() + timedelta(days=30)).isoformat(), "terms": PROFILE["payment_terms"], "reminders_on": False,
            "reminders_sent": [], "token": secrets.token_urlsafe(24), "created_at": (now - timedelta(days=1)).isoformat(),
            "sent_at": (now - timedelta(days=1)).isoformat(), "message_id": "seed"})
        logger.info("Seeded Northside Part B data")
    if not await db.onboarding_templates.count_documents({"client_id": uid}):
        await db.onboarding_templates.insert_one({"_id": uuid.uuid4().hex, "client_id": uid, "name": "New patient welcome", "service": "New patient first visit",
            "pack": {"welcome": "Welcome to Northside Dental. We're glad you chose us for your care.\n\nYour first visit is a full exam with X-rays, so we can understand your teeth and talk through any treatment you might need. There's no rush and no pressure.\n\nPlease fill in the short form below before you come in. It helps us get your notes ready so we can spend the time on you.",
                     "timeline": [{"step": "Fill in your intake form", "detail": "A few minutes, from your phone or computer."},
                                  {"step": "Your first visit", "detail": "Exam, X-rays and a chat about what we find. Please arrive [To confirm: how many minutes early]."},
                                  {"step": "Your treatment plan", "detail": "We write up any treatment with the costs before anything is booked."},
                                  {"step": "Regular check-ups", "detail": "We'll remind you when your next clean is due."}],
                     "checklist": ["Complete the intake form", "Bring a photo ID", "Bring your dental insurance or HSA card", "List any medicines you take"],
                     "faqs": [{"q": "How do I pay?", "a": "Payment is due on the day of treatment. We accept card and HSA cards."},
                              {"q": "Can I change my appointment?", "a": "Yes. Call us on 555-0142-7788 and we'll find a new time."},
                              {"q": "Is parking available?", "a": "[To confirm: parking details]"}],
                     "contact": "Northside Dental, 214 Mill Road, Riverside. Phone 555-0142-7788. Email hello@northsidedental.example"},
            "form": [{"id": "f1", "label": "Full name", "type": "short_text", "required": True, "options": []},
                     {"id": "f2", "label": "Date of birth", "type": "date", "required": True, "options": []},
                     {"id": "f3", "label": "Phone", "type": "phone", "required": True, "options": []},
                     {"id": "f4", "label": "Email", "type": "email", "required": False, "options": []},
                     {"id": "f5", "label": "Reason for your visit", "type": "single_choice", "required": True, "options": ["Check-up", "Pain or emergency", "Cosmetic", "Other"]},
                     {"id": "f6", "label": "Any of these apply?", "type": "multiple_choice", "required": False, "options": ["Nervous about dental visits", "Pregnant", "Taking blood thinners", "Allergies"]},
                     {"id": "f7", "label": "Anything else we should know?", "type": "long_text", "required": False, "options": []},
                     {"id": "f8", "label": "I agree to the practice privacy policy", "type": "checkbox", "required": True, "options": []}],
            "created_at": now_iso()})
    if not await db.chase_invoices.count_documents({"client_id": uid}):
        from invoices import InvoiceIn, _create
        today = datetime.now(timezone.utc).date()
        doc = await db.users.find_one({"_id": uid})
        for num, name, amt, due_in in [("INV-1041", "Jordan Lee", 590, 10), ("INV-1036", "Casey Morgan", 1240, -12),
                                       ("INV-1029", "Riley Chen", 420, -45), ("INV-1017", "Avery Brooks", 2150, -75)]:
            due = today + timedelta(days=due_in)
            await _create(doc, InvoiceIn(customer_name=name, customer_email=f"delivered+{name.split()[0].lower()}@resend.dev", invoice_number=num,
                                         amount=amt, currency="USD", issue_date=due - timedelta(days=30), due_date=due,
                                         pay_link="https://pay.example.com/northside"))
        # seeded aging data should not email anyone on its own
        await db.inv_sends.update_many({"client_id": uid, "status": {"$in": ["Scheduled", "Waiting"]}}, {"$set": {"status": "Stopped", "error": "Seed data"}})
        await db.chase_invoices.update_many({"client_id": uid}, {"$set": {"status": "Paused"}})
