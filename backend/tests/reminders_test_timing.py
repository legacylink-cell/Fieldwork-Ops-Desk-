# Onboarding (2,5) and quote (3,7) reminders with admin test timing (days become minutes). Turns test timing off after.
import os
import time
import uuid
from datetime import datetime, timezone, timedelta, date

import requests
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv("/app/backend/.env")
load_dotenv("/app/frontend/.env")
B = os.environ["REACT_APP_BACKEND_URL"].rstrip("/")
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
s = requests.Session()
s.headers["Authorization"] = "Bearer " + s.post(f"{B}/api/auth/login", json={"email": "admin@fieldwork.co", "password": "Fieldwork-Admin-2026"}).json()["access_token"]
u = db.users.find_one({"email": "maya@northsidedental.co"})
cid = u["_id"]
t = db.onboarding_templates.find_one({"client_id": cid})
past = (datetime.now(timezone.utc) - timedelta(minutes=8)).isoformat()
sid, qid = uuid.uuid4().hex, uuid.uuid4().hex
try:
    print("timing on", s.patch(f"{B}/api/admin/clients/{cid}/tools", json={"test_timing": True}).status_code)
    db.onboarding_sends.insert_one({"_id": sid, "client_id": cid, "template_id": t["_id"], "name": t["name"], "pack": t["pack"], "form": t["form"],
                                    "customer": {"name": "TEST Rem", "email": "delivered+onbrem@resend.dev"}, "status": "Opened", "token": uuid.uuid4().hex,
                                    "reminders_on": True, "reminders_sent": [], "sent_at": past})
    db.quotes.insert_one({"_id": qid, "client_id": cid, "number": "Q-TREM", "status": "Sent", "customer": {"name": "TEST Rem", "email": "delivered+qrem@resend.dev"},
                          "job": "x", "lines": [{"id": "l1", "rate_id": None, "name": "x", "description": "", "unit": "", "qty": 1, "unit_price": 10, "custom": False}],
                          "currency": "USD", "tax_rate": 0, "valid_until": (date.today() + timedelta(days=5)).isoformat(), "terms": "", "reminders_on": True,
                          "reminders_sent": [], "token": uuid.uuid4().hex, "sent_at": past, "created_at": past})
    for i in range(5):
        time.sleep(20)
        print(i, "onb", db.onboarding_sends.find_one({"_id": sid})["reminders_sent"], "quote", db.quotes.find_one({"_id": qid})["reminders_sent"], flush=True)
finally:
    print("timing off", s.patch(f"{B}/api/admin/clients/{cid}/tools", json={"test_timing": False}).status_code, db.users.find_one({"_id": cid}).get("test_timing"))
    db.onboarding_sends.delete_one({"_id": sid})
    db.quotes.delete_one({"_id": qid})
