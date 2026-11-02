from conftest import admin_c, sfx, BASE
import httpx


def test_home_contact_lead_in_admin():
    email = f"tscheck-p23home-{sfx()}@example.com"
    r = httpx.post(f"{BASE}/contact", json={"name": "tscheck", "email": email, "message": "tscheck homepage contact message", "form": "home"}, timeout=30)
    assert r.status_code in (200, 201), r.text
    assert r.json()["form"] == "home" and r.json()["source"] == "contact"
    adm = admin_c()
    people = adm.get("/admin/leads").json()["people"]
    row = [p for p in people if p["email"] == email]
    assert row and "contact" in row[0]["sources"], row
    adm.post("/admin/leads/delete", json={"emails": [email], "confirm": email})


def test_home_contact_validation():
    r = httpx.post(f"{BASE}/contact", json={"name": "", "email": "bad", "message": "", "form": "home"}, timeout=30)
    assert r.status_code in (400, 422), r.text
