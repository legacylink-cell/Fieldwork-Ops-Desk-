# Invoice Chaser test-timing E2E: steps send one per minute in order, Mark paid stops the rest. Run in background (~5 min).
import os
import time
import uuid
from datetime import date, timedelta

import requests
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv("/app/backend/.env")
load_dotenv("/app/frontend/.env")
B = os.environ["REACT_APP_BACKEND_URL"].rstrip("/")
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]


def login(e, p):
    s = requests.Session()
    r = s.post(f"{B}/api/auth/login", json={"email": e, "password": p})
    s.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
    return s


adm = login("admin@fieldwork.co", "Fieldwork-Admin-2026")
ns = login("maya@northsidedental.co", "Northside-Demo-2026")
cid = db.users.find_one({"email": "maya@northsidedental.co"})["_id"]
iid = None
try:
    r = adm.patch(f"{B}/api/admin/clients/{cid}/tools", json={"test_timing": True})
    print("timing on", r.status_code, flush=True)
    num = f"TEST-TT-{uuid.uuid4().hex[:4]}"
    r = ns.post(f"{B}/api/portal/chaser", json={"customer_name": "TEST Tim", "customer_email": "delivered+x@resend.dev", "invoice_number": num, "amount": 99,
                                               "issue_date": date.today().isoformat(), "due_date": (date.today() + timedelta(days=3)).isoformat()})
    inv = r.json()
    iid = inv["id"]
    print("created", r.status_code, [(s["step"], s["status"], s["due_at"]) for s in inv["steps"]], flush=True)
    t0 = time.time()
    while time.time() - t0 < 200:
        time.sleep(20)
        st = ns.get(f"{B}/api/portal/chaser/{iid}").json()["steps"]
        print(int(time.time() - t0), [(s["step"], s["status"], (s["sent_at"] or "")[11:19]) for s in st], flush=True)
        if sum(1 for s in st if s["status"] == "Sent") >= 3:
            break
    p = ns.post(f"{B}/api/portal/chaser/{iid}/status", json={"action": "paid"}).json()
    print("after paid", p["status"], [(s["step"], s["status"]) for s in p["steps"]], flush=True)
    sent_before = sum(1 for s in p["steps"] if s["status"] == "Sent")
    time.sleep(100)
    st = ns.get(f"{B}/api/portal/chaser/{iid}").json()["steps"]
    sent_after = sum(1 for s in st if s["status"] == "Sent")
    print("final", [(s["step"], s["status"]) for s in st], "NO_SEND_AFTER_PAID" if sent_after == sent_before else "BUG_SENT_AFTER_PAID", flush=True)
finally:
    r = adm.patch(f"{B}/api/admin/clients/{cid}/tools", json={"test_timing": False})
    print("timing off", r.status_code, db.users.find_one({"_id": cid}).get("test_timing"), flush=True)
    if iid:
        db.chase_invoices.delete_one({"_id": iid})
        db.inv_sends.delete_many({"invoice_id": iid})
    print("DONE", flush=True)
