from p31_helpers import make_env, db
env = make_env("p31hd")

def test_outgoing_headers(env):
    mid, orig = env.new_msg("Parking?")
    text = "Hi,\n\nParking is free behind the building.\n\nPat"
    m = env.reply(mid, text).json(); s = [e for e in m["thread"] if e["kind"] == "sent"][0]
    cap = db.mail_capture.find_one({"message_id": s["message_id"]})
    assert cap and cap["bcc"] == env.client and cap["headers"]["Reply-To"] == env.addr
    assert cap["headers"]["In-Reply-To"] == f"<{orig}>" and cap["text"] == text == s["text"]
