# ruff: noqa: F403, F405
from p10_helpers import *
def test_reply_flow_filters():
    ns = login(*NORTHSIDE); adm = admin_c(); s = sfx()
    sender = f"delivered+tscheck-reply-{s}@resend.dev"
    r = inject(adm, raw(f"tscheck reply {s} invoice question", "How much was my last cleaning invoice and when is it due?", frm=f"Tess Reply <{sender}>"))
    assert r["action"] == "triaged"; mid = r["id"]
    b = ns.post(f"/portal/triage/messages/{mid}/reply", json={"draft": "Hi, it is [To confirm: amount]. Maya"})
    assert b.status_code == 422 and "Fill in the [To confirm] parts before sending." in b.text, b.text
    for _ in range(3):
        ok = ns.post(f"/portal/triage/messages/{mid}/reply", json={"draft": "Hi Tess, thanks for asking. We'll send the details shortly. Maya"}, timeout=90)
        if ok.status_code != 429: break
        time.sleep(30)
    assert ok.status_code == 200, ok.text
    assert ok.json()["status"] == "Done" and ok.json()["replied_at"]
    assert any(m["id"] == mid for m in ns.get("/portal/triage/messages", params={"q": sender}).json())
    assert all(m["status"] == "Done" for m in ns.get("/portal/triage/messages", params={"status": "Done"}).json())
    p = ns.patch(f"/portal/triage/messages/{mid}", json={"category": "Complaint", "status": "Open"}); assert p.status_code == 200
    assert p.json()["category"] == "Complaint"
    assert any(m["id"] == mid for m in ns.get("/portal/triage/messages", params={"category": "Complaint"}).json())
    assert ns.patch(f"/portal/triage/messages/{mid}", json={"status": "Done"}).json()["status"] == "Done"
    assert ns.patch(f"/portal/triage/messages/{mid}", json={"category": "Bogus"}).status_code == 422
