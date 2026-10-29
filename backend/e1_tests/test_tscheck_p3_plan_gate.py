from conftest import register, HOST
def test_no_plan_gated_and_checkout_url():
    c, _, _ = register("p3gate")
    r = c.get("/portal/chatbot"); assert r.status_code == 200 and r.json()["active"] is False
    r = c.put("/portal/chatbot/settings", json={"name":"X","greeting":"hi","accent":"#112233","tone":"Friendly","model":"Claude Sonnet 5.5"})
    assert r.status_code == 402 and "Pick a plan to switch on your chatbot" in r.text
    r = c.post("/billing/checkout", json={"plan": "starter", "origin_url": "https://"+HOST})
    assert r.status_code == 200, r.text
    assert "stripe.com" in r.text, r.text[:300]
