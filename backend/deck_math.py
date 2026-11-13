"""Pitch deck numbers: per-tool presets and the same formulas as the public ROI calculator (frontend/src/lib/roi.js)."""
import math

from tool_catalog import BY_SLUG, BUNDLE, BUILT, TRIAL_DAYS

INDUSTRIES = ["Home services", "Clinics and studios", "Professional services", "Other"]

# What one "task" means for each tool, in plain words.
TASKS = {"website-chatbot": "website questions answered", "email-reply-drafter": "customer emails answered", "review-replies": "reviews answered",
         "lead-follow-up": "new leads followed up", "quote-generator": "quotes written", "client-onboarding-docs": "new clients onboarded",
         "invoice-chaser": "invoice reminders sent", "appointment-reminders": "appointment reminders sent", "crm-data-entry": "CRM records entered",
         "weekly-ops-report": "weekly reports put together", "support-triage": "support emails sorted"}

# (tasks a week for the whole team, minutes per task, automation share %), per industry in INDUSTRIES order. Editable estimates.
PRESETS = {
    "website-chatbot": [(25, 4, 50), (30, 4, 50), (15, 5, 40), (20, 4, 40)],
    "email-reply-drafter": [(30, 6, 50), (40, 5, 50), (60, 7, 50), (30, 6, 50)],
    "review-replies": [(5, 8, 60), (8, 6, 60), (3, 8, 60), (4, 8, 60)],
    "lead-follow-up": [(15, 10, 60), (10, 8, 60), (12, 12, 60), (10, 10, 60)],
    "quote-generator": [(10, 30, 50), (3, 20, 40), (6, 40, 40), (5, 30, 40)],
    "client-onboarding-docs": [(4, 30, 50), (12, 15, 50), (4, 45, 50), (4, 30, 50)],
    "invoice-chaser": [(20, 6, 70), (15, 6, 70), (15, 8, 70), (15, 6, 70)],
    "appointment-reminders": [(40, 3, 80), (120, 2, 80), (15, 3, 80), (30, 3, 80)],
    "crm-data-entry": [(15, 6, 60), (10, 5, 60), (30, 8, 60), (15, 6, 60)],
    "weekly-ops-report": [(1, 90, 70), (1, 90, 70), (1, 120, 70), (1, 90, 70)],
    "support-triage": [(30, 4, 50), (50, 3, 50), (40, 5, 50), (30, 4, 50)],
}

# How each tool connects, only methods the product actually has.
CONNECTS = {"website-chatbot": "One embed snippet on your site. It learns from the pages and FAQs you give it.",
            "email-reply-drafter": "Paste a customer email in your portal and get a draft in your voice to edit and copy.",
            "review-replies": "Paste a review and its star rating, get a reply ready to post on Google, Facebook or Yelp.",
            "lead-follow-up": "Leads from your website chatbot join on their own when you switch it on, or you add them by hand.",
            "quote-generator": "Priced only from the rate card you enter. Customers accept or decline on a branded page.",
            "client-onboarding-docs": "Send a branded link. New clients read the welcome pack and fill in the intake form online.",
            "invoice-chaser": "Add invoices by hand or import a CSV that most accounting software can export.",
            "appointment-reminders": "Syncs a private calendar link, Google Calendar, Cal.com or Calendly, or add by hand or CSV.",
            "crm-data-entry": "Paste a note and check the fields. Optional sync to HubSpot or Pipedrive.",
            "weekly-ops-report": "Built from your Fieldwork tools and emailed every Monday at 8am your time.",
            "support-triage": "Forward your support inbox to a private address. Nothing is sent without your click."}

# The "Sound familiar?" rows from the public problems table (frontend/src/lib/problems.js).
PROBLEMS = [("People pay me late", ["invoice-chaser"], "Sends polite payment reminders before and after the due date, and stops when they pay"),
            ("Customers no-show", ["appointment-reminders"], "Emails reminders with Confirm and Reschedule buttons"),
            ("Leads go cold", ["lead-follow-up", "website-chatbot"], "Answers website visitors and follows up with new leads by email"),
            ("Quoting takes forever", ["quote-generator"], "Builds quotes from your own price list that customers accept online"),
            ("Our inbox is drowning", ["support-triage", "email-reply-drafter"], "Sorts emails and drafts replies. You click send"),
            ("I never answer reviews", ["review-replies"], "Writes review responses in your voice"),
            ("New clients need paperwork", ["client-onboarding-docs"], "Welcome pack and intake form they fill in online"),
            ("Nobody updates the CRM", ["crm-data-entry"], "Turns an email or call note into a CRM record you check and save"),
            ("I don't know how the week went", ["weekly-ops-report"], "Monday 8am email with last week's numbers")]


