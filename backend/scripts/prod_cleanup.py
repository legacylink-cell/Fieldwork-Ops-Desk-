"""Remove test/demo data. Dry run by default; pass --apply to delete. Idempotent.

  python scripts/prod_cleanup.py            # dry run: counts only
  python scripts/prod_cleanup.py --apply    # delete
  python scripts/prod_cleanup.py --apply --all-pre-launch   # also wipe every lead, report, log and checkout record
                                                            # (keeps catalog, sample report, owner admin). Only before real customers exist.
"""
import os
import re
import sys
from pathlib import Path

from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

TEST_EMAIL = re.compile(r"(tscheck|@example\.com$|\.example$|@resend\.dev$|@fieldwork\.co$|@x\.com$)", re.I)
DEMO_KEYS = ("ADMIN_EMAIL", "DEMO_CLIENT_EMAIL", "NORTHSIDE_EMAIL", "BRIGHTLINE_EMAIL", "JUNIPER_EMAIL")
KEEP = {"catalog", "stripe_config"}
OWNER_FIELDS = ("client_id", "user_id")
ID_KEYED = ("appt_settings", "ops_settings", "triage_settings", "inv_settings", "ops_seed", "crm_conn")
PURE_TEST = ("test_feeds", "ops_seed", "demo_bots", "demo_runs", "login_attempts", "verify_requests", "reset_requests", "oauth_states")
EMAIL_FIELDS = ("email", "to", "recipient", "from", "from_email", "customer_email", "_id")


def main(apply: bool, everything: bool):
    db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
    owner = os.environ["OWNER_ADMIN_EMAIL"].lower()
    demo = {os.environ[k].lower() for k in DEMO_KEYS if os.environ.get(k)} - {owner}
    users = list(db.users.find({"email": {"$ne": owner}}, {"email": 1}))
    gone = [u["_id"] for u in users if u["email"].lower() in demo or TEST_EMAIL.search(u["email"])]
    gone_emails = [u["email"] for u in users if u["_id"] in set(gone)]
    plan = {"users": {"_id": {"$in": gone}}}
    keep_ids = [u["_id"] for u in db.users.find({}, {"_id": 1}) if u["_id"] not in set(gone)]
    test_mail = {"$regex": TEST_EMAIL.pattern, "$options": "i"}
    for c in db.list_collection_names():
        if c in KEEP or c == "users":
            continue
        if everything and c != "reports":
            plan[c] = {}
            continue
        if c in PURE_TEST:
            plan[c] = {}
        elif c in ID_KEYED:
            plan[c] = {"_id": {"$nin": keep_ids}}
        elif c == "reports":
            plan[c] = {"sample": {"$ne": True}} if everything else None
        elif c == "counters" or c == "triage_digests":
            plan[c] = {"_id": {"$regex": "|".join(re.escape(i) for i in gone) or "^$"}} if gone else None
        else:
            sample = db[c].find_one() or {}
            ors = [{f: {"$exists": True, "$nin": keep_ids}} for f in OWNER_FIELDS if f in sample]
            ors += [{f: test_mail} for f in EMAIL_FIELDS if f in sample]
            if c == "leads":
                ors.append({"attempt_id": {"$regex": "^seed-"}})
            if c in ("triage_unmatched", "triage_msgs"):
                ors.append({"source": "test"})
            plan[c] = {"$or": ors} if ors else None
    if not everything:
        # Reports produced by deleted test leads.
        rids = [r for r in db.leads.distinct("report_id", plan.get("leads") or {"_id": None}) if r]
        plan["reports"] = {"_id": {"$in": rids}, "sample": {"$ne": True}}
    plan["stripe_config"] = {"_id": {"$regex": ":test$"}}
    print(f"Database: {os.environ['DB_NAME']}  mode: {'APPLY' if apply else 'DRY RUN'}{' (all pre-launch data)' if everything else ''}")
    print(f"Test/demo users: {len(gone)} (e.g. {', '.join(gone_emails[:5])})")
    total = 0
    for c, q in sorted(plan.items()):
        if q is None:
            continue
        n = db[c].count_documents(q)
        if n:
            total += n
            print(f"  {c:24} {n}")
            if apply:
                db[c].delete_many(q)
    print(f"Total documents {'deleted' if apply else 'to delete'}: {total}")
    print(f"Kept: catalog {db.catalog.count_documents({})}, sample reports {db.reports.count_documents({'sample': True})}, "
          f"owner admin {'present' if db.users.find_one({'email': owner}) else 'MISSING (created on next startup)'}")


if __name__ == "__main__":
    main("--apply" in sys.argv, "--all-pre-launch" in sys.argv)
