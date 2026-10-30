# ruff: noqa: F403, F405
from conftest import *
def _b(c): return {t["slug"]: t["status"] for t in c.get("/billing").json()["tools"]}
def test_comp_and_revoke():
    c, email, _b0 = register("p8comp"); uid = _b0["user"]["id"]; a = admin_c()
    assert c.post("/portal/tools/email/draft", json={"email": "Hi, can I move my booking?", "intent": "Answer"}).status_code in (402, 403)
    assert a.post(f"/admin/clients/{uid}/tools/email-reply-drafter/comp", json={"on": True}).status_code == 200
    assert _b(c)["email-reply-drafter"] == "active"
    assert c.post("/portal/tools/email/draft", json={"email": "Hi, can I move my booking?", "intent": "Answer"}).status_code == 200
    assert a.post(f"/admin/clients/{uid}/tools/email-reply-drafter/comp", json={"on": False}).status_code == 200
    assert c.post("/portal/tools/email/draft", json={"email": "Hi again", "intent": "Answer"}).status_code in (402, 403)
def test_seeded_entitlements():
    allt = {"website-chatbot", "email-reply-drafter", "review-replies", "lead-follow-up"}
    on = lambda b: {k for k, v in b.items() if v in ("active", "canceling")}
    assert on(_b(login(*NORTHSIDE))) == allt
    bl = login(*BRIGHTLINE); assert on(_b(bl)) == {"website-chatbot"}
    j = bl.get("/billing").json(); assert j["chats_used"] >= j["chats_limit"], j
    assert on(_b(login(*DEMO))) == set()
