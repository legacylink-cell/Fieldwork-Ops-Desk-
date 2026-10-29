import httpx
from conftest import BASE, ADMIN, DEMO, sfx, login, register  # noqa: F401
def test_signup_dup_short_wrong():
    c, email, body = register("auth")
    assert body["user"]["email"] == email
    assert c.get("/auth/me").status_code == 200
    a = httpx.post(BASE+"/auth/register", json={"name":"x","company":"x","email":email,"password":"Passw0rd!x"})
    assert a.status_code >= 400 and "already exists" in a.text, a.text
    s = httpx.post(BASE+"/auth/register", json={"name":"x","company":"x","email":f"tscheck-auth-{sfx()}@example.com","password":"12345"})
    assert s.status_code >= 400 and "8 characters" in s.text, s.text
    w = httpx.post(BASE+"/auth/login", json={"email":email,"password":"wrongpass1"})
    assert w.status_code == 401 and "incorrect" in w.text, w.text
def test_google_session_exists():
    r = httpx.post(BASE+"/auth/google/session", json={"session_id":"tscheck-bogus"})
    assert r.status_code in (400,401), r.status_code
