# ruff: noqa: F403, F405
from conftest import *
def test_signup_verify_starts_trial_and_link_reuse():
    c, email, uid = trial_user("p8tv", verify=False)
    t = c.get("/portal/trial").json(); assert t["email_verified"] is False and t["status"] is None
    tok = vtoken(email)
    r = c.post("/auth/verify", json={"token": tok}); assert r.status_code == 200, r.text
    t = c.get("/portal/trial").json(); assert t["status"] == "running" and t["days_left"] == 14 and len(t["meters"]) == 4
    assert all(x["status"] == "trial" for x in c.get("/billing").json()["tools"])
    n = mdb().email_verifications.count_documents({"user_id": uid})
    r2 = httpx.post(BASE + "/auth/verify", json={"token": tok})
    assert "Your email is already verified. Sign in to continue." in r2.text, r2.text
    assert mdb().email_verifications.count_documents({"user_id": uid}) == n
def test_expired_link_unverified_resends():
    c, email, uid = trial_user("p8tx", verify=False)
    r = httpx.post(BASE + "/auth/verify", json={"token": vtoken(email, expired=True)})
    assert "This link has expired. We've sent you a new one." in r.text, r.text
def test_one_trial_per_normalised_email():
    c, email, uid = trial_user("p8dup")
    s = sfx(); e2 = f"Delivered+other-{s}@resend.dev"
    c2 = httpx.Client(base_url=BASE, timeout=60)
    r = c2.post("/auth/register", json={"name": "T", "company": f"tscheck-p8dup2-{s}", "email": e2, "password": "Passw0rd!x"}); assert r.status_code in (200, 201)
    c2.headers["Authorization"] = "Bearer " + r.json()["access_token"]; c2.cookies.clear()
    c2.post("/auth/verify", json={"token": vtoken(e2.lower())})
    t = c2.get("/portal/trial").json(); assert t["status"] != "running", t
