from conftest import audit_payload
def test_bad_email(client):
    for e in ["", "notanemail"]:
        p = audit_payload("GPT 5.5", None, "bademail"); p["email"] = e
        r = client.post("/audit", json=p)
        assert r.status_code in (400, 422), (e, r.status_code)
