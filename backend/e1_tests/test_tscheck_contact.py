import uuid
from conftest import login, ADMIN
def test_contact(client):
    s = uuid.uuid4().hex[:8]; em = f"tscheck-contact-{s}@example.com"
    r = client.post("/contact", json={"name": "tscheck", "email": em, "company": "tscheck co", "message": "hi"})
    assert r.status_code in (200, 201), r.text[:200]
    leads = login(*ADMIN).get("/leads").json()
    leads = leads if isinstance(leads, list) else leads.get("leads", leads.get("items", []))
    assert any(l.get("email") == em and l.get("source") == "contact" for l in leads)
def test_contact_empty(client):
    assert client.post("/contact", json={}).status_code in (400, 422)
