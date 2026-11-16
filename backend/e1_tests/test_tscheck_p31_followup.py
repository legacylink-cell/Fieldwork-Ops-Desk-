from p31_helpers import make_env, db
env = make_env("p31fu")

def test_followup(env):
    mid, orig = env.new_msg("Crown question")
    m = env.reply(mid, "Hi, yes.").json(); s1 = [e for e in m["thread"] if e["kind"] == "sent"][0]["message_id"]
    amid, r = env.raw("Re: Crown question", "How long?", extra=f"In-Reply-To: <{s1}>\r\nReferences: <{orig}> <{s1}>\r\n")
    env.inject(r)
    m = env.reply(mid, "About an hour.").json(); sent = [e for e in m["thread"] if e["kind"] == "sent"]
    assert len(sent) == 2
    h = db.mail_capture.find_one({"message_id": sent[1]["message_id"]})["headers"]
    assert h["In-Reply-To"] == f"<{amid}>" and orig in h["References"] and s1 in h["References"]
