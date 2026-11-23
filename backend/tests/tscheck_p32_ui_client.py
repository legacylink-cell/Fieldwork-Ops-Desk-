# Phase 32 UI helper: `setup` creates temp capture clients (one with CRM, one without); `cleanup` removes everything they created.
import os
import sys
from datetime import datetime, timezone

from dotenv import load_dotenv
from pymongo import MongoClient

sys.path.insert(0, "/app/backend")
load_dotenv("/app/backend/.env")
from auth import hash_password  # noqa: E402

db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
CAP = "capture.fieldwork.test"
PW = "Tscheck-P32ui-pass!"
U = {"crm": ("user_tscheckp32uicrm", f"tscheck-p32ui-owner@{CAP}", ["support-triage", "crm-data-entry"]),
     "nocrm": ("user_tscheckp32uinocrm", f"tscheck-p32ui-nocrm@{CAP}", ["support-triage"])}


def setup():
    now = datetime.now(timezone.utc).isoformat()
    for k, (uid, email, tools) in U.items():
        db.users.insert_one({"_id": uid, "email": email, "name": "Pat", "company": f"TEST_UI {k} Co", "role": "client", "password_hash": hash_password(PW),
                             "is_test": True, "created_env": "preview", "created_at": now, "email_verified": True,
                             "business": {"business_name": f"TEST_UI {k} Co", "timezone": "America/New_York"},
                             "tools": {t: {"status": "active", "source": "comp", "updated_at": now} for t in tools}})
        db.triage_settings.insert_one({"_id": uid, "tag": f"tscheckp32ui{k}", "alerts_on": False, "created_at": now})
    db.crm_records.insert_many([{"_id": f"tscheckp32ui-{i}", "client_id": U["crm"][0], "first_name": fn, "last_name": "Lee", "email": f"tscheck-p32ui-crm{i}@{CAP}",
                                 "company": "Acme", "created_at": now, "sync": {"status": "Synced", "provider": "HubSpot"} if i == 0 else {"status": "Not connected"}}
                                for i, fn in enumerate(["Dana", "Eli", ""])])


def cleanup():
    for uid, email, _ in U.values():
        db.users.delete_one({"_id": uid})
        db.triage_settings.delete_one({"_id": uid})
        for coll in ("triage_msgs", "triage_drafts", "triage_unsubs", "triage_unsub_links", "triage_send_log", "crm_records", "trash", "notifications", "trial_usage"):
            db[coll].delete_many({"client_id": uid})
        db.triage_answers.delete_many({"_id": {"$regex": f"^{uid}:"}})
    print("mail_capture removed:", db.mail_capture.delete_many({"$or": [{"to": {"$regex": f"tscheck-p32ui-.*@{CAP}"}}, {"bcc": {"$regex": f"tscheck-p32ui-.*@{CAP}"}}]}).deleted_count)


if __name__ == "__main__":
    {"setup": setup, "cleanup": cleanup}[sys.argv[1]]()
