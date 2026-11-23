from datetime import datetime, timezone
from p32_helpers import C, Cl, db
import pytest

@pytest.fixture(scope="module")
def pair():
    a, b = Cl("cra", crm=True), Cl("crb")
    db.crm_records.insert_many([{"_id": f"tscheck-p32-crm-{i}-{a.sfx}", "client_id": a.uid, "first_name": n, "last_name": "Zed", "email": a.a(f"crm{i}"),
                                 "created_at": datetime.now(timezone.utc).isoformat(), "sync": {"status": "Not connected"}} for i, n in enumerate(["Dana", "Eli"])])
    yield a, b; a.cleanup(); b.cleanup()

def test_crm_picker(pair):
    a, b = pair
    r = a.c.get(f"{C}/contacts", params={"q": "zed"}); assert r.status_code == 200, r.text
    assert {c["first_name"] for c in r.json()} == {"Dana", "Eli"}
    r = b.c.get(f"{C}/contacts")
    assert r.status_code == 403 and r.json()["detail"] == "Turn on CRM Data Entry to pick from your contacts."
