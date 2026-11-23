from p32_helpers import C, fixture
cl = fixture("dr")

def test_draft_persist_and_idempotent(cl):
    d = cl.draft([{"email": cl.a("d1"), "first_name": "D"}], subject="tscheck draft keep")
    assert d["id"] in {x["id"] for x in cl.c.get(f"{C}/drafts").json()}
    assert cl.c.get(f"{C}/drafts/{d['id']}").json()["subject"] == "tscheck draft keep"
    for _ in range(3): cl.c.post(f"{C}/drafts/{d['id']}/send", json={"confirm": True})
    cl.wait(d["id"])
    cl.c.post(f"{C}/drafts/{d['id']}/send", json={"confirm": True})
    assert len(cl.caps("d1")) == 1
