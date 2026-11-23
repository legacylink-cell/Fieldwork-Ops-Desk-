from p32_helpers import C, fixture, db
cl = fixture("ts")

def test_test_send(cl):
    d = cl.draft([{"email": cl.a("r1"), "first_name": "Rae"}])
    left = cl.preview([])["emails_left"]
    r = cl.c.post(f"{C}/drafts/{d['id']}/test"); assert r.status_code == 200, r.text
    assert r.json()["message"] == f"Test sent to {cl.email}"
    t = list(db.mail_capture.find({"to": cl.email, "subject": {"$regex": r"^\[Test\] "}}))
    assert len(t) == 1 and not cl.caps("r1")
    assert cl.preview([])["emails_left"] == left
