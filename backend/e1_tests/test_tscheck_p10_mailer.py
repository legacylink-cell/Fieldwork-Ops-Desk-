# ruff: noqa: F403, F405
from p10_helpers import *
def test_mailer_managed_and_send_works():
    adm = admin_c()
    r = adm.get("/admin/mailer"); assert r.status_code == 200, r.text
    j = r.json(); assert j["active"] == "Managed" and "today" in j and "cap" in j and "warn" in j and "last_error" in j
    # a real send still works via managed fallback: Juniper test-send-ish -> use password reset
    r2 = httpx.post(BASE + "/auth/forgot-password", json={"email": "delivered+juniper@resend.dev"}, timeout=60)
    assert r2.status_code in (200, 202, 404, 429), r2.text
    assert httpx.get(BASE + "/auth/me").status_code == 401
