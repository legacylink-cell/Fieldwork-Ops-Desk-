from conftest import BASE, HOST, httpx, mdb, rlead, sfx, tools_fixture, two_step, wait_steps, wchat
def test_unsubscribe_and_stop():
    c, _, _ = tools_fixture("p4stop")
    sid = two_step(c, 0, 60)
    l1 = c.post(f"/portal/sequences/{sid}/leads", json={"name": "Un Sub", "email": rlead()}).json()["id"]
    l2 = c.post(f"/portal/sequences/{sid}/leads", json={"name": "Sto P", "email": rlead()}).json()["id"]
    wait_steps(c, l1, lambda s: s[0] == "Sent", 120)
    tok = mdb().seq_leads.find_one({"_id": l1})["unsub_token"]
    r = httpx.post(f"{BASE}/unsubscribe/{tok}"); assert r.status_code == 200 and "You're unsubscribed." in r.text, r.text
    assert [s["status"] for s in c.get(f"/portal/sequence-leads/{l1}").json()["steps"]] == ["Sent", "Stopped"]
    r = c.post(f"/portal/sequence-leads/{l2}/status", json={"status": "Stop"}); assert r.status_code == 200
    assert r.json()["steps"][1]["status"] == "Stopped", r.json()
def test_chatbot_auto_enroll():
    c, _, _ = tools_fixture("p4bot")
    sid = two_step(c, 0, 60)
    c.post("/portal/chatbot/faqs", json={"question": "Can I book a check-up?", "answer": "Yes, leave your name and email and we'll book you in."})
    pid = c.get("/portal/chatbot").json()["bot"]["public_id"]; c.post("/portal/chatbot/domains", json={"domain": HOST})
    v = "tscheck-" + sfx(); em = rlead()
    r = wchat(pid, "I'd like to book a check-up please", visitor=v); assert r.status_code == 200, r.text
    r = wchat(pid, f"My name is Jo Tester and my email is {em}", conv=r.json()["conversation_id"], visitor=v); assert r.status_code == 200
    leads = c.get(f"/portal/sequences/{sid}/leads").json()
    assert any(l["email"] == em and l["source"] == "chatbot" for l in leads), leads
