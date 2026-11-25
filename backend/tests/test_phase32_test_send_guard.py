# Phase 32 hotfix: "Send me a test" must only ever reach the client. All mail goes to the preview capture. Temporary clients, cleaned up.
import sys
import pytest
from fastapi import HTTPException

sys.path.insert(0, "/app/backend/e1_tests")
from p32_helpers import C, Cl, db  # noqa: E402

RCPTS = ["matt", "ann", "bo"]


@pytest.fixture()
def cl():
    x = Cl("guard")
    yield x
    x.cleanup()


def rs(cl, names=RCPTS):
    return [{"email": cl.a(n), "first_name": n.title()} for n in names]


def anywhere(cl, n):
    return list(db.mail_capture.find({"$or": [{"to": cl.a(n)}, {"bcc": cl.a(n)}]}))


def set_profile_email(cl, email):
    db.users.update_one({"_id": cl.uid}, {"$set": {"business.email": email}})


def test_test_goes_only_to_client_and_leaves_no_trace(cl):
    d = cl.draft(rs(cl))
    left = cl.preview(rs(cl))["emails_left"]
    r = cl.c.post(f"{C}/drafts/{d['id']}/test")
    assert r.status_code == 200, r.text
    assert r.json()["message"] == f"Test sent to {cl.email}"
    for n in RCPTS:
        assert anywhere(cl, n) == [], n
    mine = list(db.mail_capture.find({"to": cl.email}))
    assert len(mine) == 1 and mine[0]["bcc"] is None and mine[0]["subject"].startswith("[Test] ")
    assert db.triage_msgs.count_documents({"client_id": cl.uid}) == 0
    assert db.triage_send_log.count_documents({"client_id": cl.uid}) == 0
    assert cl.c.get(f"{C}/drafts/{d['id']}").json()["status"] == "draft"
    assert cl.preview(rs(cl))["emails_left"] == left
    log = list(db.triage_test_log.find({"client_id": cl.uid}))
    assert [x["to"] for x in log] == [cl.email]
    # the real send still goes to everyone: the test used no idempotency slot
    assert cl.c.post(f"{C}/drafts/{d['id']}/send", json={"confirm": True}).status_code == 200
    assert cl.wait(d["id"])["message"] == "Sent to 3 of 3 people"
    for n in RCPTS:
        got = list(db.mail_capture.find({"to": cl.a(n)}))
        assert len(got) == 1 and not got[0]["subject"].lower().startswith("[test]"), n


def test_profile_email_equal_to_recipient_blocks_test(cl):
    set_profile_email(cl, cl.a("matt"))
    d = cl.draft(rs(cl))
    r = cl.c.post(f"{C}/drafts/{d['id']}/test")
    assert r.status_code == 422 and "also on your recipient list" in r.json()["detail"]
    assert anywhere(cl, "matt") == [] and db.triage_test_log.count_documents({"client_id": cl.uid}) == 0


def test_account_email_on_recipient_list_blocks_test(cl):
    d = cl.draft([{"email": cl.email, "first_name": "Pat"}] + rs(cl, ["ann"]))
    r = cl.c.post(f"{C}/drafts/{d['id']}/test")
    assert r.status_code == 422
    assert db.mail_capture.count_documents({"to": cl.email}) == 0 and anywhere(cl, "ann") == []


def test_missing_own_email_blocks_test(cl):
    set_profile_email(cl, "not-an-email")
    d = cl.draft(rs(cl))
    r = cl.c.post(f"{C}/drafts/{d['id']}/test")
    assert r.status_code == 422 and "Business profile" in r.json()["detail"]
    for n in RCPTS:
        assert anywhere(cl, n) == []


def test_profile_email_used_for_test_and_never_a_recipient(cl):
    set_profile_email(cl, cl.a("front-desk"))
    d = cl.draft(rs(cl))
    assert cl.c.post(f"{C}/drafts/{d['id']}/test").json()["to"] == cl.a("front-desk")
    assert len(anywhere(cl, "front-desk")) == 1
    for n in RCPTS:
        assert anywhere(cl, n) == []


def test_real_send_strips_test_prefix_and_skips_copy_to_a_recipient(cl):
    set_profile_email(cl, cl.a("ann"))
    d = cl.draft(rs(cl), subject="[Test] Holiday hours")
    assert cl.c.post(f"{C}/drafts/{d['id']}/send", json={"confirm": True}).status_code == 200
    assert cl.wait(d["id"])["message"] == "Sent to 3 of 3 people"
    ann = anywhere(cl, "ann")
    assert len(ann) == 1 and ann[0]["subject"] == "Holiday hours" and ann[0]["bcc"] is None
    assert all(not m["subject"].lower().startswith(("[test]", "copy: [test]")) for m in db.mail_capture.find({"to": {"$regex": cl.sfx}}))


def test_one_to_one_bcc_is_client_not_recipient(cl):
    d = cl.draft(rs(cl, ["matt"]))
    assert cl.c.post(f"{C}/drafts/{d['id']}/send", json={"confirm": True}).status_code == 200
    cl.wait(d["id"])
    got = anywhere(cl, "matt")
    assert len(got) == 1 and got[0]["to"] == cl.a("matt") and got[0]["bcc"] == cl.email


def test_guard_refuses_any_recipient_address():
    from triage_compose import guard_test
    doc = {"_id": "u", "email": "me@capture.fieldwork.test", "business": {"business_name": "X"}}
    for addrs in (["matt@capture.fieldwork.test"], ["me@capture.fieldwork.test", "matt@capture.fieldwork.test"], []):
        with pytest.raises(HTTPException):
            guard_test(addrs, {"matt@capture.fieldwork.test"}, doc)
    guard_test(["me@capture.fieldwork.test"], {"matt@capture.fieldwork.test"}, doc)
