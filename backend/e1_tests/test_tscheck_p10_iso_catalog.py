# ruff: noqa: F403, F405
from p10_helpers import *
def test_cross_client_404_and_catalog():
    login(*NORTHSIDE); adm = admin_c()
    r = inject(adm, raw(f"tscheck iso {sfx()}", "do you open sundays?")); mid = r["id"]
    c, email, uid = trial_user("p10iso")
    assert c.get(f"/portal/triage/messages/{mid}").status_code == 404
    assert c.patch(f"/portal/triage/messages/{mid}", json={"status": "Done"}).status_code == 404
    assert c.post(f"/portal/triage/messages/{mid}/reply", json={"draft": "hi"}).status_code == 404
    items = httpx.get(BASE + "/tools/catalog").json()
    st = next(t for t in items if t["slug"] == "support-triage")
    assert len(items) == 11 and st["setup"] == 2000 and st["monthly"] == 129
