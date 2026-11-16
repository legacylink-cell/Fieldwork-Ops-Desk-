# Helper for Phase 31 UI tests: `setup` creates a temp client + messages (prints JSON), `cleanup <sfx>` removes everything it created.
import json
import os
import sys
import uuid
from datetime import datetime, timezone

import requests
from dotenv import load_dotenv
from pymongo import MongoClient

sys.path.insert(0, "/app/backend")
load_dotenv("/app/backend/.env")
from auth import hash_password  # noqa: E402

BASE = [ln.split("=", 1)[1].strip() for ln in open("/app/frontend/.env") if ln.startswith("REACT_APP_BACKEND_URL=")][0].rstrip("/") + "/api"
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
CAP = "capture.fieldwork.test"


def adm():
    s = requests.Session()
    s.post(f"{BASE}/auth/login", json={"email": "admin@fieldwork.co", "password": "Fieldwork-Admin-2026"}).raise_for_status()
    return s


def raw(addr, subject, body, frm, extra=""):
    mid = f"tscheck-p31ui-{uuid.uuid4().hex[:10]}@{CAP}"
    return mid, (f"Message-ID: <{mid}>\r\nFrom: {frm}\r\nTo: {addr}\r\nDelivered-To: {addr}\r\n{extra}"
                 f"Subject: {subject}\r\nDate: Mon, 16 Nov 2026 09:00:00 -0500\r\nContent-Type: text/plain; charset=utf-8\r\n\r\n{body}\r\n")


def setup():
    sfx = uuid.uuid4().hex[:6]
    uid, pw, email = f"user_tscheckp31ui{sfx}", "Tscheck-P31ui-pass!", f"tscheck-p31-ui-{sfx}@{CAP}"
    tag = f"tscheckp31ui-{sfx}"
    addr = f"support+{tag}@fieldworkopsdesk.com"
    now = datetime.now(timezone.utc).isoformat()
    db.users.insert_one({"_id": uid, "email": email, "name": "Pat", "company": "Tscheck UI", "role": "client", "password_hash": hash_password(pw),
                         "is_test": True, "created_env": "preview", "created_at": now, "email_verified": True,
                         "business": {"business_name": "Tscheck UI", "timezone": "America/Los_Angeles"},
                         "tools": {"support-triage": {"status": "active", "source": "comp", "updated_at": now}}})
    db.triage_settings.insert_one({"_id": uid, "tag": tag, "alerts_on": False, "created_at": now})
    a = adm()
    out = {"sfx": sfx, "uid": uid, "email": email, "pw": pw, "addr": addr, "cust": f"tscheck-p31ui-cust-{sfx}@{CAP}", "fail": f"fail-p31ui-{sfx}@{CAP}"}
    orig, r = raw(addr, "Do you open on Saturdays?", "Hi, are you open this Saturday morning?", f"Casey Cust <{out['cust']}>")
    out["orig"], out["mid"] = orig, a.post(f"{BASE}/admin/triage/inject", json={"raw": r}, timeout=180).json()["id"]
    _, r = raw(addr, "Need a new appointment", "Can I book next week?", f"Fay Fail <{out['fail']}>")
    out["fail_mid"] = a.post(f"{BASE}/admin/triage/inject", json={"raw": r}, timeout=180).json()["id"]
    lid = uuid.uuid4().hex
    db.triage_msgs.insert_one({"_id": lid, "client_id": uid, "message_id": f"tscheck-p31ui-legacy-{sfx}@{CAP}", "from_name": "Old", "from_email": out["cust"],
                               "subject": "Old question", "body": "Old body", "received_at": "2026-10-01T10:00:00+00:00", "category": "Question",
                               "priority": "Normal", "summary": "Old", "draft": "Old reply text", "status": "Done", "replied_at": "2026-10-01T11:00:00+00:00",
                               "reply_message_id": f"tscheck-p31ui-legacy-sent-{sfx}@{CAP}", "reply_count": 1, "processed": True})
    out["legacy"] = lid
    print(json.dumps(out))


