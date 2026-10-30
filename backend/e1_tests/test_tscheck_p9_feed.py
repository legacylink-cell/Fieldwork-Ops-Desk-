# ruff: noqa: F403, F405
from p9_helpers import *
def test_feed_connect_invalid_moves_removals():
    c, _, _ = trial_user("p9feed"); a = admin_c()
    f = a.post("/test-feeds", json={}).json()
    base = datetime.now(timezone.utc).replace(microsecond=0) + timedelta(days=20)
    s = sfx()
    ics = cal(ev(f"m-{s}", base, "Mover Tess", "delivered+mv@resend.dev"), ev(f"r-{s}", base + timedelta(hours=2), "Gone Tess", "delivered+gn@resend.dev"),
              ev(f"u-{s}", base + timedelta(hours=4), "Usercancel Tess", "delivered+uc@resend.dev"), ev(f"n-{s}", base + timedelta(hours=6), "Noemail Tess"))
    assert a.put(f"/test-feeds/{f['id']}", json={"ics": ics}).status_code == 200
    r = c.post("/portal/appointments/feed", json={"url": f["url"]}); assert r.status_code == 200, r.text
    assert r.json()["message"] == "Connected, 4 upcoming appointments found", r.text
    rows = {x["customer_name"].replace("Visit ", ""): x for x in appts(c)}
    assert rows["Mover Tess"]["customer_email"] == "delivered+mv@resend.dev" and rows["Noemail Tess"]["customer_email"] == ""
    bad = c.post("/portal/appointments/feed", json={"url": "https://example.com"})
    assert bad.status_code >= 400 and "That link isn't a calendar feed. Use your calendar's private iCal address." in bad.text, bad.text
    assert c.post(f"/portal/appointments/{rows['Usercancel Tess']['id']}/cancel").status_code == 200
    ics2 = cal(ev(f"m-{s}", base + timedelta(days=1), "Mover Tess", "delivered+mv@resend.dev"),
               ev(f"u-{s}", base + timedelta(hours=4), "Usercancel Tess", "delivered+uc@resend.dev"), ev(f"n-{s}", base + timedelta(hours=6), "Noemail Tess"))
    a.put(f"/test-feeds/{f['id']}", json={"ics": ics2})
    assert c.post("/portal/appointments/feed", json={"url": f["url"]}).status_code == 200  # reconnect the good feed
    r = c.post("/portal/appointments/feed/sync"); assert r.status_code == 200, r.text
    rows2 = {x["customer_name"].replace("Visit ", ""): x for x in appts(c)}
    assert rows2["Mover Tess"]["start"] != rows["Mover Tess"]["start"]
    assert rows2["Gone Tess"]["status"] == "Cancelled" and all(x["status"] != "Sent" for x in rows2["Gone Tess"]["reminders"])
    assert rows2["Usercancel Tess"]["status"] == "Cancelled"
