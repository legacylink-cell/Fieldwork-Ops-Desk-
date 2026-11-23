import time, uuid
from p32_helpers import C, CAP, fixture, db, login
cl = fixture("ms")

def test_multi_send_and_reply_threads(cl):
    rs = [{"email": cl.a("brian"), "first_name": "Brian"}, {"email": cl.a("sam"), "first_name": "Sam"}]
    d = cl.draft(rs); left = cl.preview([])["emails_left"]
    r1 = cl.c.post(f"{C}/drafts/{d['id']}/send", json={"confirm": True})
    r2 = cl.c.post(f"{C}/drafts/{d['id']}/send", json={"confirm": True})
    assert r1.status_code == 200 and r2.status_code in (200, 409), (r1.text, r2.text)
    j = cl.wait(d["id"]); assert j["message"] == "Sent to 2 of 2 people", j
    for who in ("brian", "sam"):
        g = cl.caps(who); assert len(g) == 1, who
        h = g[0]["headers"]
        assert h["To"].count("@") == 1 and cl.a(who) in h["To"] and not g[0].get("bcc")
        assert cl.company in h["From"] and "hello@fieldworkopsdesk.com" in h["From"]
        assert h["Reply-To"] == f"support+{cl.tag}@fieldworkopsdesk.com" and "List-Unsubscribe" in h
        assert "/unsubscribe/" in g[0]["text"]
    assert len(list(db.mail_capture.find({"to": cl.email, "subject": {"$regex": "^Copy: "}}))) == 1
    assert cl.preview([])["emails_left"] == left - 2
    lst = cl.c.get("/portal/triage/messages").json()
    out = [m for m in lst if m.get("outbound")]
    assert len(out) == 2 and all(m["marker"] == "Sent" for m in out)
    m = db.triage_msgs.find_one({"client_id": cl.uid, "outbound": True, "from_email": cl.a("sam")})
    raw = (f"Message-ID: <tscheck-p32-ans-{uuid.uuid4().hex[:8]}@{CAP}>\r\nFrom: Sam <{cl.a('sam')}>\r\nTo: support+{cl.tag}@fieldworkopsdesk.com\r\n"
           f"Delivered-To: support+{cl.tag}@fieldworkopsdesk.com\r\nIn-Reply-To: <{m['reply_message_id']}>\r\nSubject: Re: {m['subject']}\r\n"
           f"Date: Mon, 23 Nov 2026 10:00:00 -0500\r\nContent-Type: text/plain\r\n\r\nOpen Saturday?\r\n")
    adm = login("admin@fieldwork.co", "Fieldwork-Admin-2026")
    for _ in range(4):
        res = adm.post("/admin/triage/inject", json={"raw": raw})
        if res.status_code != 429: break
        time.sleep(20)
    assert res.status_code == 200 and res.json()["id"] == m["_id"], res.text
