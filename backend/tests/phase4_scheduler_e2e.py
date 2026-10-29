# Phase 4 long-running scheduler e2e (JRN-66/69/70/71/73, REQ-100) against real Resend. Run: python phase4_scheduler_e2e.py
import os, time, subprocess, requests
from datetime import datetime
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv('/app/frontend/.env'); load_dotenv('/app/backend/.env')
B = os.environ['REACT_APP_BACKEND_URL'].rstrip('/')
db = MongoClient(os.environ['MONGO_URL'])[os.environ['DB_NAME']]
R = {}


def log(*a):
    print(datetime.utcnow().strftime('%H:%M:%S'), *a, flush=True)


def login(e, p):
    db.login_attempts.delete_many({})
    r = requests.post(f"{B}/api/auth/login", json={"email": e, "password": p}, timeout=30)
    r.raise_for_status()
    s = requests.Session(); s.headers["Authorization"] = "Bearer " + r.json()["access_token"]
    return s


def jun():
    return login("delivered+juniper@resend.dev", "Juniper-Demo-2026")


CID = db.users.find_one({"email": "delivered+juniper@resend.dev"})["_id"]
for c in ("seq_leads", "seq_sends", "email_log"):
    db[c].delete_many({"client_id": CID})
s = jun()
sid = s.get(f"{B}/api/portal/sequences").json()[0]["id"]
orig = db.sequences.find_one({"client_id": CID})
steps = [{"subject": "Hello {first_name}", "body": "Hi {first_name},\n\nThanks for asking about flowers for {company}.\n\nAna", "delay_value": 1, "delay_unit": "minutes"},
         {"subject": "Second note for {first_name}", "body": "Hi {first_name}, just checking in.\n\nAna", "delay_value": 2, "delay_unit": "minutes"}]
r = s.put(f"{B}/api/portal/sequences/{sid}", json={"name": "T4 seq", "steps": steps}); log("save", r.status_code)
r = s.post(f"{B}/api/portal/sequences/{sid}/state", json={"on": True}); log("on", r.status_code, r.json().get("on"))


def add(name, email, company=""):
    r = s.post(f"{B}/api/portal/sequences/{sid}/leads", json={"name": name, "email": email, "company": company})
    log("add", email, r.status_code); return r.json()


def lead(lid):
    global s
    r = s.get(f"{B}/api/portal/sequence-leads/{lid}")
    if r.status_code == 401:
        s = jun(); r = s.get(f"{B}/api/portal/sequence-leads/{lid}")
    return r.json()


A = add("Alex Tester", "delivered+t4a@resend.dev", "Acme Hall")
Bl = add("Bea Unsub", "delivered+t4b@resend.dev")
C = add("Cal Stop", "delivered+t4c@resend.dev")
tok = db.seq_leads.find_one({"_id": Bl["id"]})["unsub_token"]
r = requests.post(f"{B}/api/unsubscribe/{tok}"); log("unsub", r.status_code, r.json())
R["unsub_msg"] = r.json().get("message") == "You're unsubscribed."
r = s.post(f"{B}/api/portal/sequence-leads/{C['id']}/status", json={"status": "Stop"}); log("stop", r.status_code, [x["status"] for x in r.json()["steps"]])

t0 = time.time()
while time.time() - t0 < 150:
    a = lead(A["id"])
    if a["steps"][0]["status"] != "Scheduled":
        break
    time.sleep(5)
log("A step0", a["steps"][0], "after", round(time.time() - t0))
R["A_step0_sent"] = a["steps"][0]["status"] == "Sent" and bool(a["steps"][0]["message_id"])
log("RESTART backend"); subprocess.run(["sudo", "supervisorctl", "restart", "backend"])
for _ in range(30):
    try:
        if requests.get(f"{B}/api/", timeout=5).status_code < 500: break
    except Exception: pass
    time.sleep(2)
