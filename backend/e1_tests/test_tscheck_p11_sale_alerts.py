# ruff: noqa: F403, F405
from conftest import *


def test_comp_sends_no_sale_alert():
    c, email, b = register("p11comp"); uid = b["user"]["id"]; a = admin_c()
    r = a.post(f"/admin/clients/{uid}/tools/email-reply-drafter/comp", json={"on": True})
    assert r.status_code == 200, r.text
    assert mdb().sale_alerts.count_documents({"client_id": uid}) == 0


def test_unpaid_session_poll_sends_no_alert_and_unauth_rejected(client):
    c, email, uid = trial_user("p11unpaid", verify=False)
    r = c.post("/billing/checkout", json={"tool": "review-replies"}); assert r.status_code == 200, r.text
    sid = r.json()["session_id"]
    for _ in range(2):
        p = c.get(f"/billing/session/{sid}"); assert p.status_code == 200, p.text
        assert p.json()["payment_status"] != "paid"
    assert mdb().sale_alerts.count_documents({"_id": sid}) == 0
    assert client.get(f"/billing/session/{sid}").status_code in (401, 403)
