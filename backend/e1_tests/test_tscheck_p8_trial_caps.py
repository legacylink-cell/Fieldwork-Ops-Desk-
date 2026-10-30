# ruff: noqa: F403, F405
from conftest import *
def test_eleventh_draft_refused():
    c, email, uid = trial_user("p8cap")
    now = datetime.now(timezone.utc).isoformat()
    mdb().tool_history.insert_many([{"_id": f"tscheck-{sfx()}", "client_id": uid, "tool": "email", "output": "x", "model": "m", "created_at": now} for _ in range(10)])
    r = c.post("/portal/tools/email/draft", json={"email": "Can I book Tuesday?", "intent": "Answer"})
    assert r.status_code == 402 and "You've used your trial allowance for Email Reply Drafter. Get started to keep going." in r.text, r.text
def test_chatbot_one_site_and_50_chats():
    c, email, uid = trial_user("p8chat")
    c.get("/portal/chatbot")
    assert c.post("/portal/chatbot/domains", json={"domain": HOST}).status_code == 200
    r = c.post("/portal/chatbot/domains", json={"domain": "tscheck-second.example"}); assert r.status_code == 422, r.text
    pid = mdb().bots.find_one({"client_id": uid})["public_id"]
    now = datetime.now(timezone.utc).isoformat(); m = datetime.now(timezone.utc).strftime("%Y-%m")
    mdb().conversations.insert_many([{"client_id": uid, "bot_id": "tscheck", "visitor_id": f"tscheck-{i}", "origin": HOST, "month": m, "lead_captured": False, "created_at": now, "updated_at": now} for i in range(50)])
    r = wchat(pid, "Hello?"); assert r.status_code == 429 or "resting" in r.text, (r.status_code, r.text[:200])
