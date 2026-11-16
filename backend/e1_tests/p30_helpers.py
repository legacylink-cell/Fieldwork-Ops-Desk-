# ruff: noqa: F403, F405
import sys
from datetime import datetime, timezone
from conftest import *
ADDR = "support+northside-7k2p@fieldworkopsdesk.com"
DASHES = ("\u2014", "\u2013")
NS_ID = "user_ec9c6b94c866"


def raw(subject, body, frm="Tess Check <delivered+tscheck-p30@resend.dev>", extra=""):
    mid = f"tscheck-p30-{sfx()}@example.com"
    return (f"Message-ID: <{mid}>\r\nFrom: {frm}\r\nTo: hello@northsidedental.example\r\nDelivered-To: {ADDR}\r\n{extra}"
            f"Subject: {subject}\r\nDate: Fri, 13 Nov 2026 09:00:00 -0500\r\nContent-Type: text/plain; charset=utf-8\r\n\r\n{body}\r\n")


def inject(adm, r, made):
    for _ in range(3):
        res = adm.post("/admin/triage/inject", json={"raw": r}, timeout=180)
        if res.status_code != 429:
            break
        time.sleep(20)
    assert res.status_code == 200, res.text
    j = res.json()
    if j.get("id"):
        made.append(j["id"])
    return j


def cleanup(made):
    db = mdb()
    db.trash.delete_many({"coll": "triage_msgs", "doc._id": {"$in": made}})
    db.triage_msgs.delete_many({"_id": {"$in": made}, "client_id": NS_ID})


def triage_user():
    sys.path.insert(0, "/app/backend")
    from auth import hash_password
    s = sfx(); uid = f"user_tscheckp30{s}"; email = f"tscheck-p30-{s}@example.com"; pw = "Tscheck-P30-pass!"
    now = datetime.now(timezone.utc).isoformat()
    mdb().users.insert_one({"_id": uid, "email": email, "name": "T", "company": "tscheck-p30 " + s, "role": "client",
                            "password_hash": hash_password(pw), "is_test": True, "created_env": "preview", "created_at": now,
                            "email_verified": True, "tools": {"support-triage": {"status": "active", "source": "comp", "updated_at": now}}})
    return uid, login(email, pw)


def drop_user(uid):
    db = mdb(); db.users.delete_one({"_id": uid}); db.triage_settings.delete_many({"_id": uid})
    db.triage_msgs.delete_many({"client_id": uid}); db.trash.delete_many({"doc.client_id": uid})
