from conftest import audit_payload
def test_ids(client):
    ids = [client.post("/audit", json=audit_payload("GPT 5.5", None, "ids")).json()["report_id"] for _ in range(2)]
    assert ids[0] != ids[1] and all(len(i) == 12 for i in ids)
    assert client.get("/reports/tscheckXXXXXX").status_code == 404
