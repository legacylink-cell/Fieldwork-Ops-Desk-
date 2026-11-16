from p31_helpers import make_env, db
env = make_env("p31se")

def test_sent_entry_and_draft_clears(env):
    mid, _ = env.new_msg("Saturday hours?")
    text = "Hi Casey,\n\nYes, open Saturday 9 to 1.\n\nPat"
    r = env.reply(mid, text); assert r.status_code == 200, r.text
    m = r.json(); sent = [e for e in m["thread"] if e["kind"] == "sent"]
    assert len(sent) == 1 and sent[0]["status"] == "Sent" and sent[0]["to"] == env.cust and sent[0]["bcc"] == env.client
    assert m["marker"] == "Sent" and m.get("draft") != text
    lst = env.c.get("/portal/triage/messages").json()
    row = [x for x in lst if x["id"] == mid][0]; assert row.get("marker") == "Sent", row

def test_send_failure_keeps_open(env):
    _, r = env.raw("Book next week", "Can I book?", frm=f"Fay <fail-{env.sfx}@capture.fieldwork.test>")
    mid = env.inject(r)["id"]
    res = env.reply(mid, "Hi Fay, yes."); assert res.status_code >= 400
    m = env.get(mid); assert m["status"] == "Open" and not [e for e in m["thread"] if e["kind"] == "sent"]
