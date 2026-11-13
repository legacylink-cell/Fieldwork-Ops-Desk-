"""Standalone tool catalog: monthly price per tool, plus an optional one-time done-for-you setup price ("setup")."""
from datetime import datetime, timezone

# Code defaults; pricing.load_pricing() replaces them in place with the stored admin values.
BUNDLE = {"coupon": "fw_bundle_15", "percent": 15, "min": 3}

TOOLS = [
    {"slug": "website-chatbot", "name": "Website Chatbot", "setup": 900, "monthly": 79, "built": True, "limits": {"chats": 2000, "domains": 3},
     "summary": "A chat assistant for your website that answers from the pages and FAQs you give it.",
     "points": ["Learns from your website pages and the FAQs you add", "Embeds on up to 3 websites with one snippet",
                "Collects name and email when a visitor wants a reply", "2,000 chats a month"]},
    {"slug": "email-reply-drafter", "name": "Email Reply Drafter", "setup": 300, "monthly": 29, "built": True, "limits": {},
     "summary": "Paste a customer email, pick what you want to say, get a reply in your voice to edit and copy.",
     "points": ["Drafts from the email you paste in", "Uses your brand voice and sign-off", "Edit, copy or regenerate", "Keeps your last 20 drafts"]},
    {"slug": "review-replies", "name": "Review Replies", "setup": 600, "monthly": 39, "built": True, "limits": {},
     "summary": "Paste a customer review and its star rating, get a reply ready to post.",
     "points": ["Works for Google, Facebook, Yelp and other review sites", "Apologetic and calm for low ratings",
                "Never promises refunds or offers you didn't make", "Edit, copy or regenerate"]},
    {"slug": "lead-follow-up", "name": "Lead Follow-up", "setup": 1200, "monthly": 79, "built": True, "limits": {"emails": 2000},
     "summary": "Sends your own 1 to 4 step email sequence to new leads, and stops when they reply or unsubscribe.",
     "points": ["Leads from your website chatbot join automatically when you switch it on, or add them by hand", "Write each step yourself or get a draft in your voice",
                "Stops by itself when a lead replies or unsubscribes, and forwards replies to you", "2,000 emails a month"]},
    {"slug": "quote-generator", "name": "Quote Generator", "setup": 2200, "monthly": 99, "built": True, "limits": {},
     "summary": "Describe a job and get a quote priced only from your own rate card, then send it as a branded page your customer can accept online.",
     "points": ["Lines come from your rate card; anything else is flagged for you to price", "Totals and tax worked out exactly, never guessed",
                "Branded quote page with PDF download, online accept or decline", "Optional reminders 3 and 7 days after sending"]},
    {"slug": "client-onboarding-docs", "name": "Client Onboarding Docs", "setup": 1400, "monthly": 49, "built": True, "limits": {},
     "summary": "Describe a service and get a welcome pack and intake form for new customers, then send it as a branded page they fill in online.",
     "points": ["Welcome letter, what to expect, checklist and FAQs in your voice", "Unknown facts left as marked blanks, never invented",
                "Editable intake form with required fields", "Saved as templates; see Sent, Opened and Completed", "PDF download and optional reminders at 2 and 5 days"]},
    {"slug": "invoice-chaser", "name": "Invoice Chaser", "setup": 1500, "monthly": 59, "built": True, "limits": {"reminders": 1000},
     "summary": "Add or import your unpaid invoices and it emails each customer polite reminders before and after the due date until they pay.",
     "points": ["Add invoices by hand or import a CSV", "5 reminders from 3 days before due to 21 days after, written in your voice",
                "Stops the moment you mark Paid, pause or dispute, or the customer says they've paid",
                "Dashboard of outstanding, overdue and aging", "1,000 reminders a month"]},
    {"slug": "appointment-reminders", "name": "Appointment Reminders", "setup": 900, "monthly": 49, "built": True, "limits": {"reminders": 1000},
     "summary": "Connect your calendar feed or add appointments yourself, and it emails each customer a reminder with Confirm and Reschedule links.",
     "points": ["Syncs a private Google, Outlook or Apple calendar link every 15 minutes, takes Cal.com and Calendly bookings directly, or add by hand or CSV",
                "Reminders 24 hours and 2 hours before by default, up to 3 at times you choose",
                "Times shown in your business timezone; moved events are rescheduled, removed ones canceled",
                "Customers confirm or ask to reschedule in one click; a reply pauses their reminders", "1,000 reminder emails a month"]},
    {"slug": "crm-data-entry", "name": "CRM Data Entry", "setup": 1800, "monthly": 89, "built": True, "limits": {"records": 1000},
     "summary": "Paste an email, note or call summary and get the contact, company, deal and next step as fields to check and save, then send them to HubSpot or Pipedrive.",
     "points": ["Only fills what the text actually says; the rest stays blank", "Built-in contact list with search, filters and CSV export",
                "Matches existing contacts by email: update or save as new", "Optional HubSpot or Pipedrive sync: contact, company, deal and next-step task",
                "1,000 records a month"]},
    {"slug": "weekly-ops-report", "name": "Weekly Ops Report", "setup": 1100, "monthly": 49, "built": True, "limits": {"reports": 1, "recipients": 3},
     "summary": "Every Monday at 8am your time, a branded email with last week's numbers from your Fieldwork tools and the change from the week before.",
     "points": ["Only the tools you use: chats, follow-ups, quotes, invoices, onboarding, appointments, CRM records, drafts and review replies",
                "Week-over-week change on every number, plus estimated hours saved", "A short summary and up to 3 notes written from those numbers",
                "Add your own numbers by CSV upload or a published sheet link", "Archive in your portal; send to you and up to 3 more people"]},
    {"slug": "support-triage", "name": "Support Triage", "setup": 2000, "monthly": 129, "built": True, "limits": {"emails": 2000},
     "summary": "Forward your support inbox to a private address and every email is sorted, summarized and given a draft reply in your voice for you to check and send.",
     "points": ["Categories: Urgent, Billing, Question, Complaint, Sales lead, Other, with priority", "Drafts use only your FAQs, website and business details; unknowns are marked [To confirm]",
                "Nothing is sent without your click; Send reply goes out with your business name", "Instant alerts for urgent emails and a daily 8am digest",
                "2,000 support emails a month"]},
]
REMOVED = ["social-scheduler"]
BY_SLUG = {t["slug"]: t for t in TOOLS}
BUILT = [t for t in TOOLS if t["built"]]
SELF_SERVE = {"email-reply-drafter", "review-replies", "lead-follow-up"}


