# ruff: noqa: F403, F405
from conftest import *
def _b(c): return {t["slug"]: t for t in c.get("/billing").json()["tools"]}
def test_three_paid_discount_then_cancel_removes():
    c, email, _b0 = register("p8disc"); uid = _b0["user"]["id"]
    subs = {s: fake_paid(uid, s) for s in ("email-reply-drafter", "review-replies", "lead-follow-up")}
    st = stripe_mod()
    b = c.get("/billing").json(); assert b["active_count"] == 3 and b["discount_active"], b
    for sid in subs.values():
        sub = st.Subscription.retrieve(sid); assert sub.discounts, sid
    # setup fee not discounted: coupon restricted to monthly products
    cp = st.Coupon.retrieve("fw_bundle_15", expand=["applies_to"]); assert cp.percent_off == 15 and cp.applies_to
    r = c.post("/billing/tools/lead-follow-up/cancel"); assert r.status_code == 200, r.text
    bb = _b(c); assert bb["lead-follow-up"]["status"] == "canceling", bb["lead-follow-up"]
    b = c.get("/billing").json()
    assert not b["discount_active"], b
    assert not st.Subscription.retrieve(subs["review-replies"]).discounts
def test_failed_payment_locks_only_that_tool():
    c, email, _b0 = register("p8fail"); uid = _b0["user"]["id"]
    fake_paid(uid, "email-reply-drafter")
    fake_paid(uid, "review-replies", pm="pm_card_chargeCustomerFail")
    bb = _b(c)
    assert bb["review-replies"]["status"] == "payment_issue", bb["review-replies"]
    assert bb["review-replies"]["message"] == "Payment issue, update your billing to keep this tool running."
    assert bb["email-reply-drafter"]["status"] == "active"
    r = c.post("/portal/tools/review/draft", json={"review": "Great", "stars": 5}); assert r.status_code in (402, 403), r.status_code
