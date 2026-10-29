from conftest import mdb, rlead, tools_fixture, two_step, wait_steps
def test_test_send_and_dup():
    c, _, _ = tools_fixture("p4test", resend=True)
    sid = two_step(c)
    r = c.post(f"/portal/sequences/{sid}/test"); assert r.status_code == 200, r.text
    lt = r.json()["last_test"]; assert lt["status"] == "Sent" and lt["message_id"], lt
    em = rlead(); assert c.post(f"/portal/sequences/{sid}/leads", json={"name": "Jo", "email": em}).status_code == 201
    for bad in [em, "not-an-email"]:
        r = c.post(f"/portal/sequences/{sid}/leads", json={"name": "Jo", "email": bad})
        assert r.status_code == 422 and "That email is invalid or already enrolled" in r.text, r.text
def test_off_rejects_and_two_steps_send():
    c, _, uid = tools_fixture("p4send")
    sid = two_step(c, 1, 1, on=False)
    r = c.post(f"/portal/sequences/{sid}/leads", json={"name": "Jo", "email": rlead()}); assert r.status_code == 409, r.text
    c.post(f"/portal/sequences/{sid}/state", json={"on": True})
    r = c.post(f"/portal/sequences/{sid}/leads", json={"name": "Jo Tester", "email": rlead()}); assert r.status_code == 201, r.text
    lid = r.json()["id"]
    L = wait_steps(c, lid, lambda s: s == ["Sent", "Sent"], 300)
    assert all(s["message_id"] for s in L["steps"])
    from datetime import datetime
    for s in L["steps"]:
        lag = (datetime.fromisoformat(s["sent_at"]) - datetime.fromisoformat(s["due_at"])).total_seconds()
        assert lag < 120, s
    ids = [s["message_id"] for s in L["steps"]]
    assert mdb().email_log.count_documents({"client_id": uid, "message_id": {"$in": ids}}) == 2
