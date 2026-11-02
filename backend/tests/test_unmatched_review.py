"""Unmatched mail review: counting rules, admin list, assign through the normal tool path, dismiss and dismiss-all, KPI alert."""
import os
import secrets

import pytest
import requests
from pymongo import MongoClient

import core  # noqa: F401  (loads .env)
from auth import hash_password

API = open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].split()[0].strip('"') + "/api"
PW = "Tscheck-UM-" + secrets.token_hex(4)
COMP = {"status": "active", "source": "comp"}
SUFFIX = "@um.test"


@pytest.fixture(scope="module")
def ctx():
    db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
    uid = "user_um" + secrets.token_hex(4)
    em = f"tscheck-um-{uid[-6:]}@example.com"
    db.users.insert_one({"_id": uid, "email": em, "name": "Tess UM", "company": "UM Co", "role": "client", "providers": ["password"],
                         "email_verified": True, "password_hash": hash_password(PW), "tools": {"lead-follow-up": COMP},
                         "created_at": "2026-09-01T00:00:00+00:00"})
    cl = requests.Session()
    assert cl.post(f"{API}/auth/login", json={"email": em, "password": PW}, timeout=20).ok
    adm = requests.Session()
    assert adm.post(f"{API}/auth/login", json={"email": "admin@fieldwork.co", "password": "Fieldwork-Admin-2026"}, timeout=20).ok
    yield db, uid, cl, adm
    for c in ("inbound_leads", "seq_leads", "seq_sends", "tool_history", "trial_usage", "email_log"):
        db[c].delete_many({"client_id": uid})
    db.connect_settings.delete_many({"_id": uid})
    db.users.delete_many({"_id": uid})
    db.triage_unmatched.delete_many({"message_id": {"$regex": "@um\\.test$"}})
    db.safety_log.delete_many({"message_id": {"$regex": "@um\\.test$"}})
    db.trash.delete_many({"coll": "connect_settings", "doc.tag": {"$regex": "^umrevoked-"}})


def inject(adm, to, subject="Question", body="Hello there, Email: q@gmail.com", frm="Ann Lee <ann@example.com>"):
    mid = secrets.token_hex(8) + SUFFIX
    raw = (f"From: {frm}\r\nTo: {to}\r\nSubject: {subject}\r\nMessage-ID: <{mid}>\r\n"
           f"Date: Tue, 01 Sep 2026 10:00:00 -0500\r\nContent-Type: text/plain; charset=utf-8\r\n\r\n{body}\r\n")
    r = adm.post(f"{API}/admin/triage/inject", json={"raw": raw}, timeout=120)
    assert r.ok, r.text
    return r.json(), mid


def listed(adm):
    r = adm.get(f"{API}/admin/inbound/unmatched", timeout=20)
    assert r.status_code == 200, r.text
    return r.json()


def item_of(adm, mid):
    return next((i for i in listed(adm)["items"] if i["message_id"] == mid), None)


# ---------- counting rules ----------
def test_plain_hello_mail_not_counted(ctx):
    _, _, _, adm = ctx
    res, mid = inject(adm, "hello@fieldworkopsdesk.com")
    assert res["action"] == "ignored" and res["reason"] == "no tag"
    res2, mid2 = inject(adm, "support@fieldworkopsdesk.com")
    assert res2["action"] == "ignored"
    assert item_of(adm, mid) is None and item_of(adm, mid2) is None


def test_google_system_mail_not_counted(ctx):
    _, _, _, adm = ctx
    res, mid = inject(adm, "hello@fieldworkopsdesk.com", subject="Security alert", frm="Google <no-reply@accounts.google.com>")
    assert res["action"] == "ignored"
    res2, mid2 = inject(adm, "hello@fieldworkopsdesk.com", subject="Gmail Forwarding Confirmation", frm="forwarding-noreply@google.com")
    assert res2["action"] == "ignored"
    assert item_of(adm, mid) is None and item_of(adm, mid2) is None


def test_bounce_not_counted(ctx):
    _, _, _, adm = ctx
    res, mid = inject(adm, "hello@fieldworkopsdesk.com", subject="Undelivered", frm="Mail Delivery Subsystem <mailer-daemon@googlemail.com>")
    assert res["action"] in ("ignored", "bounce")
    assert item_of(adm, mid) is None


def test_self_sent_not_counted(ctx):
    _, _, _, adm = ctx
    _, mid = inject(adm, "drafts+nosuchtag-um01@fieldworkopsdesk.com", subject="Weekly note", frm="Fieldwork <hello@fieldworkopsdesk.com>")
    assert item_of(adm, mid) is None


def test_unknown_plus_tag_counted_with_details(ctx):
    _, _, _, adm = ctx
    before = listed(adm)["count"]
    res, mid = inject(adm, "support+nosuchtag-um02@fieldworkopsdesk.com", subject="Broken heater")
    assert res["action"] == "unmatched"
    it = item_of(adm, mid)
    assert it and it["reason"] == "Unknown tag" and it["to"] == "support+nosuchtag-um02@fieldworkopsdesk.com"
    assert it["sender"] == "ann@example.com" and it["subject"] == "Broken heater" and it["received_at"] and it["can_process_now"]
    assert listed(adm)["count"] == before + 1


