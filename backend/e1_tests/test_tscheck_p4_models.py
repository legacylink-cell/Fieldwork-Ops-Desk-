import pytest
from conftest import time, tools_fixture
@pytest.mark.parametrize("m", ["Claude Sonnet 5.5", "GPT 5.5", "Gemini 3.1 Pro"])
def test_model(m):
    c, _, _ = tools_fixture("p4model")
    assert c.put("/portal/tools/model", json={"model": m}).status_code == 200
    sid = c.get("/portal/sequences").json()[0]["id"]
    for path, body in [("/portal/tools/email/draft", {"email": "Do you open Saturdays?", "intent": "Answer"}),
                       ("/portal/tools/review/draft", {"review": "Great service", "stars": 5, "platform": "Google"}),
                       (f"/portal/sequences/{sid}/write", {"index": 0, "delay_value": 5, "delay_unit": "minutes"})]:
        t = time.time(); r = c.post(path, json=body); el = time.time() - t
        assert r.status_code == 200, (path, r.text); assert r.json()["model"] == m, r.json()
        assert el < 15, (path, el)
