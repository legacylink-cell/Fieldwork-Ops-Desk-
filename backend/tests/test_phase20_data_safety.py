"""Phase 20 data safety: account lookup/reset/restore, mailer test + last send, data-safety log, seed allowlist, cleanup soft delete."""
import os
import sys
import secrets
from datetime import datetime, timezone

import pytest
import requests
from pymongo import MongoClient

sys.path.insert(0, "/app/backend")
import core  # noqa: F401,E402  (loads .env)

API = open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].split()[0].strip('"') + "/api"
ADMIN = {"email": "admin@fieldwork.co", "password": "Fieldwork-Admin-2026"}
CLIENT = {"email": "tom@haldenandsons.co", "password": "Halden-Demo-2026"}


@pytest.fixture(scope="module")
def db():
    return MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]


@pytest.fixture(scope="module")
def adm(db):
    db.login_attempts.delete_many({})
    s = requests.Session()
    r = s.post(f"{API}/auth/login", json=ADMIN, timeout=20)
    assert r.ok, r.text
    return s


@pytest.fixture(scope="module")
def cl():
    s = requests.Session()
    r = s.post(f"{API}/auth/login", json=CLIENT, timeout=20)
    assert r.ok, r.text
    return s


# ---------- lookup ----------
def test_lookup_existing(adm):
    r = adm.get(f"{API}/admin/accounts/lookup", params={"email": "tom@haldenandsons.co"}, timeout=20)
    assert r.status_code == 200
    d = r.json()
    assert d["exists"] is True and d["email"] == "tom@haldenandsons.co"
    for k in ("email_verified", "has_password", "paused", "disabled", "locked_out", "trial", "last_login_at", "last_reset"):
        assert k in d, k
    assert d["has_password"] is True and d["disabled"] is False
    assert d["last_login_at"]  # set by our client login


def test_lookup_unknown(adm):
    r = adm.get(f"{API}/admin/accounts/lookup", params={"email": "tscheck-nobody-xyz@example.com"}, timeout=20)
    assert r.status_code == 200
    d = r.json()
    assert d["exists"] is False and "near_matches" in d and "in_trash" in d
    assert d["near_matches"] == []


def test_lookup_invalid_email(adm):
    r = adm.get(f"{API}/admin/accounts/lookup", params={"email": "notanemail"}, timeout=20)
    assert r.status_code == 422


# ---------- reset ----------
def test_reset_known(adm):
    r = adm.post(f"{API}/admin/accounts/reset", json={"email": "tom@haldenandsons.co"}, timeout=60)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["to"] == "tom@haldenandsons.co"
    if d["ok"]:
        assert d["message_id"]
    else:
        assert isinstance(d["error"], str) and d["error"]
    print("reset result:", d)
    lk = adm.get(f"{API}/admin/accounts/lookup", params={"email": "tom@haldenandsons.co"}, timeout=20).json()
    assert lk["last_reset"] and lk["last_reset"]["source"] == "admin"


def test_reset_unknown(adm):
    r = adm.post(f"{API}/admin/accounts/reset", json={"email": "tscheck-nobody-xyz@example.com"}, timeout=20)
    assert r.status_code == 404


# ---------- mailer ----------
def test_mailer_test_and_last_send(adm):
    r = adm.post(f"{API}/admin/mailer/test", timeout=60)
    assert r.status_code == 200, r.text
    d = r.json()
    print("mailer test:", d)
    assert d["to"] == "hello@fieldworkopsdesk.com"
    assert ("message_id" in d) if d["ok"] else bool(d.get("error"))
    ls = adm.get(f"{API}/admin/mailer/last-send", timeout=20)
    assert ls.status_code == 200
    j = ls.json()
    assert set(j) == {"last_ok_at", "last_error", "last_error_at", "last_error_to"}
    if not d["ok"]:
        assert j["last_error"] and j["last_error_to"] == "hello@fieldworkopsdesk.com"


