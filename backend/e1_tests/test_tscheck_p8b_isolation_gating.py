# ruff: noqa: F403, F405
from conftest import *
def test_cross_client_404_and_trial_caps():
    a, ea, ua = trial_user("p8biso")
    b, eb, ub = trial_user("p8biso2")
    a.post("/portal/quotes/rates", json={"name": "Fix", "unit": "each", "unit_price": 10, "description": "Fix"})
    q = a.post("/portal/quotes/draft", json={"customer": {"name": "X", "email": "delivered+x@resend.dev"}, "job": "Fix a tap"}).json()
    inv = a.post("/portal/chaser", json={"customer_name": "X", "customer_email": "delivered+x@resend.dev", "invoice_number": "TS-" + sfx(), "amount": 5, "currency": "USD", "issue_date": "2026-10-01", "due_date": "2026-12-30", "pay_link": ""}).json()
    a.post(f"/portal/chaser/{inv['id']}/status", json={"action": "pause"})
    t = a.post("/portal/onboarding/generate", json={"service": "Dog grooming"}).json()
    assert b.get(f"/portal/quotes/{q['id']}").status_code == 404
    assert b.get(f"/portal/quotes/{q['id']}/pdf").status_code == 404
    assert b.get(f"/portal/chaser/{inv['id']}").status_code == 404
    assert b.put(f"/portal/onboarding/templates/{t['id']}", json={"name": "h", "pack": t["pack"], "form": []}).status_code == 404
    assert b.get(f"/portal/onboarding/templates/{t['id']}/pdf").status_code == 404
    assert httpx.get(f"{BASE}/public/quotes/{'z'*32}").status_code == 404
    # trial caps: quotes 3
    for _ in range(2): a.post("/portal/quotes/draft", json={"customer": {"name": "X", "email": ""}, "job": "Fix a tap"})
    r = a.post("/portal/quotes/draft", json={"customer": {"name": "X", "email": ""}, "job": "Fix a tap"})
    assert r.status_code == 402 and "trial allowance" in r.text, r.text
    a.post("/portal/onboarding/generate", json={"service": "Dog grooming"})
    r = a.post("/portal/onboarding/generate", json={"service": "Dog grooming"}); assert r.status_code == 402, r.text
    for _ in range(4):
        x = a.post("/portal/chaser", json={"customer_name": "X", "customer_email": "delivered+x@resend.dev", "invoice_number": "TS-" + sfx(), "amount": 5, "currency": "USD", "issue_date": "2026-10-01", "due_date": "2026-12-30", "pay_link": ""})
        if x.status_code < 300: a.post(f"/portal/chaser/{x.json()['id']}/status", json={"action": "pause"})
    r = a.post("/portal/chaser", json={"customer_name": "X", "customer_email": "delivered+x@resend.dev", "invoice_number": "TS-" + sfx(), "amount": 5, "currency": "USD", "issue_date": "2026-10-01", "due_date": "2026-12-30", "pay_link": ""})
    assert r.status_code == 402, r.text
def test_locked_tool_402_and_catalog():
    t = login(*DEMO)
    for p in ["/portal/quotes", "/portal/chaser", "/portal/onboarding/templates"]:
        assert t.get(p).status_code == 402, p
    cat = httpx.get(f"{BASE}/tools/catalog").json()
    items = cat if isinstance(cat, list) else cat.get("tools", cat)
    assert len(items) == 10, items
