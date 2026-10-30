# Helper: create (or cleanup) a verified trial user for UI tests. Usage: python p15_trial_user.py create|cleanup
import os, sys, uuid, hashlib, secrets
from datetime import datetime, timezone, timedelta
import requests
from dotenv import load_dotenv
from pymongo import MongoClient
load_dotenv("/app/frontend/.env"); load_dotenv("/app/backend/.env")
B = os.environ["REACT_APP_BACKEND_URL"].rstrip("/")
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
if sys.argv[1] == "create":
    email = f"delivered+p15ui{uuid.uuid4().hex[:6]}@resend.dev"
    s = requests.Session()
    r = s.post(f"{B}/api/auth/register", json={"name": "TEST P15 UI", "company": "TEST_P15UI Co", "email": email, "password": "Test-P15-Pass-2026"})
    assert r.status_code == 201, r.text
    uid = db.users.find_one({"email": email})["_id"]
    t = secrets.token_urlsafe(16); now = datetime.now(timezone.utc)
    db.email_verifications.insert_one({"token_hash": hashlib.sha256(t.encode()).hexdigest(), "user_id": uid, "created_at": now, "expires_at": now + timedelta(hours=24), "used_at": None})
    assert s.post(f"{B}/api/auth/verify", json={"token": t}).status_code == 200
    print(email)
else:
    for u in db.users.find({"email": {"$regex": r"^delivered\+p15"}}):
        for c in ("payment_transactions", "tool_history", "email_verifications"):
            db[c].delete_many({"user_id": u["_id"]})
        db.trial_claims.delete_many({"user_id": u["_id"]})
        db.users.delete_one({"_id": u["_id"]})
        print("deleted", u["email"])
    print("claims left matching p15:", db.trial_claims.count_documents({"$or": [{"email": {"$regex": "p15"}}, {"normalized": {"$regex": "p15"}}]}))
