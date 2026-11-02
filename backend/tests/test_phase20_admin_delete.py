"""Phase 20: admin deletes for clients, leads and messages (JRN-280..288)."""
import os
import secrets
import uuid

import pytest
import requests
from bson import ObjectId
from pymongo import MongoClient

import core  # noqa: F401  (loads .env)
from auth import hash_password

API = open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].split()[0].strip('"') + "/api"
PW = "Tscheck-P20-" + secrets.token_hex(4)
ADMIN = ("admin@fieldwork.co", "Fieldwork-Admin-2026")


@pytest.fixture(scope="module")
def db():
    return MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]


@pytest.fixture(scope="module")
def adm():
    s = requests.Session()
    assert s.post(f"{API}/auth/login", json={"email": ADMIN[0], "password": ADMIN[1]}, timeout=20).ok
    return s


def login(email, pw=PW):
    s = requests.Session()
    return s, s.post(f"{API}/auth/login", json={"email": email, "password": pw}, timeout=20)


def make_client(db, tools=None):
    uid = "user_p20" + secrets.token_hex(4)
    em = f"tscheck-p20-{uid[-6:]}@example.com"
    tag = f"p20-{uid[-6:]}"
    db.users.insert_one({"_id": uid, "email": em, "name": "Pat Twenty", "company": "P20 Co", "role": "client", "providers": ["password"],
                         "email_verified": True, "password_hash": hash_password(PW), "tools": tools or {},
                         "trial": {"status": "running", "ends_at": "2099-01-01T00:00:00+00:00"}, "created_at": "2026-09-01T00:00:00+00:00"})
    db.triage_settings.insert_one({"_id": uid, "tag": tag})
    db.bots.insert_one({"client_id": uid, "public_id": "p20" + uid[-6:], "name": "Bot"})
    db.crm_records.insert_one({"_id": uuid.uuid4().hex, "client_id": uid, "email": "x@y.test"})
    db.messages.insert_many([{"client_id": uid, "sender": "client", "body": f"Hi {i}", "read_by_admin": True, "read_by_client": True,
                              "created_at": f"2026-09-01T0{i}:00:00+00:00"} for i in range(3)])
    db.touchpoints.insert_one({"_id": uuid.uuid4().hex, "email": em, "source": "signup", "at": "2026-09-01T00:00:00+00:00"})
    db.payment_transactions.insert_one({"user_id": uid, "email": em, "amount": 300, "status": "paid", "session_id": "cs_p20_" + uid})
    return uid, em, tag


@pytest.fixture(scope="module", autouse=True)
def cleanup(db):
    yield
    db.trash.delete_many({"$or": [{"doc.email": {"$regex": "^tscheck-p20-"}}, {"doc.client_id": {"$regex": "^user_p20"}},
                                  {"doc._id": {"$regex": "^user_p20"}}, {"doc.email": {"$regex": "@p20\\.test$"}}, {"label": {"$regex": "p20"}}]})
    for c in ("users", "triage_settings"):
        db[c].delete_many({"_id": {"$regex": "^user_p20"}})
    for c in ("bots", "crm_records", "messages"):
        db[c].delete_many({"client_id": {"$regex": "^user_p20"}})
    db.payment_transactions.delete_many({"session_id": {"$regex": "^cs_p20_"}})
    db.touchpoints.delete_many({"email": {"$regex": "^tscheck-p20-|@p20\\.test$"}})
    db.leads.delete_many({"email": {"$regex": "@p20\\.test$"}})
    db.lead_meta.delete_many({"_id": {"$regex": "@p20\\.test$"}})
    db.triage_unmatched.delete_many({"message_id": {"$regex": "@p20\\.test$"}})


