# Helper: post one signed Cal.com BOOKING_CREATED to maya's hook (leaves it for UI check; prints id)
import hashlib, hmac, json, os, uuid, requests
from datetime import datetime, timedelta, timezone
B = os.environ["REACT_APP_BACKEND_URL"].rstrip("/")
s = requests.Session()
s.headers["Authorization"] = "Bearer " + s.post(f"{B}/api/auth/login", json={"email": "maya@northsidedental.co", "password": "Northside-Demo-2026"}).json()["access_token"]
c = s.get(f"{B}/api/portal/appointments/bookings").json()["calcom"]
url = f"{B}/api/" + c["url"].split("/api/", 1)[1]
st = datetime.now(timezone.utc).replace(microsecond=0, second=0, minute=0) + timedelta(days=7)
raw = json.dumps({"triggerEvent": "BOOKING_CREATED", "payload": {"uid": "TEST_" + uuid.uuid4().hex, "title": "TEST_Webhook visit", "startTime": st.isoformat(),
      "endTime": (st + timedelta(minutes=30)).isoformat(), "attendees": [{"name": "TEST_WebhookUser", "email": "test_webhook@example.com"}]}}).encode()
r = requests.post(url, data=raw, headers={"Content-Type": "application/json", "X-Cal-Signature-256": hmac.new(c["secret"].encode(), raw, hashlib.sha256).hexdigest()})
print(r.status_code, r.text)
