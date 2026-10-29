from conftest import audit_payload
def test_unreachable(client):
    r = client.post("/audit", json=audit_payload("GPT 5.5", "https://tscheck-nonexistent-zz9.invalid", "unreach"))
    assert r.status_code == 200, r.text[:300]
    rep = client.get(f"/reports/{r.json()['report_id']}").json()
    print(rep["website"]); assert rep["opportunities"]
def test_no_url(client):
    r = client.post("/audit", json=audit_payload("GPT 5.5", None, "nourl"))
    assert r.status_code == 200, r.text[:300]