# JRN-280 + JRN-281
def test_delete_trial_client_then_restore(db, adm):
    uid, em, tag = make_client(db)
    p = adm.get(f"{API}/admin/clients/{uid}/delete-preview", timeout=20).json()
    labels = {g["label"]: g["count"] for g in p["groups"]}
    assert not p["blocked"] and labels["Account"] == 1 and labels["Messages"] == 3 and labels["Website chatbot"] == 1
    assert labels["Support Triage address"] == 1 and labels["Lead touchpoints"] == 1
    assert any("Payment" in k["label"] for k in p["kept"])
    assert adm.post(f"{API}/admin/clients/{uid}/delete", json={"confirm": "wrong@x.com"}, timeout=20).status_code == 422
    r = adm.post(f"{API}/admin/clients/{uid}/delete", json={"confirm": em.upper()}, timeout=30)
    assert r.status_code == 200, r.text
    batch = r.json()["batch"]
    assert not db.users.find_one({"_id": uid}) and not db.bots.find_one({"client_id": uid}) and not db.messages.find_one({"client_id": uid})
    assert db.payment_transactions.find_one({"user_id": uid})["email"] == em
    assert login(em)[1].status_code in (400, 401)
    assert any(b["batch"] == batch for b in adm.get(f"{API}/admin/trash/batches", timeout=20).json())
    assert db.safety_log.find_one({"event": "admin_deleted_client", "batch": batch, "intentional": True})["watch"]["clients"] == 1
    raw = f"From: a@b.test\r\nTo: support+{tag}@fieldworkopsdesk.com\r\nSubject: hi\r\nMessage-ID: <{uid}@p20.test>\r\n\r\nhello"
    assert adm.post(f"{API}/admin/triage/inject", json={"raw": raw}, timeout=60).json()["action"] == "unmatched"
    assert db.triage_unmatched.find_one({"message_id": f"{uid}@p20.test"})["reason"] == "Revoked tag"
    r = adm.post(f"{API}/admin/trash/{batch}/restore", timeout=30)
    assert r.status_code == 200 and r.json()["total"] >= 7
    assert db.users.find_one({"_id": uid}) and db.bots.find_one({"client_id": uid}) and db.messages.count_documents({"client_id": uid}) == 3
    assert db.triage_settings.find_one({"_id": uid})["tag"] == tag
    assert login(em)[1].status_code == 200


# JRN-282
def test_paid_client_blocked(db, adm):
    uid, em, _ = make_client(db, tools={"invoice-chaser": {"status": "active", "source": "stripe", "sub_id": "sub_fake"}})
    p = adm.get(f"{API}/admin/clients/{uid}/delete-preview", timeout=20).json()
    assert p["blocked"] and p["block_reason"] == "This client still has paid tools. Cancel their subscriptions first."
    assert p["paid_tools"] == ["invoice-chaser"]
    assert adm.post(f"{API}/admin/clients/{uid}/delete", json={"confirm": em}, timeout=20).status_code == 409
    assert db.users.find_one({"_id": uid})


# JRN-283
def test_permanent_delete_keeps_payments_anonymized(db, adm):
    uid, em, _ = make_client(db)
    r = adm.post(f"{API}/admin/clients/{uid}/delete", json={"confirm": em, "permanent": True}, timeout=20)
    assert r.status_code == 422
    r = adm.post(f"{API}/admin/clients/{uid}/delete", json={"confirm": em, "permanent": True, "permanent_confirm": "PERMANENTLY DELETE"}, timeout=30)
    assert r.status_code == 200 and r.json()["permanent"] and r.json()["batch"] is None
    assert not db.users.find_one({"_id": uid}) and not db.trash.find_one({"doc._id": uid})
    pt = db.payment_transactions.find_one({"user_id": uid})
    assert pt and pt["email"] == "Deleted client" and pt["amount"] == 300


# JRN-284
def test_delete_one_lead_and_bulk_three(db, adm):
    ems = [f"lead{i}-{secrets.token_hex(2)}@p20.test" for i in range(4)]
    for e in ems:
        db.touchpoints.insert_one({"_id": uuid.uuid4().hex, "email": e, "source": "contact", "at": "2026-09-02T00:00:00+00:00"})
        db.lead_meta.insert_one({"_id": e, "status": "New"})
    assert adm.post(f"{API}/admin/leads/delete", json={"emails": [ems[0]], "confirm": "nope"}, timeout=20).status_code == 422
    r = adm.post(f"{API}/admin/leads/delete", json={"emails": [ems[0]], "confirm": ems[0]}, timeout=20)
    assert r.status_code == 200 and not db.touchpoints.find_one({"email": ems[0]}) and not db.lead_meta.find_one({"_id": ems[0]})
    assert adm.post(f"{API}/admin/leads/delete", json={"emails": ems[1:], "confirm": ems[1]}, timeout=20).status_code == 422
    r = adm.post(f"{API}/admin/leads/delete", json={"emails": ems[1:], "confirm": "DELETE"}, timeout=20)
    assert r.status_code == 200 and "3 leads" in r.json()["message"]
    people = {p["email"] for p in adm.get(f"{API}/admin/leads", params={"q": "@p20.test"}, timeout=20).json()["people"]}
    assert not people & set(ems)
    assert adm.post(f"{API}/admin/trash/{r.json()['batch']}/restore", timeout=20).status_code == 200
    assert db.touchpoints.count_documents({"email": {"$in": ems[1:]}}) == 3


