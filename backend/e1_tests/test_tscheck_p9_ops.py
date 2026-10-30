# ruff: noqa: F403, F405
from p9_helpers import *
def prev(c):
    for _ in range(4):
        r = c.post("/portal/ops-report/preview", json={})
        if r.status_code != 429: return r
        time.sleep(70)
    return r
def test_invalid_recipient():
    c, _, _ = trial_user("p9opsv")
    bad = c.put("/portal/ops-report/settings", json={"recipients": ["not-an-email"], "csv_link": ""})
    assert bad.status_code >= 400 and "Enter a valid email address." in bad.text, bad.text
def test_preview_with_numbers_and_northside_metrics():
    n = login(*NORTHSIDE)
    n.get("/portal/ops-report/settings").json()
    r = n.post("/portal/ops-report/preview", json={})
    if r.status_code == 429: time.sleep(70); r = n.post("/portal/ops-report/preview", json={})
    assert r.status_code == 200, r.text
    s = str(r.json()); assert "estimate" in s.lower() or "hours_saved" in s, s[:600]
    c, _, _ = trial_user("p9opsn")
    assert c.put("/portal/ops-report/settings", json={"recipients": ["delivered+tscheckops@resend.dev"], "csv_link": ""}).status_code == 200
    assert c.post("/portal/ops-report/numbers", json={"csv": "metric,value\nJobs booked,7\n"}).status_code == 200
    r = prev(c); assert r.status_code == 200, r.text
    assert "Jobs booked" in r.text
def test_bad_csv_link_and_cap():
    c, _, _ = trial_user("p9opsb")
    c.put("/portal/ops-report/settings", json={"recipients": [], "csv_link": "https://example.com/nope.csv"})
    r = prev(c); assert r.status_code == 200, r.text
    assert "We couldn't read your numbers this week." in r.text
    prev(c)
    r3 = c.post("/portal/ops-report/preview", json={}); assert r3.status_code == 402, r3.text
