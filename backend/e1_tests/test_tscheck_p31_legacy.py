import uuid
from p31_helpers import make_env, db
env = make_env("p31lg")

def test_legacy_reply(env):
    lid = "tscheck-p31-" + uuid.uuid4().hex
    db.triage_msgs.insert_one({"_id": lid, "client_id": env.uid, "message_id": f"tscheck-legacy-{env.sfx}", "from_name": "Old", "from_email": env.cust,
        "subject": "Old q", "body": "Old body", "received_at": "2026-10-01T10:00:00+00:00", "category": "Question", "priority": "Normal",
        "summary": "Old", "draft": "Old reply text", "status": "Done", "replied_at": "2026-10-01T11:00:00+00:00",
        "reply_message_id": f"tscheck-legacy-sent-{env.sfx}", "reply_count": 1, "processed": True})
    m = env.get(lid)
    assert m["status"] == "Done" and m["thread"][0]["legacy"] and m["thread"][0]["text"] == "Old reply text"
