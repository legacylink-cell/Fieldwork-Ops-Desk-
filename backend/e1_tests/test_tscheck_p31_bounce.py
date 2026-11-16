from p31_helpers import make_env, db, dsn
env = make_env("p31bo")

def test_bounce(env):
    mid, _ = env.new_msg("Insurance?")
    m = env.reply(mid, "Hi, yes we take most plans.").json()
    sid = [e for e in m["thread"] if e["kind"] == "sent"][0]["message_id"]
    j = env.inject(dsn(sid, env.cust)); assert j["action"] == "bounce", j
    m = env.get(mid); s = [e for e in m["thread"] if e.get("message_id") == sid][0]
    assert s["status"] == "Not delivered" and s["reason"] and m["status"] == "Open" and m["marker"] == "Not delivered"
    row = [x for x in env.c.get("/portal/triage/messages").json() if x["id"] == mid][0]; assert row["marker"] == "Not delivered"
    note = db.mail_capture.find_one({"to": env.client, "subject": {"$regex": "^Your reply to .* was not delivered$"}})
    assert note and "/portal/triage?open=" in note["text"]
