# ruff: noqa: F403, F405
from conftest import *
BANNED = ["legal", "lawyer", "court", "collection", "credit agenc", "late fee", "interest", "penalt"]
def test_manual_csv_reminders():
    c, e, u = trial_user("p8bcsv")
    s = sfx()
    r = c.post("/portal/chaser", json={"customer_name": "tscheck M", "customer_email": "delivered+m@resend.dev", "invoice_number": f"TS-{s}-M", "amount": 100, "currency": "USD", "issue_date": "2026-10-01", "due_date": "2026-12-30", "pay_link": ""})
    assert r.status_code in (200, 201), r.text
    c.post(f"/portal/chaser/{r.json()['id']}/status", json={"action": "pause"})
    rows = ["customer_name,customer_email,invoice_number,amount,issue_date,due_date"]
    for i in range(3): rows.append(f"tscheck C{i},delivered+c{i}@resend.dev,TS-{s}-{i},{100+i},2026-10-01,2026-12-30")
    rows.append(f"tscheck D,delivered+d@resend.dev,TS-{s}-0,50,2026-10-01,2026-12-30")
    rows.append(f"tscheck B,not-an-email,TS-{s}-9,50,2026-10-01,2026-12-30")
    r = c.post("/portal/chaser/import", json={"csv": "\n".join(rows)})
    assert r.status_code == 200, r.text
    b = r.json(); assert b["summary"] == "Imported 3, skipped 2" and len(b["reasons"]) == 2 and all(x["reason"] for x in b["reasons"]), b
    w = c.post("/portal/chaser/settings/write")
    assert w.status_code == 200, w.text
    st = c.get("/portal/chaser/settings").json()["steps"]
    assert len(st) == 5
    for x in st:
        t = (x["subject"] + " " + x["body"]).lower()
        assert "{invoice_number}" in t and "{amount}" in t, x
        assert not any(bw in t for bw in BANNED), x
        assert "\u2014" not in t
    for i in c.get("/portal/chaser").json():
        if f"TS-{s}" in i.get("invoice_number", ""): c.post(f"/portal/chaser/{i['id']}/status", json={"action": "pause"})
