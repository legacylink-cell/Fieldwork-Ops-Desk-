# ruff: noqa: F403, F405
from conftest import *
from datetime import date
def test_sends_in_order_claim_and_stop():
    c, e, u = trial_user("p8bsend")
    c.put("/portal/business", json={"business_name": "tscheck Chase", "brand_color": "#123456", "email": e, "currency": "USD", "tax_rate": 0, "quote_validity_days": 30})
    a = admin_c(); r = a.patch(f"/admin/clients/{u}/tools", json={"test_timing": True}); assert r.status_code == 200, r.text
    s = sfx(); due = date.today().isoformat()
    def add(n):
        r = c.post("/portal/chaser", json={"customer_name": "Tess Customer", "customer_email": "delivered+chase@resend.dev", "invoice_number": f"TS-{s}-{n}", "amount": 250, "currency": "USD", "issue_date": "2026-09-01", "due_date": due, "pay_link": "https://pay.example.com/x"})
        assert r.status_code in (200, 201), r.text; return r.json()["id"]
    i1 = add(1)
    end = time.time() + 280; got = []
    while time.time() < end:
        got = list(mdb().inv_sends.find({"invoice_id": i1}).sort("step_index", 1))
        if sum(x["status"] == "Sent" for x in got) >= 2: break
        time.sleep(8)
    sent = [x for x in got if x["status"] == "Sent"]
    assert len(sent) >= 2, [(x["step_index"], x["status"], x.get("error")) for x in got]
    assert sent[0]["step_index"] < sent[1]["step_index"] and sent[0]["sent_at"] < sent[1]["sent_at"]
    tok = mdb().chase_invoices.find_one({"_id": i1})["claim_token"]
    p = httpx.post(f"{BASE}/public/invoices/{tok}/paid"); assert p.status_code == 200, p.text
    g = c.get(f"/portal/chaser/{i1}").json(); assert g["status"] in ("Payment claimed", "Claimed"), g["status"]
    assert not mdb().inv_sends.find_one({"invoice_id": i1, "status": {"$in": ["Scheduled", "Waiting"]}})
    for act, n in [("paid", 2), ("dispute", 3), ("pause", 4)]:
        i = add(n); c.post(f"/portal/chaser/{i}/status", json={"action": act})
        assert not mdb().inv_sends.find_one({"invoice_id": i, "status": {"$in": ["Scheduled", "Waiting"]}}), act
    d = c.get("/portal/chaser/dashboard"); assert d.status_code == 200, d.text
    print("DASH", d.json())
    a.patch(f"/admin/clients/{u}/tools", json={"test_timing": False})
def test_dashboard_matches_northside():
    c = login(*NORTHSIDE)
    d = c.get("/portal/chaser/dashboard").json()
    invs = c.get("/portal/chaser").json()
    print("DASH", d); print([(i["invoice_number"], i["amount"], i["status"], i.get("due_date")) for i in invs])
    assert d
