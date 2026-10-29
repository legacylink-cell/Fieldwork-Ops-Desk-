from conftest import BASE, ADMIN, DEMO, sfx, login, register  # noqa: F401
def test_demo_portal():
    c = login(*DEMO); s = c.get("/portal/summary").json()
    assert len(s["projects"]) >= 2 and len(s["automations"]) >= 3
    sv = c.get("/portal/savings").json()
    assert abs(sum(e["hours"] for e in sv) - s["totals"]["hours"]) < 0.01
    assert abs(sum(e["dollars"] for e in sv) - s["totals"]["dollars"]) < 0.01
    st = [i["status"] for i in s["invoices"]]; assert st.count("Paid") >= 2 and "Due" in st
    assert len(s["audits"]) >= 1
def test_empty_and_matching_audit():
    c, email, _ = register("empty"); s = c.get("/portal/summary").json()
    assert s["projects"] == [] and s["automations"] == [] and s["totals"]["hours"] == 0
    s2 = sfx(); email2 = f"tscheck-auditmatch-{s2}@example.com"
    import httpx
    p = {"email": email2, "name": "t", "company_name": "tscheck-am", "industry": "Plumbing", "website_url": None, "team_size": 5, "hourly_cost": 40, "tools": [], "tasks": {"leads": {"volume": 30, "minutes": 10}}, "model": "GPT 5.5"}
    r = httpx.post(BASE+"/audit", json=p, timeout=180); assert r.status_code == 200, r.text
    rid = r.json()["report_id"]
    c3 = httpx.Client(base_url=BASE, timeout=60)
    r3 = c3.post("/auth/register", json={"name":"t","company":"tscheck-am","email":email2,"password":"Passw0rd!x"})
    c3.headers["Authorization"]="Bearer "+r3.json()["access_token"]; c3.cookies.clear()
    assert rid in str(c3.get("/portal/audits").json())
