# ruff: noqa: F403, F405
from p9_helpers import *
def test_crm_cap_and_isolation():
    a, _, _ = trial_user("p9isoa"); b, _, _ = trial_user("p9isob")
    ids = []
    for i in range(10):
        r = a.post("/portal/crm/records", json={"first_name": "T", "last_name": f"c{i}", "email": f"tscheck-{sfx()}@example.com"}); assert r.status_code in (200, 201), r.text
        ids.append(r.json()["id"])
    r = a.post("/portal/crm/records", json={"first_name": "T", "last_name": "x", "email": f"tscheck-{sfx()}@example.com"})
    assert r.status_code == 402 and "trial" in r.text.lower(), r.text
    assert b.put(f"/portal/crm/records/{ids[0]}", json={"first_name": "hack"}).status_code == 404
    assert b.delete(f"/portal/crm/records/{ids[0]}").status_code == 404
    ap = a.post("/portal/appointments", json={"customer_name": "tscheck iso", "start": (datetime.now(timezone.utc) + timedelta(days=9)).isoformat()}).json()
    assert b.post(f"/portal/appointments/{ap['id']}/cancel").status_code == 404
    rep = mdb().ops_reports.find_one({}, sort=[("created_at", -1)])
    if rep: assert b.get(f"/portal/ops-report/reports/{rep['_id']}").status_code == 404