# ---------- restore disabled ----------
def test_restore_disabled_shows_in_clients(adm, db):
    uid = "user_tscheck" + secrets.token_hex(4)
    em = f"tscheck-p20-{uid[-6:]}@example.com"
    db.users.insert_one({"_id": uid, "email": em, "name": "Tscheck P20", "company": "P20 Co", "role": "client", "providers": ["password"],
                         "suspended": True, "disabled_at": datetime.now(timezone.utc).isoformat(), "created_at": "2026-01-01T00:00:00+00:00"})
    try:
        rows = adm.get(f"{API}/admin/clients", timeout=30).json()
        row = next((r for r in rows if (r.get("user") or r).get("id") == uid or (r.get("user") or {}).get("_id") == uid), None)
        assert row, "disabled client hidden from /admin/clients"
        assert (row.get("user") or row).get("disabled_at")
        lk = adm.get(f"{API}/admin/accounts/lookup", params={"email": em}, timeout=20).json()
        assert lk["disabled"] is True and lk["paused"] is True
        r = adm.post(f"{API}/admin/accounts/restore", json={"email": em}, timeout=20)
        assert r.status_code == 200 and r.json()["restored"] == "re-enabled"
        u = db.users.find_one({"_id": uid})
        assert u["suspended"] is False and "disabled_at" not in u
        r2 = adm.post(f"{API}/admin/accounts/restore", json={"email": em}, timeout=20)
        assert r2.json()["restored"] == "nothing to do"
    finally:
        db.users.delete_many({"_id": uid})
        db.safety_log.delete_many({"emails": em})


def test_restore_from_trash(adm, db):
    uid = "user_tscheck" + secrets.token_hex(4)
    em = f"tscheck-trash-{uid[-6:]}@example.com"
    batch, pid = "tscheck-" + secrets.token_hex(4), "tscheck-proj-" + secrets.token_hex(4)
    db.trash.insert_many([
        {"coll": "users", "doc": {"_id": uid, "email": em, "role": "client", "name": "Trash T", "company": "Trash Co", "created_at": "2026-01-01T00:00:00+00:00"},
         "batch": batch, "deleted_at": datetime.now(timezone.utc), "mode": "default"},
        {"coll": "projects", "doc": {"_id": pid, "client_id": uid, "name": "Tscheck project"}, "batch": batch, "deleted_at": datetime.now(timezone.utc)},
    ])
    try:
        lk = adm.get(f"{API}/admin/accounts/lookup", params={"email": em}, timeout=20).json()
        assert lk["exists"] is False and lk["in_trash"] and lk["in_trash"]["mode"] == "default"
        tr = adm.get(f"{API}/admin/accounts/trash", timeout=20).json()
        assert any(t["email"] == em for t in tr)
        r = adm.post(f"{API}/admin/accounts/restore", json={"email": em}, timeout=20)
        assert r.status_code == 200, r.text
        assert r.json()["restored"] == "from trash" and r.json()["documents"] == 2
        assert db.users.find_one({"_id": uid}) and db.projects.find_one({"_id": pid})
        assert db.trash.count_documents({"batch": batch}) == 0
        assert adm.get(f"{API}/admin/accounts/lookup", params={"email": em}, timeout=20).json()["exists"] is True
    finally:
        db.users.delete_many({"_id": uid})
        db.projects.delete_many({"_id": pid})
        db.trash.delete_many({"batch": batch})
        db.safety_log.delete_many({"emails": em})


def test_restore_unknown_404(adm):
    r = adm.post(f"{API}/admin/accounts/restore", json={"email": "tscheck-nobody-xyz@example.com"}, timeout=20)
    assert r.status_code == 404


# ---------- data safety ----------
def test_data_safety(adm, db):
    r = adm.get(f"{API}/admin/data-safety", timeout=30)
    assert r.status_code == 200
    d = r.json()
    for k in ("users", "clients", "disabled_clients", "leads", "audits", "payments", "stripe_setup", "trash"):
        assert isinstance(d["now"][k], int), k
    assert d["deploys"] and "build" in d["deploys"][0] and "drops" in d["deploys"][0] and "counts" in d["deploys"][0]
    assert isinstance(d["events"], list)
    assert d["now"]["users"] == db.users.count_documents({})


