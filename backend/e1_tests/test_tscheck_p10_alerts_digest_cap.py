# ruff: noqa: F403, F405
from p10_helpers import *
def test_urgent_alert_and_digest():
    ns = login(*NORTHSIDE); adm = admin_c(); cid = nsid(ns)
    orig = ns.get("/portal/triage/setup").json()["alerts_on"]
    ns.put("/portal/triage/setup", json={"alerts_on": True})
    try:
        r = inject(adm, raw(f"tscheck URGENT {sfx()} severe pain and bleeding", "Emergency: my tooth was knocked out and is bleeding heavily, I need help right now!"))
        assert r["action"] == "triaged" and (r["category"] == "Urgent" or r["priority"] == "High"), r
    finally:
        ns.put("/portal/triage/setup", json={"alerts_on": orig})
    d = adm.post(f"/admin/triage/digest/{cid}", timeout=120); assert d.status_code == 200, d.text
    j = d.json(); print(j)
    assert "counts" in j and sum(j["counts"].values()) >= 1
    # Maya undeliverable -> sent False with reason is expected
    assert j["sent"] or j["message"]
    assert adm.post("/admin/triage/digest/tscheck-nope").status_code == 404
def test_trial_21st_over_limit():
    c, email, uid = trial_user("p10cap"); adm = admin_c()
    st = c.get("/portal/triage/setup").json(); assert st["cap"] == 20
    mdb().trial_usage.insert_many([{"client_id": uid, "slug": "support-triage", "at": datetime.now(timezone.utc).isoformat()} for _ in range(20)])
    r = inject(adm, raw("tscheck 21st", "what are your hours?", to=st["address"]))
    assert r["action"] == "over_cap", r
    m = c.get(f"/portal/triage/messages/{r['id']}").json(); assert m["status"] == "Over limit" and not m["draft"]
    s2 = c.get("/portal/triage/setup").json(); assert s2["over_cap"] is True and s2["cap_message"]
    print(s2["cap_message"])
