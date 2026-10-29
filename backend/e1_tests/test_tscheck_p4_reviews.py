from conftest import tools_fixture
def test_review_replies():
    c, _, _ = tools_fixture("p4review")
    r = c.post("/portal/tools/review/draft", json={"review": "Terrible. Waited 40 minutes and the receptionist was rude. Never again.", "stars": 1, "platform": "Google"})
    assert r.status_code == 200, r.text; o = r.json()["output"].lower()
    assert any(w in o for w in ["sorry", "apolog"]), o
    assert not any(w in o for w in ["refund", "discount", "% off", "free "]), o
    assert any(w in o for w in ["call", "email", "contact", "reach", "directly", "phone"]), o
    r = c.post("/portal/tools/review/draft", json={"review": "Wonderful team, so gentle with my kids!", "stars": 5, "platform": "Yelp"})
    assert r.status_code == 200; o = r.json()["output"].lower(); assert "thank" in o, o
