from conftest import BASE, ADMIN, DEMO, sfx, login, register  # noqa: F401
def test_request_quote():
    c, email, body = register("req"); cat = c.get("/catalog").json(); item = cat[0]
    r = c.post("/portal/requests", json={"catalog_id": item.get("_id") or item.get("id"), "note": "tscheck"}); assert r.status_code in (200,201), r.text
    rid = r.json().get("_id") or r.json().get("id")
    assert r.json()["status"] == "Requested"
    a = login(*ADMIN); assert rid in a.get("/admin/requests").text
    p = a.patch(f"/admin/requests/{rid}", json={"status": "Quoted"}); assert p.status_code == 200, p.text
    assert c.get(f"/portal/requests/{rid}").json()["status"] == "Quoted"
