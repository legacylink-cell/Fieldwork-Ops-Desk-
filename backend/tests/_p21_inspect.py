import os, sys
sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv
load_dotenv("/app/backend/.env")
from pymongo import MongoClient
import stripe
from stripe_bootstrap import active_key
stripe.api_key = active_key()[0]
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
print("pricing", db.pricing.find_one({"_id": "current"}))
for p in db.price_changes.find():
    print("pc", p.get("email"), p.get("slug"), p.get("sub_id"), p.get("schedule_id"), p.get("status"), p.get("effective_at"), p.get("new_cents"))
for h in db.pricing_history.find().sort("at", -1).limit(4):
    print("hist", h["at"], h["choice"], h["changes"], h.get("affected"))
if len(sys.argv) > 1 and sys.argv[1] == "release":
    for p in db.price_changes.find({"status": "scheduled", "slug": "email-reply-drafter"}):
        try:
            stripe.SubscriptionSchedule.release(p["schedule_id"]); print("released", p["schedule_id"])
        except Exception as e:
            print("release fail", e)
        db.price_changes.delete_one({"_id": p["_id"]})
