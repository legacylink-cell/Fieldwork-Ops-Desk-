# ruff: noqa: F403, F405
from conftest import *
def test_checkout_review_replies_639_and_stays_locked():
    c, email, uid = trial_user("p8co", verify=False)
    r = c.post("/billing/checkout", json={"tool": "review-replies"}); assert r.status_code == 200, r.text
    s = stripe_mod().checkout.Session.retrieve(r.json()["session_id"])
    assert s.amount_total == 63900, s.amount_total
    assert s.cancel_url.endswith("checkout=cancelled&tool=review-replies")
    b = {t["slug"]: t["status"] for t in c.get("/billing").json()["tools"]}
    assert b["review-replies"] not in ("active", "canceling"), b
def test_checkout_unauth_rejected(client):
    assert client.post("/billing/checkout", json={"tool": "review-replies"}).status_code in (401, 403)
