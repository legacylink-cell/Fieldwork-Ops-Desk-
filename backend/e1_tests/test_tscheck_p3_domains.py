import httpx
from conftest import BASE, HOST, active_client_fixture, wchat
def test_domain_lock_and_limit():
    c, _, _ = active_client_fixture("p3dom")
    c.post("/portal/chatbot/faqs", json={"question":"Opening hours?","answer":"9 to 5 weekdays"})
    pid = c.get("/portal/chatbot").json()["bot"]["public_id"]
    assert c.post("/portal/chatbot/domains", json={"domain": HOST}).status_code == 200
    r = c.post("/portal/chatbot/domains", json={"domain": "tscheck-second.example"})
    assert r.status_code == 422 and "upgrade" in r.text.lower(), r.text
    r = wchat(pid, "What are your opening hours?"); assert r.status_code == 200 and "9" in r.json()["reply"], r.text
    assert wchat(pid, "hi", origin="https://evil.example").status_code == 403
    assert httpx.get(f"{BASE}/widget/{pid}/config", headers={"Origin": "https://evil.example"}).status_code == 403
