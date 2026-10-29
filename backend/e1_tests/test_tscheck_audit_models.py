import time, re, pytest
from conftest import audit_payload
@pytest.mark.parametrize("model", ["Claude Sonnet 5.5", "GPT 5.5", "Gemini 3.1 Pro"])
def test_audit_each_model(client, model):
    t = time.time()
    r = client.post("/audit", json=audit_payload(model, "https://example.com", "models"))
    el = time.time() - t
    assert r.status_code == 200, r.text[:300]
    rid = r.json()["report_id"]
    assert re.fullmatch(r"[A-Za-z0-9_-]{12}", rid)
    assert el < 60, el
    rep = client.get(f"/reports/{rid}").json()
    assert rep["model_label"] == model
    assert rep["opportunities"] and rep["roadmap"]
    print(model, rid, round(el,1))
