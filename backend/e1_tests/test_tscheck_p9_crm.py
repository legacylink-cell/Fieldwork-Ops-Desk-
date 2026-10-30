# ruff: noqa: F403, F405
from p9_helpers import *
DANA = "Met Dana Ortiz, Operations Manager at Ortiz Landscaping (ortizlandscaping.com). Phone 555-201-3344, dana@ortizlandscaping.com. Wants a quote around $800. Follow up Thursday."
def test_extract_dedupe_list_export():
    c, _, _ = trial_user("p9crm")
    x = c.post("/portal/crm/extract", json={"text": DANA}); assert x.status_code == 200, x.text
    d = x.json()
    assert (d["first_name"], d["last_name"], d["job_title"], d["company"]) == ("Dana", "Ortiz", "Operations Manager", "Ortiz Landscaping")
    assert d["email"] == "dana@ortizlandscaping.com" and d["phone"] == "555-201-3344" and d["deal_value"] == 800 and "Thursday" in d["next_step"]
    y = c.post("/portal/crm/extract", json={"text": "Spoke with Lou Grant from Grant Bakery, lou@grantbakery.com, interested in catering."}).json()
    assert y["phone"] == "" and not y["deal_value"], y
    em = f"tscheck-{sfx()}@example.com"; d["email"] = em
    r = c.post("/portal/crm/records", json=d); assert r.status_code in (200, 201), r.text
    rid = r.json()["id"]
    dup = c.post("/portal/crm/records", json=d); assert dup.status_code == 409 and dup.json()["detail"]["match_id"] == rid, dup.text
    assert c.post("/portal/crm/records", json={**d, "mode": "update", "match_id": rid}).status_code in (200, 201)
    lst = c.get("/portal/crm/records", params={"q": em}); assert lst.status_code == 200 and em in lst.text, lst.text
    csv = c.get("/portal/crm/records.csv"); assert csv.status_code == 200 and em in csv.text
def test_connection_error_and_masking():
    c, _, _ = trial_user("p9crmc")
    r = c.put("/portal/crm/connection", json={"provider": "hubspot", "token": "pat-na1-tscheckbadtoken000000000000"})
    t = c.post("/portal/crm/connection/test")
    body = r.text + t.text
    assert "401" in body or "authentication" in body.lower() or "invalid" in body.lower(), body
    assert "tscheckbadtoken000000000000" not in c.get("/portal/crm/connection").text
