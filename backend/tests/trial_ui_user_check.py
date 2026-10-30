# Helper: inspect / act on the UI trial user (delivered+test_ui1@resend.dev). Usage: python tests/trial_ui_user_check.py [cancel|state]
import os, sys, requests
from dotenv import load_dotenv
load_dotenv("/app/frontend/.env")
B = os.environ["REACT_APP_BACKEND_URL"].rstrip("/")
s = requests.Session()
s.headers["Authorization"] = "Bearer " + s.post(f"{B}/api/auth/login", json={"email": "delivered+test_ui1@resend.dev", "password": "Trial-Test-2026"}).json()["access_token"]
b = s.get(f"{B}/api/billing").json()
print({t["slug"]: (t["status"], t["source"], t["monthly_effective"]) for t in b["tools"]}, "discount", b["discount_active"], "count", b["active_count"])
t = s.get(f"{B}/api/portal/trial").json()
print("trial", t["status"], t["days_left"], [(m["slug"], m["used"], m["cap"]) for m in t["meters"]])
print("tools", s.get(f"{B}/api/portal/tools").json()["tools"])
if "cancel" in sys.argv:
    r = s.post(f"{B}/api/billing/tools/review-replies/cancel")
    print("cancel", r.status_code, [x["status"] for x in r.json()["tools"] if x["slug"] == "review-replies"])
if "resume-bad" in sys.argv:
    r = s.post(f"{B}/api/billing/tools/email-reply-drafter/resume")
    print("resume trial tool", r.status_code, r.text[:100])
