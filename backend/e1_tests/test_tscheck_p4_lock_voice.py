from conftest import BRIGHTLINE, NORTHSIDE, login, tools_fixture
def test_starter_locked():
    s = login(*BRIGHTLINE); t = s.get("/portal/tools").json()
    assert t["access"] is False and "Available on Growth and Pro" in (t["message"] or ""), t
    r = s.post("/portal/tools/email/draft", json={"email": "hi", "intent": "Answer"}); assert r.status_code == 402, r.text
def test_voice_saves():
    c, _, _ = tools_fixture("p4voice")
    v = {"description": "tscheck dental", "tone": "Warm", "signoff": "Tess", "avoid": ["cheap"]}
    assert c.put("/portal/tools/voice", json=v).status_code == 200
    assert c.get("/portal/tools").json()["voice"] == v
def test_northside_voice_seeded():
    v = login(*NORTHSIDE).get("/portal/tools").json()["voice"]
    assert v["signoff"] == "Maya" and "cheap" in [a.lower() for a in v["avoid"]], v
