# Standalone check for JRN-124 (3-day reminder sends once) with a quiet mail window. Run: python tests/trial_reminder_check.py
import os, time, subprocess, uuid
from datetime import datetime, timezone, timedelta
import requests
from dotenv import load_dotenv
from pymongo import MongoClient
load_dotenv("/app/backend/.env"); load_dotenv("/app/frontend/.env")
B = os.environ["REACT_APP_BACKEND_URL"].rstrip("/")
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
db.trial_claims.delete_many({})
email = f"delivered+test_rem{uuid.uuid4().hex[:5]}@resend.dev"
r = requests.post(f"{B}/api/auth/register", json={"name": "TEST Rem", "company": "TEST", "email": email, "password": "Trial-Test-2026"})
print("register", r.status_code)
tok = subprocess.check_output(["python", "/app/scripts/verify_token.py", email], text=True).strip()
print("verify", requests.post(f"{B}/api/auth/verify", json={"token": tok}).json())
a = requests.Session(); a.headers["Authorization"] = "Bearer " + a.post(f"{B}/api/auth/login", json={"email": "admin@fieldwork.co", "password": "Fieldwork-Admin-2026"}).json()["access_token"]
cid = db.users.find_one({"email": email})["_id"]
time.sleep(int(os.environ.get("QUIET", "60")))
print("set 2.9", a.post(f"{B}/api/admin/clients/{cid}/trial/ends-at", json={"ends_at": (datetime.now(timezone.utc) + timedelta(days=2.9)).isoformat()}).status_code)
for i in range(40):
    t = db.users.find_one({"_id": cid})["trial"]
    if "reminder_message_id" in t:
        break
    time.sleep(3)
print("after", i * 3, "s:", {k: t.get(k) for k in ("reminded", "reminder_message_id", "reminded_at")})
mid = t.get("reminder_message_id")
a.post(f"{B}/api/admin/clients/{cid}/trial/ends-at", json={"ends_at": (datetime.now(timezone.utc) + timedelta(days=2.8)).isoformat()})
time.sleep(35)
t2 = db.users.find_one({"_id": cid})["trial"]
print("resend-guard ok:", t2.get("reminder_message_id") == mid and t2.get("reminded_at") == t.get("reminded_at"))
print("CID", cid, email)
