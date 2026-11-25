# Phase 32 hotfix retest: test-send goes only to the client; guards; no side effects.
from p32_helpers import C, Cl, db
import pytest

@pytest.fixture()
def cl():
    x = Cl("tg"); yield x; x.cleanup()

def R(cl): return [{"email": cl.a(n), "first_name": n.title()} for n in ("xa", "xb", "xc")]
def hits(cl, n): return list(db.mail_capture.find({"$or": [{"to": cl.a(n)}, {"cc": cl.a(n)}, {"bcc": cl.a(n)}]}))

def test_only_client_and_no_side_effects(cl):
    d = cl.draft(R(cl), subject="[Test] Hours")
    left = cl.preview(R(cl))["emails_left"]
    r = cl.c.post(f"{C}/drafts/{d['id']}/test"); assert r.status_code == 200, r.text
    assert r.json()["message"] == f"Test sent to {cl.email}"
    mine = list(db.mail_capture.find({"to": cl.email}))
    assert len(mine) == 1 and not mine[0].get("cc") and not mine[0].get("bcc") and mine[0]["subject"].startswith("[Test] ")
    assert all(hits(cl, n) == [] for n in ("xa", "xb", "xc"))
    assert db.triage_msgs.count_documents({"client_id": cl.uid}) == 0
    assert cl.preview(R(cl))["emails_left"] == left
    assert cl.c.get(f"{C}/drafts/{d['id']}").json()["status"] == "draft"
    assert cl.c.post(f"{C}/drafts/{d['id']}/send", json={"confirm": True}).status_code == 200
    assert cl.wait(d["id"])["message"] == "Sent to 3 of 3 people"
    for n in ("xa", "xb", "xc"):
        g = list(db.mail_capture.find({"to": cl.a(n)}))
        assert len(g) == 1 and not g[0]["subject"].lower().startswith("[test]")

def test_profile_email_is_recipient(cl):
    db.users.update_one({"_id": cl.uid}, {"$set": {"business.email": cl.a("xa")}})
    d = cl.draft(R(cl)); r = cl.c.post(f"{C}/drafts/{d['id']}/test")
    assert r.status_code == 422 and r.json()["detail"].startswith(f"Your test would go to {cl.a('xa')}, which is also on your recipient list"), r.text
    assert db.mail_capture.count_documents({"to": {"$regex": cl.sfx}}) == 0

def test_invalid_own_email(cl):
    db.users.update_one({"_id": cl.uid}, {"$set": {"business.email": "nope"}})
    d = cl.draft(R(cl)); r = cl.c.post(f"{C}/drafts/{d['id']}/test")
    assert r.status_code == 422 and r.json()["detail"] == "Add your email in Business profile so we can send you a test.", r.text
    assert db.mail_capture.count_documents({"to": {"$regex": cl.sfx}}) == 0

def test_multi_send_client_copy_skipped(cl):
    db.users.update_one({"_id": cl.uid}, {"$set": {"business.email": cl.a("xb")}})
    d = cl.draft(R(cl), subject="Hi {first_name}")
    assert cl.c.post(f"{C}/drafts/{d['id']}/send", json={"confirm": True}).status_code == 200
    cl.wait(d["id"])
    for n in ("xa", "xb", "xc"):
        g = hits(cl, n); assert len(g) == 1 and g[0]["subject"] == f"Hi {n.title()}", (n, [x["subject"] for x in g])
