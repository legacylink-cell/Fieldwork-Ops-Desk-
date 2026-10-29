import httpx
from conftest import BASE, HOST, admin_c, active_client_fixture, wchat
def test_suspend_unsuspend_then_cancel():
    c, _, uid = active_client_fixture("p3susp")
    pid = c.get("/portal/chatbot").json()["bot"]["public_id"]
    assert c.post("/portal/chatbot/domains", json={"domain": HOST}).status_code == 200
    assert httpx.get(f"{BASE}/widget/{pid}/config", headers={"Origin": "https://"+HOST}).status_code == 200
    a = admin_c()
    assert a.patch(f"/admin/clients/{uid}/tools", json={"suspended": True}).status_code == 200
    assert wchat(pid, "hello").status_code == 423
    assert a.patch(f"/admin/clients/{uid}/tools", json={"suspended": False}).status_code == 200
    assert httpx.get(f"{BASE}/widget/{pid}/config", headers={"Origin": "https://"+HOST}).status_code == 200
    r = a.post(f"/admin/clients/{uid}/billing/cancel"); assert r.status_code == 200, r.text
    assert "Inactive" in r.text
    assert wchat(pid, "hello").status_code == 402
