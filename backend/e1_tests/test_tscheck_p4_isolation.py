from conftest import rlead, tools_fixture, two_step
def test_cross_client_404():
    b, _, _ = tools_fixture("p4isob"); sid = two_step(b, 60, 60)
    lid = b.post(f"/portal/sequences/{sid}/leads", json={"name": "Jo", "email": rlead()}).json()["id"]
    hid = b.post("/portal/tools/review/draft", json={"review": "ok", "stars": 4, "platform": "Google"}).json()["id"]
    a, _, _ = tools_fixture("p4isoa")
    for m, p, body in [("GET", f"/portal/sequences/{sid}", None), ("PUT", f"/portal/sequences/{sid}", {"name": "x", "steps": [{"subject": "s", "body": "b", "delay_value": 1, "delay_unit": "days"}]}),
                       ("POST", f"/portal/sequences/{sid}/state", {"on": False}), ("GET", f"/portal/sequences/{sid}/leads", None),
                       ("POST", f"/portal/sequences/{sid}/leads", {"name": "x", "email": rlead()}), ("POST", f"/portal/sequences/{sid}/test", None),
                       ("GET", f"/portal/sequence-leads/{lid}", None), ("POST", f"/portal/sequence-leads/{lid}/status", {"status": "Stop"}),
                       ("GET", f"/portal/tools/history/{hid}", None)]:
        r = a.request(m, p, json=body); assert r.status_code == 404, (m, p, r.status_code)
    assert b.get(f"/portal/sequences/{sid}").json()["on"] is True
