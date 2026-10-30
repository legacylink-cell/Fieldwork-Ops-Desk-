# Trial cap bypass check: deleting a draft quote/invoice/template frees trial allowance because caps count live docs
import os
import requests
from datetime import date, timedelta
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv("/app/backend/.env")
load_dotenv("/app/frontend/.env")
B = os.environ["REACT_APP_BACKEND_URL"].rstrip("/")
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
u = db.users.find_one({"email": {"$regex": "^delivered\\+test_b"}}, sort=[("created_at", -1)])
s = requests.Session()
s.headers["Authorization"] = "Bearer " + s.post(f"{B}/api/auth/login", json={"email": u["email"], "password": "Trial-Test-2026"}).json()["access_token"]
# invoices: cheap (no LLM). Add 5 not-due invoices, 6th should 402, delete one, then retry
due = (date.today() + timedelta(days=40)).isoformat()
ids = []
for n in range(5):
    r = s.post(f"{B}/api/portal/chaser", json={"customer_name": "T", "customer_email": "delivered+cap@resend.dev", "invoice_number": f"CAP-{n}", "amount": 10,
                                              "issue_date": date.today().isoformat(), "due_date": due})
    print("add", n, r.status_code)
    ids.append(r.json().get("id"))
r6 = s.post(f"{B}/api/portal/chaser", json={"customer_name": "T", "customer_email": "delivered+cap@resend.dev", "invoice_number": "CAP-5", "amount": 10,
                                           "issue_date": date.today().isoformat(), "due_date": due})
print("6th", r6.status_code, r6.text[:120])
print("delete", s.delete(f"{B}/api/portal/chaser/{ids[0]}").status_code)
r7 = s.post(f"{B}/api/portal/chaser", json={"customer_name": "T", "customer_email": "delivered+cap@resend.dev", "invoice_number": "CAP-6", "amount": 10,
                                           "issue_date": date.today().isoformat(), "due_date": due})
print("after delete", r7.status_code, "BYPASS" if r7.status_code == 201 else "capped")
db.chase_invoices.delete_many({"client_id": u["_id"]})
db.inv_sends.delete_many({"client_id": u["_id"]})
