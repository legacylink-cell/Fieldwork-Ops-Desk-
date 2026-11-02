import os, sys
from datetime import datetime, timedelta, timezone
from dotenv import load_dotenv
load_dotenv("/app/backend/.env")
from pymongo import MongoClient
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
u = db.users.find_one({"email": "maya@northsidedental.co"})
if sys.argv[1] == "setup":
    db.ta_backup.replace_one({"_id": "ns_qg"}, {"_id": "ns_qg", "e": u["tools"]["quote-generator"]}, upsert=True)
    db.users.update_one({"_id": u["_id"]}, {"$set": {"tools.quote-generator": {"status": "active", "source": "stripe", "sub_id": "sub_TA_fake_p21",
                         "monthly_amount": 9900, "discounted": False, "coupon": None, "livemode": False, "period_end": int((datetime.now(timezone.utc) + timedelta(days=20)).timestamp())}}})
    db.price_changes.insert_one({"client_id": u["_id"], "slug": "quote-generator", "status": "scheduled", "new_cents": 10400, "old_cents": 9900,
                                 "effective_at": (datetime.now(timezone.utc) + timedelta(days=45)).isoformat(), "ta_test": True})
    print("setup done")
else:
    b = db.ta_backup.find_one({"_id": "ns_qg"})
    db.users.update_one({"_id": u["_id"]}, {"$set": {"tools.quote-generator": b["e"]}})
    print("deleted pc", db.price_changes.delete_many({"ta_test": True}).deleted_count)
    db.ta_backup.delete_one({"_id": "ns_qg"})
    print("restored", db.users.find_one({"_id": u["_id"]})["tools"]["quote-generator"])
