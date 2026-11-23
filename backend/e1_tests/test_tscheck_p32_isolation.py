from p32_helpers import C, Cl
import pytest

@pytest.fixture(scope="module")
def pair():
    a, b = Cl("isa", crm=True), Cl("isb")
    yield a, b; a.cleanup(); b.cleanup()

def test_isolation(pair):
    a, b = pair
    d = b.draft([{"email": b.a("v"), "first_name": "V"}])
    assert a.c.get(f"{C}/drafts/{d['id']}").status_code in (403, 404)
    assert a.c.put(f"{C}/drafts/{d['id']}", json={"subject": "hack"}).status_code in (403, 404)
    assert a.c.post(f"{C}/drafts/{d['id']}/send", json={"confirm": True}).status_code in (403, 404)
    assert a.c.post(f"{C}/drafts/{d['id']}/test").status_code in (403, 404)
    assert a.c.delete(f"{C}/drafts/{d['id']}").status_code in (403, 404)
    assert d["id"] not in {x["id"] for x in a.c.get(f"{C}/drafts").json()}
    assert b.c.get(f"{C}/drafts/{d['id']}").json()["subject"] == "Holiday hours" and not b.caps("v")
