import httpx
from conftest import BASE, ADMIN, DEMO, sfx, login, register  # noqa: F401
def test_catalog_crud():
    a = login(*ADMIN); slug = f"tscheck-cat-{sfx()}"
    r = a.post("/admin/catalog", json={"name": slug, "slug": slug, "setup_price": 100, "monthly_price": 10, "hours_per_week": 1}); assert r.status_code in (200,201), r.text
    iid = r.json().get("_id") or r.json().get("id")
    a.patch(f"/admin/catalog/{iid}", json={"setup_price": 777})
    assert any(i["slug"]==slug and i["setup_price"]==777 for i in httpx.get(BASE+"/catalog").json())
    a.patch(f"/admin/catalog/{iid}", json={"hidden": True})
    assert slug not in httpx.get(BASE+"/catalog").text and httpx.get(BASE+f"/catalog/{slug}").status_code == 404
    assert a.delete(f"/admin/catalog/{iid}").status_code in (200,204)
    assert slug not in a.get("/admin/catalog").text
def test_leads():
    a = login(*ADMIN); L = a.get("/admin/leads").json()
    assert all("source" in l and "created_at" in l for l in L) and any(l.get("report_id") for l in L)
