# Cleanup helper: delete maya's TEST_ appointments created in this run (by id) and show booking state
import os, requests
B = os.environ["REACT_APP_BACKEND_URL"].rstrip("/")
s = requests.Session()
s.headers["Authorization"] = "Bearer " + s.post(f"{B}/api/auth/login", json={"email": "maya@northsidedental.co", "password": "Northside-Demo-2026"}).json()["access_token"]
rows = s.get(f"{B}/api/portal/appointments").json()
mine = [a for a in rows if a["customer_name"] in ("TEST_Alice", "TEST_Bob", "TEST_NoEmail", "TEST_WebhookUser")]
for a in mine:
    print(a["id"], a["customer_name"], a.get("source"), s.delete(f"{B}/api/portal/appointments/{a['id']}").status_code)
print("bookings:", {k: v["connected"] for k, v in s.get(f"{B}/api/portal/appointments/bookings").json().items()})
print("google:", s.get(f"{B}/api/portal/appointments/google").json())
print("left TEST_:", [a["customer_name"] for a in s.get(f"{B}/api/portal/appointments").json() if a["customer_name"].startswith("TEST_")])