def test_lead_delete_never_deletes_account(db, adm):
    uid, em, _ = make_client(db)
    r = adm.post(f"{API}/admin/leads/delete", json={"emails": [em], "confirm": "DELETE"}, timeout=20)
    assert r.status_code == 200 and db.users.find_one({"_id": uid}) and not db.touchpoints.find_one({"email": em})


def test_anonymous_attempts_deleted(db, adm):
    ids = [uuid.uuid4().hex for _ in range(2)]
    db.touchpoints.insert_many([{"_id": i, "email": None, "source": "audit_started", "at": "2026-09-02T00:00:00+00:00", "label": "p20"} for i in ids])
    r = adm.post(f"{API}/admin/leads/delete", json={"anonymous_ids": ids, "confirm": "DELETE"}, timeout=20)
    assert r.status_code == 200 and not db.touchpoints.find_one({"_id": {"$in": ids}})
    db.trash.delete_many({"doc._id": {"$in": ids}})


# JRN-285 + JRN-286
def test_owner_admin_protected_and_admin_only(db, adm):
    owner = db.users.find_one({"email": os.environ["OWNER_ADMIN_EMAIL"].lower()})
    assert adm.get(f"{API}/admin/clients/{owner['_id']}/delete-preview", timeout=20).status_code == 403
    assert adm.post(f"{API}/admin/clients/{owner['_id']}/delete", json={"confirm": owner["email"]}, timeout=20).status_code == 403
    uid, em, _ = make_client(db)
    cl, r = login(em)
    assert r.ok
    for path, body in ((f"/admin/clients/{uid}/delete", {"confirm": em}), ("/admin/leads/delete", {"emails": [em], "confirm": "DELETE"}),
                       ("/admin/messages/delete", {"client_ids": [uid]}), ("/admin/trash/x/restore", None), ("/admin/trash/x/purge", {"confirm": "PERMANENTLY DELETE"})):
        assert cl.post(f"{API}{path}", json=body, timeout=20).status_code == 403, path
        assert requests.post(f"{API}{path}", json=body, timeout=20).status_code == 401, path
    assert cl.get(f"{API}/admin/clients/{uid}/delete-preview", timeout=20).status_code == 403


# JRN-287
def test_data_safety_shows_intentional(db, adm):
    ev = adm.get(f"{API}/admin/data-safety", timeout=20).json()["events"]
    assert any(e["event"].startswith("admin_deleted") and e.get("intentional") for e in ev)


