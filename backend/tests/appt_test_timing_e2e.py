# Appointment Reminders test-timing E2E: 3h-ahead manual appt -> 24h Skipped, 2h Scheduled ~1min then Sent. Turns test timing off after.
import time
from datetime import datetime, timedelta, timezone

import requests

BASE = [ln.split("=", 1)[1].strip() for ln in open("/app/frontend/.env") if ln.startswith("REACT_APP_BACKEND_URL=")][0].rstrip("/") + "/api"
NS = "user_ec9c6b94c866"


def login(e, p):
    s = requests.Session()
    s.headers["Authorization"] = "Bearer " + s.post(f"{BASE}/auth/login", json={"email": e, "password": p}).json()["access_token"]
    return s


adm = login("admin@fieldwork.co", "Fieldwork-Admin-2026")
maya = login("maya@northsidedental.co", "Northside-Demo-2026")
aid = None
try:
    print("tt on", adm.patch(f"{BASE}/admin/clients/{NS}/tools", json={"test_timing": True}).status_code)
    start = (datetime.now(timezone.utc) + timedelta(hours=3)).strftime("%Y-%m-%dT%H:%M:00Z")
    r = maya.post(f"{BASE}/portal/appointments", json={"customer_name": "TEST Timing", "customer_email": "delivered+timing@resend.dev", "start": start})
    j = r.json()
    aid = j["id"]
    print("created", r.status_code, [(x["offset"], x["status"], x["due_at"]) for x in j["reminders"]], "now", datetime.now(timezone.utc).isoformat())
    for i in range(16):
        time.sleep(15)
        a = [x for x in maya.get(f"{BASE}/portal/appointments").json() if x["id"] == aid][0]
        print(i, a["status"], [(x["offset"], x["status"], x["sent_at"], x["error"]) for x in a["reminders"]])
        if any(x["status"] in ("Sent", "Failed") for x in a["reminders"]):
            break
finally:
    print("tt off", adm.patch(f"{BASE}/admin/clients/{NS}/tools", json={"test_timing": False}).status_code)
    if aid:
        print("delete", maya.delete(f"{BASE}/portal/appointments/{aid}").status_code)
