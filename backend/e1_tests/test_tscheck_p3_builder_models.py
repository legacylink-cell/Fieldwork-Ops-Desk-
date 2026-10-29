import pytest
from conftest import active_client_fixture
def test_crawl_real_and_bad():
    c, _, _ = active_client_fixture("p3crawl")
    r = c.post("/portal/chatbot/crawl", json={"url": "https://example.com"}, timeout=90)
    assert r.status_code == 200, r.text; assert r.json()["bot"]["pages_read"] >= 1
    r = c.post("/portal/chatbot/crawl", json={"url": "https://tscheck-nope-zz9.invalid"}, timeout=90)
    assert r.status_code == 422 and "add your faqs below instead" in r.text.lower()
@pytest.mark.parametrize("model", ["Claude Sonnet 5.5", "GPT 5.5", "Gemini 3.1 Pro"])
def test_preview_faq_each_model(model):
    c, _, _ = active_client_fixture("p3model", company="tscheck Lakeview Bakery")
    assert c.post("/portal/chatbot/faqs", json={"question":"What time do you open on Sunday?","answer":"We open at 7:30am on Sundays."}).status_code in (200,201)
    r = c.put("/portal/chatbot/settings", json={"name":"Pip","greeting":"Hi there","accent":"#AA3355","tone":"Friendly","model":model}); assert r.status_code == 200, r.text
    r = c.post("/portal/chatbot/preview", json={"message":"When do you open on Sunday?"}, timeout=120)
    assert r.status_code == 200, r.text
    assert "7:30" in r.text, r.text[:400]
