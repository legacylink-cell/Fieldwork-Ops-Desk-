# ruff: noqa: F403, F405
from conftest import *
def test_buy_review_replies_in_trial():
    c, email, uid = trial_user("p8buy")
    r = c.post("/billing/checkout", json={"tool": "review-replies"}); assert r.status_code == 200, r.text
    s = stripe_mod().checkout.Session.retrieve(r.json()["session_id"]); assert s.amount_total == 63900 and not s.discounts
    fake_paid(uid, "review-replies")
    b = c.get("/billing").json(); st = {t["slug"]: t["status"] for t in b["tools"]}
    assert st["review-replies"] == "active" and all(st[k] == "trial" for k in st if k != "review-replies"), st
    assert b["active_count"] == 1 and not b["discount_active"]
