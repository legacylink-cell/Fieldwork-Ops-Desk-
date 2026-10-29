from conftest import BASE, ADMIN, DEMO, sfx, login, register  # noqa: F401
def test_thread():
    c, email, body = register("msg"); cid = body["user"]["_id"] if body["user"].get("_id") else body["user"]["id"]
    m = f"tscheck-msg-{sfx()}"; assert c.post("/portal/messages", json={"body": m}).status_code in (200,201)
    a = login(*ADMIN); assert m in a.get("/admin/messages").text
    rep = f"tscheck-reply-{sfx()}"; assert a.post(f"/admin/clients/{cid}/messages", json={"body": rep}).status_code in (200,201)
    assert rep in c.get("/portal/messages").text