def answer(sfx, in_reply_to, body, ooo=False):
    s = db.triage_settings.find_one({"tag": f"tscheckp31ui-{sfx}"})
    addr = f"support+{s['tag']}@fieldworkopsdesk.com"
    extra = f"In-Reply-To: <{in_reply_to}>\r\n" + ("Auto-Submitted: auto-replied\r\n" if ooo else "")
    subj = ("Automatic reply: " if ooo else "") + "Re: Do you open on Saturdays?"
    mid, r = raw(addr, subj, body, f"Casey Cust <tscheck-p31ui-cust-{sfx}@{CAP}>", extra)
    print(json.dumps({"answer": mid, **adm().post(f"{BASE}/admin/triage/inject", json={"raw": r}, timeout=180).json()}))


def bounce(sfx, orig_mid):
    b = "XXB"
    rcpt = f"tscheck-p31ui-cust-{sfx}@{CAP}"
    r = (f"Message-ID: <tscheck-p31ui-dsn-{uuid.uuid4().hex[:8]}@mx.example>\r\nFrom: Mail Delivery Subsystem <mailer-daemon@googlemail.com>\r\n"
         f"To: hello@fieldworkopsdesk.com\r\nSubject: Delivery Status Notification (Failure)\r\nMIME-Version: 1.0\r\n"
         f"Content-Type: multipart/report; report-type=delivery-status; boundary=\"{b}\"\r\n\r\n--{b}\r\nContent-Type: text/plain\r\n\r\nAddress not found\r\n"
         f"--{b}\r\nContent-Type: message/delivery-status\r\n\r\nReporting-MTA: dns; googlemail.com\r\n\r\nFinal-Recipient: rfc822; {rcpt}\r\nAction: failed\r\n"
         f"Status: 5.1.1\r\nDiagnostic-Code: smtp; 550 5.1.1 does not exist\r\n\r\n--{b}\r\nContent-Type: text/rfc822-headers\r\n\r\nMessage-ID: <{orig_mid}>\r\n\r\n--{b}--\r\n")
    print(json.dumps(adm().post(f"{BASE}/admin/triage/inject", json={"raw": r}, timeout=180).json()))


def info(sfx):
    uid = f"user_tscheckp31ui{sfx}"
    for m in db.triage_msgs.find({"client_id": uid}, {"subject": 1, "status": 1, "thread": 1}):
        print(m["_id"], m["subject"], m["status"], [(e["kind"], e.get("status"), e.get("message_id")) for e in m.get("thread") or []])
    for c in db.mail_capture.find({"$or": [{"to": {"$regex": f"{sfx}@{CAP}$"}}, {"bcc": {"$regex": f"{sfx}@{CAP}$"}}]}):
        print("CAP", c["to"], c.get("bcc"), c["subject"], {k: c["headers"].get(k) for k in ("Reply-To", "In-Reply-To")}, repr(c["text"][:200]))


def cleanup(sfx):
    uid = f"user_tscheckp31ui{sfx}"
    for coll, q in (("triage_msgs", {"client_id": uid}), ("trash", {"client_id": uid}), ("triage_answers", {"_id": {"$regex": f"^{uid}:"}}),
                    ("triage_settings", {"_id": uid}), ("notifications", {"client_id": uid}), ("users", {"_id": uid}),
                    ("mail_capture", {"$or": [{"to": {"$regex": f"{sfx}@{CAP}$"}}, {"bcc": {"$regex": f"{sfx}@{CAP}$"}}]}),
                    ("bounces", {"recipient": {"$regex": f"{sfx}@{CAP}$"}})):
        print(coll, db[coll].delete_many(q).deleted_count)


if __name__ == "__main__":
    {"setup": setup, "cleanup": cleanup, "answer": answer, "bounce": bounce, "info": info}[sys.argv[1]](*sys.argv[2:])
