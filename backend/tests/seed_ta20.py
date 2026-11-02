"""Seed/cleanup throwaway data for Phase 20 UI testing (tscheck-ta20-*). Usage: python seed_ta20.py seed|clean"""
import json
import os
import sys
import uuid

sys.path.insert(0, "/app/backend")
import core  # noqa: F401,E402
from auth import hash_password  # noqa: E402
from bson import ObjectId  # noqa: E402
from pymongo import MongoClient  # noqa: E402

db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
PW = "Tscheck-Ta20-Pass1"


def client(key, tools=None, nmsg=3):
    uid = f"user_ta20{key}"
    em = f"tscheck-ta20-{key}@example.com"
    db.users.insert_one({"_id": uid, "email": em, "name": f"Ta {key}", "company": f"TA20 {key} Co", "role": "client", "providers": ["password"],
                         "email_verified": True, "password_hash": hash_password(PW), "tools": tools or {},
                         "trial": {"status": "running", "started_at": "2026-01-01T00:00:00+00:00", "ends_at": "2099-01-01T00:00:00+00:00"}, "created_at": "2026-01-01T00:00:00+00:00"})
    db.messages.insert_many([{"client_id": uid, "sender": "client" if i % 2 == 0 else "admin", "body": f"TA20 {key} msg {i}", "read_by_admin": True,
                              "read_by_client": True, "created_at": f"2026-01-02T0{i}:00:00+00:00"} for i in range(nmsg)])
    db.touchpoints.insert_one({"_id": uuid.uuid4().hex, "email": em, "source": "signup", "at": "2026-01-01T00:00:00+00:00"})
    db.payment_transactions.insert_one({"user_id": uid, "email": em, "amount": 300, "status": "paid", "session_id": f"cs_ta20_{key}"})
    return uid, em


def seed():
    out = {}
    for k in ("a", "b", "d", "e"):
        out[k] = client(k)
    out["c"] = client("c", tools={"invoice-chaser": {"status": "active", "source": "stripe", "sub_id": "sub_ta20_fake"}})
    # contact lead with 2 contact entries + 1 other entry
    e = "tscheck-ta20-lead1@example.com"
    lids = []
    for i in range(2):
        lid = ObjectId()
        db.leads.insert_one({"_id": lid, "source": "contact", "email": e, "name": "Lead One", "company": "TA20 Lead", "message": f"TA20 contact {i}",
                             "created_at": f"2026-01-03T0{i}:00:00+00:00"})
        db.touchpoints.insert_one({"_id": f"ta20tp{i}", "key": f"contact:{lid}", "email": e, "source": "contact", "at": f"2026-01-03T0{i}:00:00+00:00",
                                   "detail": {"message": f"TA20 contact {i}"}})
        lids.append(str(lid))
    db.touchpoints.insert_one({"_id": "ta20tp_other", "email": e, "source": "audit_started", "at": "2026-01-03T05:00:00+00:00"})
    # bulk leads
    for i in range(2, 5):
        db.touchpoints.insert_one({"_id": f"ta20tpb{i}", "email": f"tscheck-ta20-lead{i}@example.com", "source": "contact", "at": "2026-01-04T00:00:00+00:00"})
    # contact messages for Messages tab
    cids = []
    for i in range(2):
        lid = ObjectId()
        db.leads.insert_one({"_id": lid, "source": "contact", "email": "tscheck-ta20-cm@example.com", "name": "CM", "company": "TA20 CM",
                             "message": f"TA20 cm {i}", "created_at": f"2099-01-0{i+1}T00:00:00+00:00"})
        db.touchpoints.insert_one({"_id": f"ta20cm{i}", "key": f"contact:{lid}", "email": "tscheck-ta20-cm@example.com", "source": "contact",
                                   "at": "2026-01-05T00:00:00+00:00"})
        cids.append(str(lid))
    # anonymous
    for i in range(2):
        db.touchpoints.insert_one({"_id": f"ta20anon{i}", "email": None, "source": "audit_started", "at": f"2099-01-0{i+1}T00:00:00+00:00",
                                   "url": f"https://ta20-anon{i}.example.com"})
    print(json.dumps({"clients": out, "lead_contact_ids": lids, "cm_ids": cids}))


def clean():
    rx = {"$regex": "ta20"}
    print("trash", db.trash.delete_many({"$or": [{"doc.email": rx}, {"doc.client_id": rx}, {"doc._id": rx}, {"label": rx}, {"doc.message": rx}]}).deleted_count)
    print("users", db.users.delete_many({"_id": rx}).deleted_count)
    for c in ("messages", "bots"):
        db[c].delete_many({"client_id": rx})
    db.payment_transactions.delete_many({"session_id": rx})
    db.touchpoints.delete_many({"$or": [{"email": rx}, {"_id": rx}]})
    db.leads.delete_many({"email": rx})
    db.lead_meta.delete_many({"_id": rx})
    db.user_sessions.delete_many({"user_id": rx})


if __name__ == "__main__":
    {"seed": seed, "clean": clean}[sys.argv[1]]()
