import httpx
from conftest import BASE, ADMIN, DEMO, sfx, login, register  # noqa: F401
def test_roles_and_idor():
    for p in ["/leads", "/admin/clients", "/admin/catalog", "/admin/requests"]:
        assert httpx.get(BASE+p).status_code == 401, p
    c, _, _ = register("sec")
    for p in ["/leads", "/admin/clients", "/admin/overview"]:
        assert c.get(p).status_code == 403, p
    d = login(*DEMO)
    for kind in ["projects", "automations", "invoices", "savings"]:
        it = d.get(f"/portal/{kind}").json()[0]; iid = it.get("_id") or it.get("id")
        assert c.get(f"/portal/{kind}/{iid}").status_code == 404, kind