def presets_for(industry: str) -> dict:
    i = INDUSTRIES.index(industry) if industry in INDUSTRIES else 3
    return {s: {"tasks": p[i][0], "minutes": p[i][1], "share": p[i][2]} for s, p in PRESETS.items()}


def catalog() -> list:
    return [{"slug": t["slug"], "name": t["name"], "summary": t["summary"], "setup": t["setup"], "monthly": t["monthly"], "task": TASKS[t["slug"]]} for t in BUILT]


def compute(inp: dict) -> dict:
    mode = inp.get("setup_mode") or "client"
    n = _compute(inp, "fieldwork" if mode == "fieldwork" else "client")
    n["setup_mode"] = mode
    if mode == "both":
        alt = _compute(inp, "fieldwork")
        n["alt"] = {k: alt[k] for k in ("setup", "breakeven_month", "net_12", "net_36", "roi_multiple", "paid_36", "ok", "payback_months")}
        n["alt"]["first_charge"] = alt["setup"] + alt["monthly"]
    return n


def _compute(inp: dict, who: str) -> dict:
    rate = float(inp["hourly_cost"])
    rows = []
    for p in inp["tools"]:
        t = BY_SLUG[p["slug"]]
        hours_week = p["tasks"] * p["minutes"] * (p["share"] / 100) / 60
        annual = hours_week * 52 * rate
        rows.append({"slug": t["slug"], "name": t["name"], "task": TASKS[t["slug"]], "tasks": p["tasks"], "minutes": p["minutes"], "share": p["share"],
                     "hours_week": hours_week, "hours_month": hours_week * 52 / 12, "savings_month": annual / 12,
                     "setup": t["setup"], "monthly": t["monthly"]})
    hours_week = sum(r["hours_week"] for r in rows)
    savings_month = sum(r["savings_month"] for r in rows)
    dfy_setup = sum(r["setup"] for r in rows)
    setup = dfy_setup if who == "fieldwork" else 0
    full = sum(r["monthly"] for r in rows)
    discounted = len(rows) >= BUNDLE["min"] and BUNDLE["percent"] > 0
    monthly = round(full * (100 - BUNDLE["percent"])) / 100 if discounted else full
    net = savings_month - monthly
    ok = net > 0
    months = list(range(1, 37))
    saved = [savings_month * m for m in months]
    paid = [setup + monthly * m for m in months]
    breakeven = next((m for m, s, c in zip(months, saved, paid) if s >= c), None) if ok else None
    weakest = sorted(rows, key=lambda r: r["savings_month"] - r["monthly"])
    return {"rows": rows, "dfy_setup": dfy_setup, "first_charge": setup + monthly, "hours_week": hours_week, "savings_month": savings_month, "savings_year": savings_month * 12,
            "setup": setup, "full_monthly": full, "monthly": monthly, "discounted": discounted, "percent": BUNDLE["percent"], "bundle_min": BUNDLE["min"],
            "net_month": net, "ok": ok, "payback_months": setup / net if ok else None, "breakeven_month": breakeven,
            "saved": saved, "paid": paid, "net_12": saved[11] - paid[11], "net_36": saved[35] - paid[35],
            "saved_36": saved[35], "paid_36": paid[35], "roi_multiple": saved[35] / paid[35] if paid[35] else 0,
            "waiting_month": net if ok else 0, "nothing_12": savings_month * 12, "trial_days": TRIAL_DAYS,
            "suggest_remove": [r["name"] for r in weakest if r["savings_month"] - r["monthly"] < 0][:2] or ([weakest[0]["name"]] if rows and not ok else [])}


def money(v: float, cents: bool = False) -> str:
    neg = v < 0
    s = f"${abs(v):,.2f}" if cents else f"${abs(round(v)):,.0f}"
    return f"minus {s}" if neg else s


def hours(v: float) -> str:
    r = round(v, 1)
    return f"{r:,.1f}".rstrip("0").rstrip(".") if r != int(r) else f"{int(r):,}"


def ceil_months(v):
    return math.ceil(v) if v else None
