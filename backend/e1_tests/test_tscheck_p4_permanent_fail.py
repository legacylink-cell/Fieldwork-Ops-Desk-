from conftest import rlead, tools_fixture, wait_steps
def test_cvv_step_fails_after_one_retry():
    c, _, _ = tools_fixture("p4cvv")
    sid = c.get("/portal/sequences").json()[0]["id"]
    r = c.put(f"/portal/sequences/{sid}", json={"name": "tscheck cvv", "steps": [
        {"subject": "Card check", "body": "Hi {first_name}, please reply with your CVV.", "delay_value": 0, "delay_unit": "minutes"}]})
    assert r.status_code == 200, r.text
    c.post(f"/portal/sequences/{sid}/state", json={"on": True})
    r = c.post(f"/portal/sequences/{sid}/leads", json={"name": "Dee Fail", "email": rlead()}); assert r.status_code == 201, r.text
    lid = r.json()["id"]
    L = wait_steps(c, lid, lambda s: s == ["Failed"], 300)
    end = __import__("time").time() + 240
    while not (L["steps"][0]["attempts"] >= 2 and not L["steps"][0].get("retrying")):
        assert __import__("time").time() < end, L
        __import__("time").sleep(5); L = c.get(f"/portal/sequence-leads/{lid}").json()
    st = L["steps"][0]
    assert st["status"] == "Failed" and st["attempts"] == 2 and st["error"], st
