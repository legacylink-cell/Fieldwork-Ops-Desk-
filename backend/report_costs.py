"""Audit report costs and the tool behind each audit task, from stored pricing. Same bundle rule as the ROI calculator."""
import math

from tool_catalog import BY_SLUG, BUNDLE

TASK_TOOL = {"leads": "lead-follow-up", "invoices": "invoice-chaser", "support_emails": "support-triage",
             "scheduling": "appointment-reminders", "data_entry": "crm-data-entry", "reporting": "weekly-ops-report"}
WEEKS_PER_MONTH = 52 / 12


def costs_for(opportunities: list) -> dict | None:
    rows, seen = [], set()
    for o in opportunities:
        slug = TASK_TOOL.get(o["task_key"])
        t = BY_SLUG.get(slug)
        if not t or slug in seen or not t.get("built"):
            continue
        seen.add(slug)
        rows.append({"slug": slug, "name": t["name"], "task_key": o["task_key"], "setup": t["setup"], "monthly": t["monthly"], "annual_usd": o["annual_usd"]})
    if not rows:
        return None
    dfy_setup = sum(r["setup"] for r in rows)
    full = sum(r["monthly"] for r in rows)
    discounted = len(rows) >= BUNDLE["min"] and BUNDLE["percent"] > 0
    monthly = round(full * (100 - BUNDLE["percent"])) / 100 if discounted else full
    annual = sum(r["annual_usd"] for r in rows)
    shared = {"tools": rows, "full_monthly": full, "monthly": monthly, "discounted": discounted, "percent": BUNDLE["percent"],
              "bundle_min": BUNDLE["min"], "annual_savings": annual, "dfy_setup": dfy_setup}
    return {**shared, "self": scenario(0, monthly, annual), "dfy": scenario(dfy_setup, monthly, annual)}


def scenario(setup: float, monthly: float, annual: float) -> dict:
    """Setup (0 for self-setup) and the first month are counted up front."""
    weekly = annual / 52
    payback = next((w for w in range(1, 53) if weekly * w >= setup + monthly * math.ceil(w / WEEKS_PER_MONTH)), None)
    return {"setup": setup, "first_charge": setup + monthly, "first_year_cost": setup + monthly * 12,
            "net_first_year": annual - setup - monthly * 12, "payback_weeks": payback}