def test_revoked_tag_reason(ctx):
    db, _, _, adm = ctx
    tag = "umrevoked-" + secrets.token_hex(2)
    db.trash.insert_one({"coll": "connect_settings", "doc": {"_id": "gone", "tag": tag}, "deleted_at": "2026-09-01T00:00:00+00:00"})
    _, mid = inject(adm, f"leads+{tag}@fieldworkopsdesk.com")
    assert item_of(adm, mid)["reason"] == "Revoked tag"


def test_list_requires_admin(ctx):
    _, _, cl, _ = ctx
    assert requests.get(f"{API}/admin/inbound/unmatched", timeout=20).status_code == 401
    assert cl.get(f"{API}/admin/inbound/unmatched", timeout=20).status_code == 403


# ---------- assign ----------
def test_assign_files_through_normal_path(ctx):
    db, uid, cl, adm = ctx
    _, mid = inject(adm, "leads+nosuchtag-um03@fieldworkopsdesk.com", subject="New job", body="Name: Bo Diaz\nEmail: bo.diaz@gmail.com\nNeed a quote")
    it = item_of(adm, mid)
    r = adm.post(f"{API}/admin/inbound/unmatched/{it['id']}/assign", json={"client_id": uid, "route": "leads"}, timeout=60)
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "assigned"
    assert db.inbound_leads.find_one({"client_id": uid, "history.message_id": mid})
    assert item_of(adm, mid) is None
    assert db.triage_unmatched.find_one({"message_id": mid})["assigned"]["client_id"] == uid
    assert db.safety_log.find_one({"event": "unmatched_assigned", "message_id": mid, "client_id": uid, "route": "leads"})
    assert adm.post(f"{API}/admin/inbound/unmatched/{it['id']}/assign", json={"client_id": uid, "route": "leads"}, timeout=20).status_code == 409


def test_assign_without_tool_access_is_refused(ctx):
    _, uid, _, adm = ctx
    _, mid = inject(adm, "drafts+nosuchtag-um04@fieldworkopsdesk.com")
    it = item_of(adm, mid)
    r = adm.post(f"{API}/admin/inbound/unmatched/{it['id']}/assign", json={"client_id": uid, "route": "drafts"}, timeout=60)
    assert r.status_code == 409
    assert item_of(adm, mid) is not None


def test_assign_bad_client_404(ctx):
    _, _, _, adm = ctx
    _, mid = inject(adm, "support+nosuchtag-um05@fieldworkopsdesk.com")
    it = item_of(adm, mid)
    assert adm.post(f"{API}/admin/inbound/unmatched/{it['id']}/assign", json={"client_id": "nope", "route": "support"}, timeout=20).status_code == 404


# ---------- dismiss ----------
def test_dismiss_one(ctx):
    db, _, _, adm = ctx
    _, mid = inject(adm, "reviews+nosuchtag-um06@fieldworkopsdesk.com")
    it = item_of(adm, mid)
    r = adm.post(f"{API}/admin/inbound/unmatched/{it['id']}/dismiss", json={}, timeout=20)
    assert r.status_code == 200 and r.json()["status"] == "dismissed"
    assert item_of(adm, mid) is None
    assert db.triage_unmatched.find_one({"message_id": mid})["status"] == "dismissed"
    assert db.safety_log.find_one({"event": "unmatched_dismissed", "message_id": mid, "all_from_tag": False})


def test_dismiss_all_from_tag(ctx):
    db, _, _, adm = ctx
    mids = [inject(adm, "support+nosuchtag-um07@fieldworkopsdesk.com", subject=f"S{i}")[1] for i in range(3)]
    _, other = inject(adm, "support+nosuchtag-um08@fieldworkopsdesk.com")
    it = item_of(adm, mids[0])
    r = adm.post(f"{API}/admin/inbound/unmatched/{it['id']}/dismiss", json={"all_from_tag": True}, timeout=20)
    assert r.status_code == 200 and "3" in r.json()["message"]
    assert all(item_of(adm, m) is None for m in mids)
    assert item_of(adm, other) is not None


# ---------- KPI alert follows unreviewed count ----------
def test_kpi_alert_tracks_unreviewed(ctx):
    _, _, _, adm = ctx
    _, mid = inject(adm, "support+nosuchtag-um09@fieldworkopsdesk.com")
    n = listed(adm)["count"]

    def metric():
        d = adm.get(f"{API}/admin/kpis", params={"period": "30d", "refresh": "true"}, timeout=60).json()
        return next(m for m in d["sections"]["health"] if m["key"] == "inbound_unmatched")
    m = metric()
    assert m["value"] == n and m["alert"]["href"] == "/admin#unmatched"
    assert m["alert"]["text"] == f"{n} forwarded email{'s' if n != 1 else ''} need{'' if n != 1 else 's'} review."
    for i in listed(adm)["items"]:
        if i["message_id"].endswith(SUFFIX):
            adm.post(f"{API}/admin/inbound/unmatched/{i['id']}/dismiss", json={}, timeout=20)
    left = listed(adm)["count"]
    m2 = metric()
    assert m2["value"] == left and (m2["alert"] is None) == (left == 0)
