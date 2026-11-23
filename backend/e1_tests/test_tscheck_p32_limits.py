from datetime import datetime, timezone
import httpx
from p32_helpers import C, BASE, fixture, db
from core import current_month
cl = fixture("lim")

def test_invalid_dupes_cap(cl):
    rs = [{"email": cl.a("x"), "first_name": "X"}, {"email": cl.a("x").upper()}, {"email": "not-an-email"}]
    pv = cl.preview(rs)
    st = {r["email"]: r["status"] for r in pv["recipients"]}
    assert st["not-an-email"] == "invalid" and pv["duplicates_removed"] == 1 and pv["sending"] == 1
    big = [{"email": cl.a(f"b{i}")} for i in range(51)]
    r = cl.c.post(f"{C}/drafts", json={"subject": "s", "notes": "", "body": "b", "recipients": big})
    if r.status_code == 200:
        r = cl.c.post(f"{C}/drafts/{r.json()['id']}/send", json={"confirm": True})
    assert r.status_code in (400, 422) and ("50" in r.text), r.text  # API rejects; friendly copy is UI-side
    assert not cl.caps("b0")

def test_unsubscribe_and_over_limit(cl):
    d = cl.draft([{"email": cl.a("u1"), "first_name": "U"}, {"email": cl.a("u2"), "first_name": "V"}])
    cl.c.post(f"{C}/drafts/{d['id']}/send", json={"confirm": True}); cl.wait(d["id"])
    link = db.triage_unsub_links.find_one({"client_id": cl.uid, "email": cl.a("u1")})
    r = httpx.post(f"{BASE}/unsubscribe/{link['_id']}"); assert r.status_code == 200 and "Fieldwork" not in r.text, r.text
    st = {x["email"]: x["status"] for x in cl.preview([{"email": cl.a("u1")}, {"email": cl.a("u2")}])["recipients"]}
    assert st[cl.a("u1")] == "unsubscribed" and st[cl.a("u2")] == "ok"
    left = cl.preview([])["emails_left"]
    db.triage_msgs.insert_many([{"_id": f"tscheck-p32-fill-{i}-{cl.sfx}", "client_id": cl.uid, "message_id": f"tscheck-p32-fill-{i}-{cl.sfx}", "processed": True,
                                 "month": current_month(), "status": "Done", "subject": "x", "from_email": "x@x.co",
                                 "received_at": datetime.now(timezone.utc).isoformat()} for i in range(left - 1)])
    d = cl.draft([{"email": cl.a(f"o{i}")} for i in range(3)])
    r = cl.c.post(f"{C}/drafts/{d['id']}/send", json={"confirm": True})
    assert r.status_code == 422 and r.json()["detail"].startswith("You have 1 email left this month"), r.text
    assert not cl.caps("o0")