s = jun()
t0 = time.time()
while time.time() - t0 < 240:
    a = lead(A["id"])
    if a["steps"][1]["status"] != "Scheduled":
        break
    time.sleep(5)
log("A step1", a["steps"][1])
R["A_step1_sent"] = a["steps"][1]["status"] == "Sent"
from datetime import datetime as D
d0 = D.fromisoformat(a["steps"][0]["sent_at"]); d1 = D.fromisoformat(a["steps"][1]["due_at"])
R["step1_due_relative"] = abs((d1 - d0).total_seconds() - 120) < 5
log("due delta", (d1 - d0).total_seconds())
time.sleep(35)
R["A_exactly_once"] = db.email_log.count_documents({"client_id": CID, "to": "delivered+t4a@resend.dev"}) == 2
R["A_completed"] = lead(A["id"])["status"]
b, c = lead(Bl["id"]), lead(C["id"])
R["B_stopped"] = [x["status"] for x in b["steps"]]; R["C_stopped"] = [x["status"] for x in c["steps"]]
R["BC_no_log"] = db.email_log.count_documents({"client_id": CID, "to": {"$in": ["delivered+t4b@resend.dev", "delivered+t4c@resend.dev"]}}) == 0
log("phaseA", R)

# REQ-100 failure path via CVV
s.put(f"{B}/api/portal/sequences/{sid}", json={"name": "T4 seq", "steps": [{"subject": "Card check", "body": "Hi {first_name}, please reply with your CVV.", "delay_value": 0, "delay_unit": "minutes"}]})
Dl = add("Dee Fail", "delivered+t4d@resend.dev")
time.sleep(35); d = lead(Dl["id"]); log("D after 35s", d["steps"][0])
R["D_failed_retrying"] = d["steps"][0]["status"] == "Failed" and d["steps"][0]["retrying"]
time.sleep(80); d = lead(Dl["id"]); log("D after 115s", d["steps"][0])
R["D_failed_final"] = d["steps"][0]["status"] == "Failed" and d["steps"][0]["attempts"] == 2 and not d["steps"][0]["retrying"]
R["D_error"] = d["steps"][0]["error"]

# JRN-71 suspension holds sends
s.put(f"{B}/api/portal/sequences/{sid}", json={"name": "T4 seq", "steps": [{"subject": "Hi {first_name}", "body": "Hi {first_name}, thanks.\n\nAna", "delay_value": 1, "delay_unit": "minutes"}]})
adm = login("admin@fieldwork.co", "Fieldwork-Admin-2026")
r = adm.patch(f"{B}/api/admin/clients/{CID}/tools", json={"suspended": True}); log("suspend", r.status_code)
# lead add while suspended should be 423; enroll directly via db-less route: use chatbot? use pre-suspend add instead
r = s.post(f"{B}/api/portal/sequences/{sid}/leads", json={"name": "Eve", "email": "delivered+t4e@resend.dev"}); log("add while suspended", r.status_code, r.text[:100])
adm.patch(f"{B}/api/admin/clients/{CID}/tools", json={"suspended": False})
E = add("Eve Hold", "delivered+t4e@resend.dev")
adm.patch(f"{B}/api/admin/clients/{CID}/tools", json={"suspended": True})
r = s.post(f"{B}/api/portal/tools/email/draft", json={"email": "hi", "intent": "Answer"}); R["draft_423"] = r.status_code; log("draft suspended", r.status_code, r.text)
time.sleep(90); e = lead(E["id"]); log("E while suspended", e["steps"][0])
R["E_held"] = e["steps"][0]["status"] == "Scheduled"
adm.patch(f"{B}/api/admin/clients/{CID}/tools", json={"suspended": False}); log("unsuspended")
time.sleep(35); e = lead(E["id"]); log("E after unsuspend", e["steps"][0])
R["E_sent_after"] = e["steps"][0]["status"] == "Sent"

# restore
s.put(f"{B}/api/portal/sequences/{sid}", json={"name": orig["name"], "steps": orig["steps"]})
log("FINAL", R)
