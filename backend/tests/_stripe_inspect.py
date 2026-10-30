# Helper: inspect Tom's latest checkout session line items and his Stripe subscriptions (test mode)
import sys, os, stripe
from dotenv import load_dotenv
from pymongo import MongoClient
load_dotenv("/app/backend/.env")
sys.path.insert(0, "/app/backend"); from stripe_bootstrap import active_key; stripe.api_key = active_key()[0]
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
uid = sys.argv[1] if len(sys.argv) > 1 else "user_4e972a9de9af"
tx = db.payment_transactions.find_one({"user_id": uid}, sort=[("created_at", -1)])
if tx:
    li = stripe.checkout.Session.list_line_items(tx["session_id"])
    print("session", tx["session_id"], tx["tool"], [(l.description, l.amount_total, l.price.type) for l in li.data])
u = db.users.find_one({"_id": uid})
print("tools", u.get("tools"))
if u.get("stripe_customer_id"):
    for s in stripe.Subscription.list(customer=u["stripe_customer_id"], status="all", limit=20).data:
        print("sub", s.id, s.status, s.metadata.get("tool"), "cancel_at_end", s.cancel_at_period_end, "discounts", s.get("discounts"))
