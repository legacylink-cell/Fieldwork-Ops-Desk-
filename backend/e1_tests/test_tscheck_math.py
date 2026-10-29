from conftest import audit_payload
def test_math(client):
    rid = client.post("/audit", json=audit_payload("GPT 5.5", None, "math")).json()["report_id"]
    rep = client.get(f"/reports/{rid}").json()
    hs = 0; ann = 0
    for o in rep["opportunities"]:
        mins = o["volume"] * o["minutes"] * o["automation_pct"]
        assert abs(o["minutes_saved_week"] - mins) < 0.6
        assert abs(o["hours_week"] - mins/60) < 0.06
        assert abs(o["annual_usd"] - mins/60*52*o["hourly_cost"]) <= 52*o["hourly_cost"]*0.06 + 1
        hs += o["hours_week"]; ann += o["annual_usd"]
    t = rep["totals"]; print(t)
    assert abs(t["hours_week"] - hs) < 0.1
    assert abs(t["annual_usd"] - ann) <= len(rep["opportunities"])
