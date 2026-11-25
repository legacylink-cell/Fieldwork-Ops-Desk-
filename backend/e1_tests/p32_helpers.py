# Phase 32 helpers: temporary tscheck clients (Support Triage, optional CRM), compose API helpers, capture lookups.
import os, sys, time, uuid
from datetime import datetime, timezone
import httpx, pytest
from dotenv import load_dotenv
from pymongo import MongoClient
sys.path.insert(0, "/app/backend")
load_dotenv("/app/backend/.env")
from auth import hash_password  # noqa: E402

BASE = "http://localhost:8001/api"
C = "/portal/triage/compose"
CAP = "capture.fieldwork.test"
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
PW = "Tscheck-P32x-pass!"


def login(e, p):
    c = httpx.Client(base_url=BASE, timeout=180)
    r = c.post("/auth/login", json={"email": e, "password": p}); assert r.status_code == 200, r.text
    c.headers["Authorization"] = "Bearer " + r.json()["access_token"]; c.cookies.clear()
    return c


class Cl:
    def __init__(self, slug, crm=False, company=None):
        self.sfx = uuid.uuid4().hex[:6]
        self.slug = slug
        self.uid = f"user_tscheck32{slug}{self.sfx}"
        self.email = self.a("owner")
        self.tag = f"tscheck32{slug}{self.sfx}"
        self.company = company or f"Tscheck {slug} Co"
        now = datetime.now(timezone.utc).isoformat()
        tools = ["support-triage"] + (["crm-data-entry"] if crm else [])
        db.users.insert_one({"_id": self.uid, "email": self.email, "name": "Pat", "company": self.company, "role": "client",
                             "password_hash": hash_password(PW), "is_test": True, "created_env": "preview", "created_at": now,
                             "email_verified": True, "business": {"business_name": self.company, "timezone": "America/New_York"},
                             "tools": {t: {"status": "active", "source": "comp", "updated_at": now} for t in tools}})
        db.triage_settings.insert_one({"_id": self.uid, "tag": self.tag, "alerts_on": False, "created_at": now})
        self.c = login(self.email, PW)

    def a(self, n):
        return f"tscheck-p32-{self.slug}-{n}-{self.sfx}@{CAP}"

    def preview(self, rs, subject="Holiday hours for {first_name}", body="Hi {first_name},\n\nClosed Thursday.\n\nPat"):
        r = self.c.post(f"{C}/preview", json={"subject": subject, "body": body, "recipients": rs}); assert r.status_code == 200, r.text
        return r.json()

    def draft(self, rs, subject="Holiday hours", body="Hi {first_name},\n\nClosed Thursday.\n\nPat"):
        r = self.c.post(f"{C}/drafts", json={"subject": subject, "notes": "", "body": body, "recipients": rs}); assert r.status_code == 200, r.text
        return r.json()

    def wait(self, did):
        for _ in range(90):
            j = self.c.get(f"{C}/drafts/{did}/send").json()
            if j.get("state") == "finished": return j
            time.sleep(1)
        raise AssertionError("send did not finish")

    def caps(self, n):
        return list(db.mail_capture.find({"to": {"$regex": self.a(n).replace("+", r"\+")}}))

    def cleanup(self):
        db.users.delete_one({"_id": self.uid}); db.triage_settings.delete_one({"_id": self.uid})
        for coll in ("triage_msgs", "triage_drafts", "triage_unsubs", "triage_unsub_links", "triage_send_log", "crm_records", "trash", "notifications", "trial_usage", "triage_test_log"):
            db[coll].delete_many({"client_id": self.uid})
        db.triage_answers.delete_many({"_id": {"$regex": f"^{self.uid}:"}})
        rx = {"$regex": f"{self.sfx}@{CAP}"}
        db.mail_capture.delete_many({"$or": [{"to": rx}, {"bcc": rx}]})


def fixture(slug, crm=False):
    @pytest.fixture(scope="module")
    def cl():
        x = Cl(slug, crm); yield x; x.cleanup()
    return cl