# ---------- auth gating ----------
ENDPOINTS = [("get", "/admin/accounts/lookup?email=tom@haldenandsons.co"), ("post", "/admin/accounts/reset"),
             ("post", "/admin/accounts/restore"), ("get", "/admin/accounts/trash"), ("post", "/admin/mailer/test"),
             ("get", "/admin/mailer/last-send"), ("get", "/admin/data-safety")]


@pytest.mark.parametrize("m,p", ENDPOINTS)
def test_anon_401(m, p):
    r = getattr(requests, m)(f"{API}{p}", json={"email": "tom@haldenandsons.co"}, timeout=20)
    assert r.status_code == 401, (p, r.status_code)


@pytest.mark.parametrize("m,p", ENDPOINTS)
def test_client_403(cl, m, p):
    r = getattr(cl, m)(f"{API}{p}", json={"email": "tom@haldenandsons.co"}, timeout=20)
    assert r.status_code == 403, (p, r.status_code)


# ---------- seed allowlist ----------
def test_seed_query_allowlist_only():
    from seed import test_account_query, KNOWN_TEST_EMAILS
    q = test_account_query()
    assert list(q) == ["email"] and set(q["email"]) == {"$in"}
    allowed = set(q["email"]["$in"])
    assert allowed <= {e.lower() for e in KNOWN_TEST_EMAILS}
    assert "hello@fieldworkopsdesk.com" not in allowed
    for e in ("design@mozeid.com", "tscheck-abc@example.com", "demo@realco.com"):
        assert e not in allowed


def test_seed_query_against_throwaway_db():
    from seed import test_account_query
    c = MongoClient(os.environ["MONGO_URL"])
    tdb = c["tscheck_seedq_db"]
    try:
        tdb.users.insert_many([
            {"_id": "a", "email": "design@mozeid.com", "name": "Demo Live", "company": "Demo LLC"},
            {"_id": "b", "email": "tscheck-x@example.com", "name": "x"},
            {"_id": "c", "email": "tom@haldenandsons.co"},
        ])
        hit = {u["email"] for u in tdb.users.find(test_account_query())}
        assert hit == {"tom@haldenandsons.co"}
    finally:
        c.drop_database("tscheck_seedq_db")


# ---------- cleanup soft delete (throwaway DB only) ----------
def test_cleanup_soft_delete_throwaway():
    import cleanup
    c = MongoClient(os.environ["MONGO_URL"])
    name = "tscheck_cleanup_db"
    assert name != os.environ["DB_NAME"]
    tdb = c[name]
    c.drop_database(name)
    try:
        owner = os.environ["OWNER_ADMIN_EMAIL"].lower()
        tdb.users.insert_many([
            {"_id": "own", "email": owner, "role": "admin"},
            {"_id": "real", "email": "real@realclient.com", "role": "client"},
            {"_id": "t1", "email": "tscheck-1@example.com", "role": "client", "is_test": True},
        ])
        tdb.projects.insert_many([{"_id": "p1", "client_id": "t1"}, {"_id": "p2", "client_id": "real"}])
        tdb.catalog.insert_one({"_id": "cat", "slug": "x"})
        res = cleanup.run(tdb, apply=True)
        assert res["applied"] is True
        assert tdb.users.find_one({"_id": "real"}) and tdb.users.find_one({"_id": "own"})
        assert not tdb.users.find_one({"_id": "t1"}) and not tdb.projects.find_one({"_id": "p1"})
        assert tdb.projects.find_one({"_id": "p2"})
        trashed = {(t["coll"], t["doc"]["_id"]) for t in tdb.trash.find()}
        assert ("users", "t1") in trashed and ("projects", "p1") in trashed
        assert all(isinstance(t["deleted_at"], datetime) and t["batch"] for t in tdb.trash.find())
        log = tdb.safety_log.find_one({"event": "cleanup"})
        assert log and "tscheck-1@example.com" in log["emails"]
    finally:
        c.drop_database(name)
