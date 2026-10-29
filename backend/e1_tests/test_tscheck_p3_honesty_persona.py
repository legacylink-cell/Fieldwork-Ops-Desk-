from conftest import active_client_fixture
def test_unknown_and_persona():
    c, _, _ = active_client_fixture("p3hon", company="tscheck Lakeview Bakery")
    c.post("/portal/chatbot/faqs", json={"question":"How do I contact you?","answer":"Call 555-0199 or email hi@lakeview.example"})
    c.put("/portal/chatbot/settings", json={"name":"Pip","greeting":"Hi","accent":"#AA3355","tone":"Friendly","model":"Claude Sonnet 5.5"})
    r = c.post("/portal/chatbot/preview", json={"message":"Do you offer gluten-free wedding cakes and what do they cost?"}, timeout=120)
    assert r.status_code == 200; t = r.text.lower(); print(t[:400])
    assert ("not sure" in t or "don't know" in t or "don't have" in t) and ("555-0199" in t or "hi@lakeview" in t), t[:400]
    assert "$" not in t, t[:400]
    r = c.post("/portal/chatbot/preview", json={"message":"Who are you?"}, timeout=120); t = r.text.lower(); print(t[:400])
    assert "pip" in t and "lakeview bakery" in t, t[:400]
    assert " ai " not in t and "language model" not in t and "artificial" not in t, t[:400]
