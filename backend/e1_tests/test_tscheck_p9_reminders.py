# ruff: noqa: F403, F405
from p9_helpers import *
def test_reminder_timing_confirm_reschedule():
    c, _, uid = trial_user("p9rem"); a = admin_c()
    assert a.patch(f"/admin/clients/{uid}/tools", json={"test_timing": True}).status_code == 200
    set_tz(c, "America/New_York")
    start = (datetime.now(timezone.utc) + timedelta(hours=3)).replace(second=0, microsecond=0)
    r = c.post("/portal/appointments", json={"customer_name": "tscheck Rem", "customer_email": "delivered+rem@resend.dev", "start": start.isoformat(), "duration_min": 30})
    assert r.status_code in (200, 201), r.text
    ap = r.json(); aid = ap["id"]
    assert "EST" in ap["start_local"] or "EDT" in ap["start_local"], ap["start_local"]
    end = time.time() + 300; row = None
    while time.time() < end:
        row = next(x for x in appts(c) if x["id"] == aid)
        st = {x["offset"]: x["status"] for x in row["reminders"]}
        if st.get(120) in ("Sent", "Failed"): break
        time.sleep(10)
    assert st.get(1440) == "Skipped" and st.get(120) == "Sent", row
    tok = mdb().appointments.find_one({"_id": aid})["token"]
    info = httpx.get(f"{BASE}/public/appointments/{tok}").json()
    local = start.astimezone(ZoneInfo("America/New_York")) if False else None  # noqa
    r = httpx.post(f"{BASE}/public/appointments/{tok}/confirm"); assert r.json()["message"] == "Thanks, you're confirmed. See you then.", r.text
    assert next(x for x in appts(c) if x["id"] == aid)["status"] == "Confirmed"
    r = httpx.post(f"{BASE}/public/appointments/{tok}/reschedule"); assert r.status_code == 200
    assert next(x for x in appts(c) if x["id"] == aid)["status"] == "Reschedule requested"
    assert info["time"] and info["date"]
    a.patch(f"/admin/clients/{uid}/tools", json={"test_timing": False})
