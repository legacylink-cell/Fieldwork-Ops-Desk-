import subprocess
from conftest import BASE, admin_c, httpx, mdb, rlead, time, tools_fixture, two_step, wait_steps
def test_suspend_blocks_sends():
    c, _, uid = tools_fixture("p4susp"); a = admin_c()
    sid = two_step(c, 1, 1)
    lid = c.post(f"/portal/sequences/{sid}/leads", json={"name": "Jo", "email": rlead()}).json()["id"]
    assert a.patch(f"/admin/clients/{uid}/tools", json={"suspended": True}).status_code == 200
    time.sleep(100)
    st = mdb().seq_sends.find({"lead_id": lid}); assert all(s["status"] != "Sent" for s in st)
    a.patch(f"/admin/clients/{uid}/tools", json={"suspended": False})
def test_cap():
    c, _, uid = tools_fixture("p4cap"); a = admin_c()
    sid = two_step(c, 0, 0)
    assert a.patch(f"/admin/clients/{uid}/tools", json={"email_limit_override": 1}).status_code == 200
    lid = c.post(f"/portal/sequences/{sid}/leads", json={"name": "Jo", "email": rlead()}).json()["id"]
    wait_steps(c, lid, lambda s: s[0] == "Sent", 90); time.sleep(40)
    assert c.get(f"/portal/sequence-leads/{lid}").json()["steps"][1]["status"] != "Sent"
    s = c.get(f"/portal/sequences/{sid}").json(); assert s["limit_reached"] is True
    r = c.post(f"/portal/sequences/{sid}/test"); assert r.status_code == 429 and "You've reached this month's email limit" in r.text
    assert mdb().email_log.count_documents({"client_id": uid}) == 1
def test_restart_exactly_once():
    c, _, uid = tools_fixture("p4restart")
    sid = two_step(c, 0, 1)
    lids = [c.post(f"/portal/sequences/{sid}/leads", json={"name": f"Jo{i}", "email": rlead()}).json()["id"] for i in range(3)]
    subprocess.run(["sudo", "supervisorctl", "restart", "backend"], check=False, capture_output=True)
    for _ in range(40):
        try:
            if httpx.get(f"{BASE}/auth/me").status_code: break
        except Exception: time.sleep(2)
    for lid in lids: wait_steps(c, lid, lambda s: s == ["Sent", "Sent"], 300)
    for lid in lids:
        to = mdb().seq_leads.find_one({"_id": lid})["email"]
        assert mdb().email_log.count_documents({"client_id": uid, "to": to}) == 2, lid
