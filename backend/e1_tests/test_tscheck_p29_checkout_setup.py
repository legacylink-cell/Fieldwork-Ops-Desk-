import os, stripe
from dotenv import dotenv_values
from conftest import register, mdb
stripe.api_key = dotenv_values("/app/backend/.env")["STRIPE_SECRET_KEY"]
PRICES = {}
def _lines(sid):
    return [(li.amount_total, li.price.type) for li in stripe.checkout.Session.list_line_items(sid).data]
def test_self_setup_monthly_only():
    c, email, _ = register("p29self")
    cat = {t["slug"]: t for t in c.get("/billing").json().get("tools", [])} if isinstance(c.get("/billing").json(), dict) else {}
    r = c.post("/billing/checkout", json={"tool": "email-reply-drafter"})
    assert r.status_code == 200, r.text
    lines = _lines(r.json()["session_id"])
    assert len(lines) == 1 and lines[0][1] == "recurring", lines
    tx = mdb().payment_transactions.find_one({"session_id": r.json()["session_id"]}); assert tx["setup"] == "self"
def test_dfy_adds_one_time_setup():
    c, email, _ = register("p29dfy")
    r = c.post("/billing/checkout", json={"tool": "email-reply-drafter", "setup": "dfy"})
    assert r.status_code == 200, r.text
    lines = _lines(r.json()["session_id"])
    types = sorted(t for _, t in lines)
    assert types == ["one_time", "recurring"], lines
    s = stripe.checkout.Session.retrieve(r.json()["session_id"]); assert s.metadata.get("setup") == "dfy"
def test_bad_setup_value_rejected():
    c, email, _ = register("p29bad")
    assert c.post("/billing/checkout", json={"tool": "email-reply-drafter", "setup": "free"}).status_code == 422
