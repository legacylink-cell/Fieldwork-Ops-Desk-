from conftest import sfx, login, HOST, active_client_fixture, wchat
def test_brightline_at_limit_refused():
    s = login("sam@brightlinebikes.co", "Brightline-Demo-2026")
    b = s.get("/portal/chatbot").json(); pid = b["bot"]["public_id"]; dom = (b["bot"]["domains"] or [HOST])[0]
    r = wchat(pid, "hi", origin="https://" + dom)
    assert r.status_code == 429 and "resting for now" in r.text, (r.status_code, r.text)
def test_lead_capture_isolated_and_stats():
    c, _, _ = active_client_fixture("p3lead", company="tscheck Lakeview Bakery")
    c.post("/portal/chatbot/faqs", json={"question":"Can I book a cake tasting?","answer":"Yes, leave your name and email and we'll book you in."})
    pid = c.get("/portal/chatbot").json()["bot"]["public_id"]; c.post("/portal/chatbot/domains", json={"domain": HOST})
    v = "tscheck-" + sfx(); em = f"tscheck-lead-{sfx()}@example.com"
    r = wchat(pid, "I'd like to book a cake tasting please", visitor=v); assert r.status_code == 200; conv = r.json()["conversation_id"]
    r = wchat(pid, f"My name is Jo Tester and my email is {em}", conv=conv, visitor=v); assert r.status_code == 200
    st = c.get("/portal/chatbot/stats").json()
    assert st["chats_used"] >= 1 and st["chats_limit"] is not None
    assert any(l["email"] == em for l in st["leads"]), st["leads"]
    assert any(x["id"] == conv for x in st["conversations"])
    assert c.get(f"/portal/chatbot/conversations/{conv}").status_code == 200
    other, _, _ = active_client_fixture("p3leadother")
    assert not any(l["email"] == em for l in other.get("/portal/chatbot/stats").json()["leads"])
    assert other.get(f"/portal/chatbot/conversations/{conv}").status_code == 404
    m = login("maya@northsidedental.co", "Northside-Demo-2026")
    assert not any(l["email"] == em for l in m.get("/portal/chatbot/stats").json()["leads"])
