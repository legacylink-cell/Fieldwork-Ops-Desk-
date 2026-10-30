# ruff: noqa: F403, F405
from conftest import *
def test_generate_send_submit():
    c, e, u = trial_user("p8bonb")
    r = c.post("/portal/onboarding/generate", json={"service": "Monthly bookkeeping for small cafes"})
    assert r.status_code in (200, 201), r.text
    t = r.json(); pk = t["pack"]
    assert pk["welcome"] and pk["timeline"] and pk["checklist"] and pk["faqs"] and pk["contact"], pk
    import json as J
    blob = J.dumps(pk)
    assert "[To confirm: " in blob, "expected at least one [To confirm] blank"
    r = c.post(f"/portal/onboarding/templates/{t['id']}/send", json={"name": "Cafe Tscheck", "email": "delivered+onb@resend.dev", "reminders_on": False})
    assert r.status_code == 422 and "Fill in every [To confirm: ...] blank" in r.text, r.text
    import re
    filled = J.loads(re.sub(r"\[To confirm: [^\]]*\]", "tscheck filled", blob))
    form = t["form"] + [{"label": "tscheck Start date", "type": "date", "required": True}]
    r = c.put(f"/portal/onboarding/templates/{t['id']}", json={"name": t["name"], "pack": filled, "form": form})
    assert r.status_code == 200, r.text; t2 = r.json()
    for _ in range(3):
        r = c.post(f"/portal/onboarding/templates/{t['id']}/send", json={"name": "Cafe Tscheck", "email": "delivered+onb@resend.dev", "reminders_on": False})
        if r.status_code != 429 and "couldn't send" not in r.text: break
        time.sleep(60)
    assert r.status_code in (200, 201), r.text
    snd = mdb().onboarding_sends.find_one({"template_id": t["id"]}, sort=[("_id", -1)]) or mdb().onboarding_sends.find_one({"client_id": u})
    tok = snd["token"]; assert len(tok) >= 20
    g = httpx.get(f"{BASE}/public/onboarding/{tok}"); assert g.status_code == 200 and "noindex" in g.headers.get("x-robots-tag", "")
    s = httpx.post(f"{BASE}/public/onboarding/{tok}/submit", json={"answers": {}})
    req = [f["id"] for f in t2["form"] if f["required"]]
    assert s.status_code == 422 and all(i in s.json()["errors"] for i in req), s.text
    ans = {}
    for f in t2["form"]:
        v = {"date": "2026-12-01", "email": "delivered+x@resend.dev", "phone": "5550142", "checkbox": True,
             "single_choice": (f["options"] or ["a"])[0], "multiple_choice": (f["options"] or ["a"])[:1]}.get(f["type"], "tscheck answer")
        ans[f["id"]] = v
    s = httpx.post(f"{BASE}/public/onboarding/{tok}/submit", json={"answers": ans}); assert s.status_code == 200, s.text
    sends = c.get("/portal/onboarding/sends").json()
    mine = [x for x in sends if x.get("template_id") == t["id"] or x.get("name") == "Cafe Tscheck"]
    assert mine and mine[0]["status"] == "Completed" and mine[0].get("answers"), mine[:1]
    assert "Cafe Tscheck" in c.get("/portal/notifications").text
