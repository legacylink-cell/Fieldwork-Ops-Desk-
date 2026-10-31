"""Test data removal. Only records explicitly marked as test are removed, real-looking accounts are always kept,
and every removed document goes to a 30-day trash first. The full reset exists only outside production."""
import os
import uuid
from datetime import datetime, timezone

SEED_EMAILS = ("admin@fieldwork.co", "tom@haldenandsons.co", "maya@northsidedental.co", "sam@brightlinebikes.co",
               "delivered+juniper@resend.dev")
KEEP = {"catalog", "stripe_config", "users", "reports", "trash", "deploy_log", "safety_log"}
OWNER_FIELDS = ("client_id", "user_id")
ID_KEYED = ("appt_settings", "ops_settings", "triage_settings", "inv_settings", "crm_conn")
TEST_ONLY = ("test_feeds", "ops_seed")
REMAINING = ("leads", "touchpoints", "lead_meta", "requests", "messages", "email_log", "conversations", "triage_msgs", "quotes", "chase_invoices",
             "appointments", "crm_records", "trial_claims", "payment_transactions")


def is_prod() -> bool:
    return os.environ.get("APP_ENV", "preview").strip().lower() == "production"


def remaining(db, owner: str) -> dict:
    out = {"users": db.users.count_documents({"email": {"$ne": owner}}),
           "clients": db.users.count_documents({"role": "client"}),
           "reports": db.reports.count_documents({"sample": {"$ne": True}})}
    return out | {c: db[c].count_documents({}) for c in REMAINING}


def test_reason(u: dict):
    """Why this account counts as test data, or None. Never based on email patterns or env values."""
    if u.get("is_test"):
        return "marked as test"
    if u["email"].lower() in SEED_EMAILS:
        return "old seed account"
    if u.get("created_env") and u["created_env"] != "production":
        return f"created in {u['created_env']}"
    return None


def real_reasons(db, u: dict) -> list:
    r = []
    if u.get("email_verified"):
        r.append("verified email")
    if u.get("last_login_at"):
        r.append("has signed in")
    if u.get("trial"):
        r.append("trial")
    if u.get("free_access"):
        r.append("free access")
    if any((t or {}).get("status") in ("active", "canceling", "past_due") for t in (u.get("tools") or {}).values() if isinstance(t, dict)):
        r.append("paid tool")
    if u.get("stripe_customer_id") or db.payments.find_one({"$or": [{"client_id": u["_id"]}, {"email": u["email"]}]}, {"_id": 1}) \
            or db.payment_transactions.find_one({"$or": [{"user_id": u["_id"]}, {"client_id": u["_id"]}, {"email": u["email"]}]}, {"_id": 1}):
        r.append("payment")
    if db.touchpoints.find_one({"email": u["email"]}, {"_id": 1}):
        r.append("lead touchpoint")
    return r


def run(db, apply: bool = False, everything: bool = False, by: str = None) -> dict:
    """db is a sync pymongo Database. Returns the exact plan (and applies it as a soft delete when apply=True)."""
    if everything and is_prod():
        raise PermissionError("The full reset is not available in production")
    owner = os.environ["OWNER_ADMIN_EMAIL"].lower()
    users = list(db.users.find({"email": {"$ne": owner}}))
    remove, kept = [], []
    for u in users:
        why = "full reset" if everything else test_reason(u)
        if not why:
            continue
        real = [] if everything else real_reasons(db, u)
        row = {"email": u["email"], "company": u.get("company") or "", "reason": why}
        (kept if real else remove).append(row | ({"kept_because": real} if real else {}))
    gone = {u["_id"] for u in users if u["email"] in {r["email"] for r in remove}}
    plan = {"users": {"_id": {"$in": list(gone)}, "email": {"$ne": owner}}}
    for c in db.list_collection_names():
        if c in KEEP:
            continue
        if everything or c in TEST_ONLY:
            plan[c] = {}
            continue
        ors = [{"is_test": True}]
        if c in ID_KEYED and gone:
            ors.append({"_id": {"$in": list(gone)}})
        if gone:
            ors += [{f: {"$in": list(gone)}} for f in OWNER_FIELDS]
        if c == "leads":
            ors.append({"attempt_id": {"$regex": "^seed-"}})
        if c in ("triage_unmatched", "triage_msgs"):
            ors.append({"source": "test"})
        plan[c] = {"$or": ors}
    if everything:
        plan["reports"] = {"sample": {"$ne": True}}
    else:
        rids = [r for r in db.leads.distinct("report_id", plan.get("leads") or {"_id": None}) if r]
        plan["reports"] = {"_id": {"$in": rids}, "sample": {"$ne": True}}
    counts = {}
    for c, q in sorted(plan.items()):
        n = db[c].count_documents(q)
        if n:
            counts[c] = n
    mode = "full" if everything else "default"
    if apply and counts:
        batch, now = uuid.uuid4().hex, datetime.now(timezone.utc)
        for c in counts:
            docs = list(db[c].find(plan[c]))
            for i in range(0, len(docs), 500):
                db.trash.insert_many([{"coll": c, "doc": d, "batch": batch, "deleted_at": now, "mode": mode, "by": by} for d in docs[i:i + 500]])
            db[c].delete_many({"_id": {"$in": [d["_id"] for d in docs]}})
        db.safety_log.insert_one({"at": now.isoformat(), "event": "cleanup", "mode": mode, "by": by, "batch": batch, "counts": counts,
                                  "emails": sorted(r["email"] for r in remove)})
    return {"counts": counts, "total": sum(counts.values()), "applied": apply, "mode": mode,
            "remove_accounts": sorted(remove, key=lambda r: r["email"]), "kept_real": sorted(kept, key=lambda r: r["email"]),
            "remaining": remaining(db, owner), "examples": sorted(r["email"] for r in remove)[:8],
            "kept": {"catalog": db.catalog.count_documents({}), "sample_reports": db.reports.count_documents({"sample": True}),
                     "owner_admin": bool(db.users.find_one({"email": owner}, {"_id": 1}))}}
