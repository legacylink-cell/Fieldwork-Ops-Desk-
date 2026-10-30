"""Test/demo data removal. Always keeps the owner admin, the catalog and the sample report."""
import os
import re

TEST_EMAIL = re.compile(r"(tscheck|@example\.com$|\.example$|@resend\.dev$|@fieldwork\.co$|@x\.com$)", re.I)
DEMO_KEYS = ("ADMIN_EMAIL", "DEMO_CLIENT_EMAIL", "NORTHSIDE_EMAIL", "BRIGHTLINE_EMAIL", "JUNIPER_EMAIL")
KEEP = {"catalog", "stripe_config", "users", "reports"}
OWNER_FIELDS = ("client_id", "user_id")
ID_KEYED = ("appt_settings", "ops_settings", "triage_settings", "inv_settings", "crm_conn")
PURE_TEST = ("test_feeds", "ops_seed", "demo_bots", "demo_runs", "login_attempts", "verify_requests", "reset_requests", "oauth_states")
EMAIL_FIELDS = ("email", "to", "recipient", "from", "from_email", "customer_email", "_id")


REMAINING = ("leads", "touchpoints", "lead_meta", "requests", "messages", "email_log", "conversations", "triage_msgs", "quotes", "chase_invoices",
             "appointments", "crm_records", "trial_claims", "payment_transactions")


def remaining(db, owner: str) -> dict:
    out = {"users": db.users.count_documents({"email": {"$ne": owner}}),
           "clients": db.users.count_documents({"role": "client"}),
           "reports": db.reports.count_documents({"sample": {"$ne": True}})}
    return out | {c: db[c].count_documents({}) for c in REMAINING}


def run(db, apply: bool = False, everything: bool = False) -> dict:
    """db is a sync pymongo Database. Returns counts per collection (deleted when apply=True)."""
    owner = os.environ["OWNER_ADMIN_EMAIL"].lower()
    demo = {os.environ[k].lower() for k in DEMO_KEYS if os.environ.get(k)} - {owner}
    users = list(db.users.find({"email": {"$ne": owner}}, {"email": 1}))
    gone = {u["_id"] for u in users if everything or u["email"].lower() in demo or TEST_EMAIL.search(u["email"])}
    keep_ids = [u["_id"] for u in db.users.find({}, {"_id": 1}) if u["_id"] not in gone]
    test_mail = {"$regex": TEST_EMAIL.pattern, "$options": "i"}
    plan = {"users": {"_id": {"$in": list(gone)}, "email": {"$ne": owner}}}
    for c in db.list_collection_names():
        if c in KEEP:
            continue
        if everything or c in PURE_TEST:
            plan[c] = {}
        elif c in ID_KEYED:
            plan[c] = {"_id": {"$nin": keep_ids}}
        elif c in ("counters", "triage_digests"):
            if gone:
                plan[c] = {"_id": {"$regex": "|".join(re.escape(i) for i in gone)}}
        else:
            sample = db[c].find_one() or {}
            ors = [{f: {"$exists": True, "$nin": keep_ids}} for f in OWNER_FIELDS if f in sample]
            ors += [{f: test_mail} for f in EMAIL_FIELDS if f in sample]
            if c == "leads":
                ors.append({"attempt_id": {"$regex": "^seed-"}})
            if c in ("triage_unmatched", "triage_msgs"):
                ors.append({"source": "test"})
            if ors:
                plan[c] = {"$or": ors}
    if everything:
        plan["reports"] = {"sample": {"$ne": True}}
    else:
        rids = [r for r in db.leads.distinct("report_id", plan.get("leads") or {"_id": None}) if r]
        plan["reports"] = {"_id": {"$in": rids}, "sample": {"$ne": True}}
    plan["stripe_config"] = {"_id": {"$regex": ":test$"}}
    counts = {}
    for c, q in sorted(plan.items()):
        n = db[c].count_documents(q)
        if n:
            counts[c] = n
    if apply:
        for c in counts:
            db[c].delete_many(plan[c])
    return {"counts": counts, "total": sum(counts.values()), "applied": apply, "mode": "full" if everything else "default",
            "remaining": remaining(db, owner),
            "examples": sorted(u["email"] for u in users if u["_id"] in gone)[:8],
            "kept": {"catalog": db.catalog.count_documents({}), "sample_reports": db.reports.count_documents({"sample": True}),
                     "owner_admin": bool(db.users.find_one({"email": owner}, {"_id": 1}))}}
