from p31_helpers import make_env
env = make_env("p31au")

def test_auto_and_dedupe(env):
    mid, _ = env.new_msg("Filling question")
    m = env.reply(mid, "Hi, yes.").json(); sid = [e for e in m["thread"] if e["kind"] == "sent"][0]["message_id"]
    env.c.patch(f"/portal/triage/messages/{mid}", json={"status": "Done"})
    n = len(env.get(mid)["thread"])
    _, r = env.raw("Automatic reply: Re: Filling question", "Away.", extra=f"Auto-Submitted: auto-replied\r\nIn-Reply-To: <{sid}>\r\n")
    assert env.inject(r)["action"] == "thread_reply"
    _, r2 = env.raw("Out of office: Re: Filling question", "Back Monday.")
    assert env.inject(r2)["action"] == "thread_reply"
    m = env.get(mid); assert m["status"] == "Done" and len(m["thread"]) == n + 2
    assert env.inject(r2)["action"] == "duplicate"
    assert len(env.get(mid)["thread"]) == n + 2
