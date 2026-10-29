import httpx
from conftest import BASE, sfx, mdb
def test_demo_cap_and_ip_limit():
    db = mdb(); db.demo_runs.delete_many({})
    ip = "10.77." + str(int(sfx()[:2],16)) + ".9"; h = {"X-Forwarded-For": ip}
    r = httpx.post(f"{BASE}/demo", json={"url": "https://example.com"}, headers=h, timeout=90); assert r.status_code == 200, r.text
    did = r.json()["demo_id"]
    r = httpx.post(f"{BASE}/demo/{did}/chat", json={"message": "What is this site about?"}, timeout=120); assert r.status_code == 200
    print(r.text[:300]); assert "example" in r.text.lower() or "domain" in r.text.lower()
    db.demo_bots.update_one({"_id": did}, {"$set": {"messages_used": 10}})
    r = httpx.post(f"{BASE}/demo/{did}/chat", json={"message": "hi"}); assert r.status_code == 429
    for _ in range(4): httpx.post(f"{BASE}/demo", json={"url": "https://example.com"}, headers=h, timeout=90)
    r = httpx.post(f"{BASE}/demo", json={"url": "https://example.com"}, headers=h, timeout=90)
    assert r.status_code == 429 and "hit the demo limit" in r.text, r.text
    db.demo_runs.delete_many({})
