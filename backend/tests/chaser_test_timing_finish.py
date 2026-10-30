# Continuation: mark the TEST-TT invoice paid, verify remaining steps Stopped and no more sends, then turn test timing off and clean up.
import os
import time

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
try:
    for inv in db.chase_invoices.find({"invoice_number": {"$regex": "^TEST-TT"}}):
        iid = inv["_id"]
        p = ns.post(f"{B}/api/portal/chaser/{iid}/status", json={"action": "paid"}).json()
        print("after paid", p["status"], [(s["step"], s["status"], s["error"]) for s in p["steps"]], flush=True)
        before = sum(1 for s in p["steps"] if s["status"] == "Sent")
        time.sleep(80)
        st = ns.get(f"{B}/api/portal/chaser/{iid}").json()["steps"]
        after = sum(1 for s in st if s["status"] == "Sent")
        print("final", [(s["step"], s["status"]) for s in st], "NO_SEND_AFTER_PAID" if after == before else "BUG_SENT_AFTER_PAID", flush=True)
        db.chase_invoices.delete_one({"_id": iid})
        db.inv_sends.delete_many({"invoice_id": iid})
finally:
    r = adm.patch(f"{B}/api/admin/clients/{cid}/tools", json={"test_timing": False})
    print("timing off", r.status_code, db.users.find_one({"_id": cid}).get("test_timing"), flush=True)
