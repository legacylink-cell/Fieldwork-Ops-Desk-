from p31_helpers import make_env, db
env = make_env("p31an")

def test_answers(env):
    mid, orig = env.new_msg("Whitening cost?")
    m = env.reply(mid, "Hi, it is $200.").json()
    sid = [e for e in m["thread"] if e["kind"] == "sent"][0]["message_id"]
    _, r = env.raw("Re: Whitening cost?", "Can I book it?", extra=f"In-Reply-To: <{sid}>\r\n")
    j = env.inject(r); assert j["action"] == "thread_reply" and j["id"] == mid, j
    m = env.get(mid); assert m["status"] == "Open" and m["marker"] == "New reply" and m["draft"]
    fwd = db.mail_capture.find_one({"to": env.client, "subject": {"$regex": "^Reply from"}})
    assert fwd and fwd["headers"]["Reply-To"] == env.cust
    _, r = env.raw("Re: Whitening cost?", "Also evenings?")
    assert env.inject(r)["id"] == mid
    _, r = env.raw("Totally different", "Do you sell gift cards?")
    j = env.inject(r); assert j["action"] == "triaged" and j["id"] != mid
