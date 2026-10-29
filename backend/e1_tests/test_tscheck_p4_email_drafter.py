from conftest import tools_fixture
EM = "Hi, I need to reschedule my cleaning on Tuesday to later in the week. What times do you have? Thanks, Jo"
def test_reply_voice_history_empty():
    c, _, _ = tools_fixture("p4email")
    c.put("/portal/tools/voice", json={"description": "Small dental clinic", "tone": "Friendly", "signoff": "Maya", "avoid": ["cheap"]})
    a = c.post("/portal/tools/email/draft", json={"email": EM, "intent": "Answer"}); assert a.status_code == 200, a.text
    o = a.json()["output"]; assert "Maya" in o[-80:] and "cheap" not in o.lower(), o
    assert a.json()["model"] == "Claude Sonnet 5.5"
    import re; assert not re.search(r"\b\d{1,2}(:\d\d)?\s?(am|pm)\b", o.lower()), "invented time: " + o
    b = c.post("/portal/tools/email/draft", json={"email": EM, "intent": "Answer"}); assert b.status_code == 200
    h = c.get("/portal/tools/history", params={"tool": "email"}).json(); items = h if isinstance(h, list) else h.get("items", h)
    ids = [x["id"] for x in items]; assert ids.index(b.json()["id"]) < ids.index(a.json()["id"]), ids
    e = c.post("/portal/tools/email/draft", json={"email": "  ", "intent": "Answer"})
    assert e.status_code == 422 and "Paste the email you want to reply to" in e.text, e.text