def monthly_lookup(slug: str) -> str:
    return f"fw_tool_{slug.replace('-', '_')}_monthly"


def setup_lookup(slug: str) -> str:
    return f"fw_tool_{slug.replace('-', '_')}_setup"


def entitlement(doc: dict, slug: str) -> dict:
    return ((doc or {}).get("tools") or {}).get(slug) or {}


TRIAL_DAYS = 14
TRIAL_CAPS = {
    "website-chatbot": {"chats": 50, "domains": 1}, "email-reply-drafter": {"drafts": 10}, "review-replies": {"drafts": 10},
    "lead-follow-up": {"emails": 25}, "quote-generator": {"quotes": 3}, "client-onboarding-docs": {"packs": 2}, "invoice-chaser": {"invoices": 5},
    "appointment-reminders": {"reminders": 10}, "crm-data-entry": {"records": 10}, "weekly-ops-report": {"reports": 2}, "support-triage": {"emails": 20},
}
TRIAL_UNITS = {"website-chatbot": ("chats", "chats"), "email-reply-drafter": ("drafts", "drafts"), "review-replies": ("drafts", "replies"),
               "lead-follow-up": ("emails", "emails"), "quote-generator": ("quotes", "quotes"),
               "client-onboarding-docs": ("packs", "onboarding packs"), "invoice-chaser": ("invoices", "invoices"),
               "appointment-reminders": ("reminders", "reminder emails"), "crm-data-entry": ("records", "records"), "weekly-ops-report": ("reports", "reports"), "support-triage": ("emails", "support emails")}
PAID = ("active", "canceling")


def trial_running(doc: dict) -> bool:
    t = (doc or {}).get("trial") or {}
    return t.get("status") == "running" and (t.get("ends_at") or "") > datetime.now(timezone.utc).isoformat()


def free_access(doc: dict, slug: str):
    """Admin-granted free access ({"until": "YYYY-MM-DD" or None}) if it hasn't ended. Legacy comped tools count as lifetime."""
    f = ((doc or {}).get("free_access") or {}).get(slug)
    if f:
        u = f.get("until")
        return f if not u or u >= datetime.now(timezone.utc).date().isoformat() else None
    e = entitlement(doc, slug)
    return {"until": None, "legacy": True} if e.get("source") == "comp" and e.get("status") == "active" else None


def paid_by_client(doc: dict, slug: str) -> bool:
    e = entitlement(doc, slug)
    return e.get("source") == "stripe" and e.get("status") in PAID


def in_trial(doc: dict, slug: str) -> bool:
    """One shared clock on the user: every built tool not already paid for or free (tools shipped later join automatically)."""
    return (BY_SLUG[slug]["built"] and trial_running(doc) and entitlement(doc, slug).get("status") not in PAID + ("payment_issue",)
            and not free_access(doc, slug))


def tool_active(doc: dict, slug: str) -> bool:
    """Single gate for every tool: paid (incl. canceling inside the period), free access, or an unexpired trial."""
    return entitlement(doc, slug).get("status") in PAID or bool(free_access(doc, slug)) or in_trial(doc, slug)


def tool_limit(doc: dict, slug: str, key: str):
    """Usage cap for a tool: the trial cap while trialling, else the paid limit."""
    if in_trial(doc, slug) and key in TRIAL_CAPS.get(slug, {}):
        return TRIAL_CAPS[slug][key]
    return BY_SLUG[slug]["limits"].get(key)


def active_count(doc: dict) -> int:
    """Paid Stripe tools that will renew: canceling, comped and trial tools never count toward the bundle discount."""
    return sum(1 for e in ((doc or {}).get("tools") or {}).values() if e.get("status") == "active" and e.get("source") == "stripe")


# What Fieldwork does on the short done-for-you setup call. Keep in sync with frontend/src/lib/dfy.js.
DFY_ANALOGY = "Like flat-pack furniture: assemble it yourself for free, or have us build it for you."
DFY_STEPS = {
    "appointment-reminders": "We connect your calendar or booking tool and set your reminder times.",
    "lead-follow-up": "We write your follow-up sequence in your voice and connect your lead connector or form.",
    "invoice-chaser": "We import your unpaid invoices and set your reminder schedule.",
    "website-chatbot": "We add your site and FAQs and install the code snippet with you.",
    "crm-data-entry": "We connect HubSpot or Pipedrive and import your contacts.",
    "support-triage": "We set up email forwarding and your brand voice.",
    "email-reply-drafter": "We set up email forwarding and your brand voice.",
    "review-replies": "We set up email forwarding and your brand voice.",
    "quote-generator": "We enter your rate card.",
    "client-onboarding-docs": "We build your welcome pack and intake form.",
    "weekly-ops-report": "We set up your report settings and where the numbers come from."
}
