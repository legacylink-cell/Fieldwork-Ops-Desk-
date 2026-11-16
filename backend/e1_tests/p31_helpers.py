# Phase 31 helpers: temp tscheck client with Support Triage, mail capture assertions.
import os, sys, time, uuid
from datetime import datetime, timezone
import httpx, pytest
from dotenv import load_dotenv
from pymongo import MongoClient
sys.path.insert(0, "/app/backend")
load_dotenv("/app/backend/.env")
from auth import hash_password  # noqa: E402

BASE = "http://localhost:8001/api"
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
CAP = "capture.fieldwork.test"


def login(e, p):
    c = httpx.Client(base_url=BASE, timeout=180)
    r = c.post("/auth/login", json={"email": e, "password": p}); assert r.status_code == 200, r.text
    c.headers["Authorization"] = "Bearer " + r.json()["access_token"]; c.cookies.clear()
    return c


class Env:
    def __init__(self, slug):
        self.sfx = uuid.uuid4().hex[:6]
        self.tag = f"tscheck{slug}{self.sfx}"
        self.addr = f"support+{self.tag}@fieldworkopsdesk.com"
        self.client = f"tscheck-{slug}-cl-{self.sfx}@{CAP}"
        self.cust = f"tscheck-{slug}-cu-{self.sfx}@{CAP}"
        self.uid = f"user_tscheck{slug}{self.sfx}"
        self.pw = "Tscheck-P31-pass!"
        now = datetime.now(timezone.utc).isoformat()
        db.users.insert_one({"_id": self.uid, "email": self.client, "name": "Pat", "company": f"tscheck-{slug}", "role": "client",
                             "password_hash": hash_password(self.pw), "is_test": True, "created_env": "preview", "created_at": now,
                             "email_verified": True, "business": {"business_name": f"tscheck-{slug}", "timezone": "America/New_York"},
                             "tools": {"support-triage": {"status": "active", "source": "comp", "updated_at": now}}})
        db.triage_settings.insert_one({"_id": self.uid, "tag": self.tag, "alerts_on": False, "created_at": now})
        self.adm = login("admin@fieldwork.co", "Fieldwork-Admin-2026")
        self.c = login(self.client, self.pw)

    def raw(self, subject, body, frm=None, extra="", mid=None):
        mid = mid or f"tscheck-p31-{uuid.uuid4().hex[:10]}@{CAP}"
        frm = frm or f"Casey Cust <{self.cust}>"
        return mid, (f"Message-ID: <{mid}>\r\nFrom: {frm}\r\nTo: {self.addr}\r\nDelivered-To: {self.addr}\r\n{extra}"
                     f"Subject: {subject}\r\nDate: Mon, 16 Nov 2026 09:00:00 -0500\r\nContent-Type: text/plain; charset=utf-8\r\n\r\n{body}\r\n")

    def inject(self, r):
        for _ in range(4):
            res = self.adm.post("/admin/triage/inject", json={"raw": r})
            if res.status_code != 429: break
            time.sleep(20)
        assert res.status_code == 200, res.text
        return res.json()

    def get(self, mid):
        r = self.c.get(f"/portal/triage/messages/{mid}"); assert r.status_code == 200, r.text
        return r.json()

    def reply(self, mid, text):
        r = self.c.post(f"/portal/triage/messages/{mid}/reply", json={"draft": text}); return r

    def new_msg(self, subject="tscheck question", body="Are you open Saturday?"):
        orig, r = self.raw(subject, body); j = self.inject(r); assert j["action"] == "triaged", j
        return j["id"], orig

    def cleanup(self):
        db.triage_msgs.delete_many({"client_id": self.uid})
        db.trash.delete_many({"client_id": self.uid})
        db.triage_answers.delete_many({"_id": {"$regex": f"^{self.uid}:"}})
        db.triage_settings.delete_one({"_id": self.uid})
        db.notifications.delete_many({"client_id": self.uid})
        db.users.delete_one({"_id": self.uid})
        rx = {"$regex": f"{self.sfx}@{CAP}$"}
        db.mail_capture.delete_many({"$or": [{"to": rx}, {"bcc": rx}]})
        db.bounces.delete_many({"recipient": rx})


def dsn(orig_mid, rcpt):
    b = "XXB"
    return (f"Message-ID: <tscheck-p31-dsn-{uuid.uuid4().hex[:8]}@mx.example>\r\nFrom: Mail Delivery Subsystem <mailer-daemon@googlemail.com>\r\n"
            f"To: hello@fieldworkopsdesk.com\r\nSubject: Delivery Status Notification (Failure)\r\nMIME-Version: 1.0\r\n"
            f"Content-Type: multipart/report; report-type=delivery-status; boundary=\"{b}\"\r\n\r\n--{b}\r\nContent-Type: text/plain\r\n\r\n"
            f"Address not found\r\n--{b}\r\nContent-Type: message/delivery-status\r\n\r\nReporting-MTA: dns; googlemail.com\r\n\r\n"
            f"Final-Recipient: rfc822; {rcpt}\r\nAction: failed\r\nStatus: 5.1.1\r\nDiagnostic-Code: smtp; 550 5.1.1 does not exist\r\n"
            f"\r\n--{b}\r\nContent-Type: text/rfc822-headers\r\n\r\nMessage-ID: <{orig_mid}>\r\nSubject: Re: x\r\n\r\n--{b}--\r\n")


def make_env(slug):
    @pytest.fixture(scope="module")
    def env():
        e = Env(slug); yield e; e.cleanup()
    return env
