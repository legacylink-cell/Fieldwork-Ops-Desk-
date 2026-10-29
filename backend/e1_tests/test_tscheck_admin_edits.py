from conftest import BASE, ADMIN, DEMO, sfx, login, register  # noqa: F401
def test_admin_adds():
    c, email, body = register("edit"); cid = body["user"].get("_id") or body["user"].get("id")
    a = login(*ADMIN); before = c.get("/portal/summary").json()["totals"]
    assert a.post(f"/admin/clients/{cid}/savings", json={"month":"2026-01","hours":10,"dollars":300}).status_code in (200,201)
    assert a.post(f"/admin/clients/{cid}/projects", json={"name":"tscheck-proj"}).status_code in (200,201)
    assert a.post(f"/admin/clients/{cid}/automations", json={"name":"tscheck-auto"}).status_code in (200,201)
    assert a.post(f"/admin/clients/{cid}/invoices", json={"number":"tscheck-inv","date":"2026-01-05","amount":99}).status_code in (200,201)
    s = c.get("/portal/summary").json()
    assert s["totals"]["hours"] - before["hours"] == 10 and s["totals"]["dollars"] - before["dollars"] == 300
    t = str(s); assert "tscheck-proj" in t and "tscheck-auto" in t and "tscheck-inv" in t