# JRN-288
def test_delete_message_thread_and_contact_messages(db, adm):
    uid, em, _ = make_client(db)
    cl, _ = login(em)
    msgs = cl.get(f"{API}/portal/messages", timeout=20).json()
    assert len(msgs) == 3
    r = adm.post(f"{API}/admin/messages/delete", json={"message_ids": [msgs[0]["id"]]}, timeout=20)
    assert r.status_code == 200 and r.json()["total"] == 1
    assert len(cl.get(f"{API}/portal/messages", timeout=20).json()) == 2
    assert len(adm.get(f"{API}/admin/clients/{uid}/messages", timeout=20).json()) == 2
    r = adm.post(f"{API}/admin/messages/delete", json={"client_ids": [uid]}, timeout=20)
    assert r.json()["total"] == 2 and cl.get(f"{API}/portal/messages", timeout=20).json() == []
    assert adm.post(f"{API}/admin/trash/{r.json()['batch']}/restore", timeout=20).status_code == 200
    assert len(cl.get(f"{API}/portal/messages", timeout=20).json()) == 2
    e = f"contact-{secrets.token_hex(2)}@p20.test"
    ids = []
    for i in range(3):
        lid = ObjectId()
        db.leads.insert_one({"_id": lid, "source": "contact", "email": e, "name": "Cy", "message": f"m{i}", "created_at": f"2026-09-03T0{i}:00:00+00:00"})
        db.touchpoints.insert_one({"_id": uuid.uuid4().hex, "key": f"contact:{lid}", "email": e, "source": "contact", "at": "2026-09-03T00:00:00+00:00"})
        ids.append(str(lid))
    db.touchpoints.insert_one({"_id": uuid.uuid4().hex, "email": e, "source": "audit_started", "at": "2026-09-03T00:00:00+00:00"})
    db.lead_meta.insert_one({"_id": e, "status": "Contacted"})
    assert {m["id"] for m in adm.get(f"{API}/admin/contact-messages", timeout=20).json()} >= set(ids)
    r = adm.post(f"{API}/admin/messages/delete", json={"contact_ids": ids}, timeout=20)
    assert r.status_code == 200 and r.json()["total"] == 3
    assert not db.leads.find_one({"email": e}) and db.touchpoints.count_documents({"email": e}) == 1 and db.lead_meta.find_one({"_id": e})
    assert db.safety_log.find_one({"event": "admin_deleted_messages", "batch": r.json()["batch"]})


def test_single_contact_entry_from_timeline(db, adm):
    e = f"tl-{secrets.token_hex(2)}@p20.test"
    lid = ObjectId()
    db.leads.insert_one({"_id": lid, "source": "contact", "email": e, "message": "hi", "created_at": "2026-09-03T00:00:00+00:00"})
    tid = uuid.uuid4().hex
    db.touchpoints.insert_many([{"_id": tid, "key": f"contact:{lid}", "email": e, "source": "contact", "at": "2026-09-03T00:00:00+00:00"},
                                {"_id": uuid.uuid4().hex, "email": e, "source": "signup", "at": "2026-09-03T01:00:00+00:00"}])
    r = adm.post(f"{API}/admin/leads/touchpoints/{tid}/delete", timeout=20)
    assert r.status_code == 200 and not db.leads.find_one({"_id": lid}) and db.touchpoints.count_documents({"email": e}) == 1
    assert len(adm.get(f"{API}/admin/leads/person/{e}", timeout=20).json()) == 1


def test_purge_from_trash(db, adm):
    uid, em, _ = make_client(db)
    batch = adm.post(f"{API}/admin/clients/{uid}/delete", json={"confirm": em}, timeout=30).json()["batch"]
    assert adm.post(f"{API}/admin/trash/{batch}/purge", json={"confirm": "delete"}, timeout=20).status_code == 422
    assert adm.post(f"{API}/admin/trash/{batch}/purge", json={"confirm": "PERMANENTLY DELETE"}, timeout=20).status_code == 200
    assert not db.trash.find_one({"batch": batch}) and db.payment_transactions.find_one({"user_id": uid})["email"] == "Deleted client"


def test_restore_conflict_keeps_account_in_trash(db, adm):
    uid, em, _ = make_client(db)
    batch = adm.post(f"{API}/admin/clients/{uid}/delete", json={"confirm": em}, timeout=30).json()["batch"]
    db.users.insert_one({"_id": uid + "x", "email": em, "role": "client", "name": "New signup"})
    r = adm.post(f"{API}/admin/trash/{batch}/restore", timeout=30)
    assert r.status_code == 200 and not r.json()["ok"] and "already exists" in r.json()["message"]
    assert db.trash.find_one({"batch": batch, "coll": "users", "doc._id": uid})
    assert db.messages.count_documents({"client_id": uid}) == 3
    assert db.safety_log.find_one({"event": "admin_restored", "batch": batch})["watch"]["clients"] == 0
    db.users.delete_one({"_id": uid + "x"})
    r = adm.post(f"{API}/admin/trash/{batch}/restore", timeout=30)
    assert r.json()["ok"] and db.users.find_one({"_id": uid})
