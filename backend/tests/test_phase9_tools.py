# Phase 9 regression: catalog, business tz, Appointment Reminders (feed/manual/csv/public), CRM Data Entry, Weekly Ops Report, gating
import os
import re
from datetime import datetime, timedelta, timezone

import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
if not BASE_URL:
    for ln in open("/app/frontend/.env"):
        if ln.startswith("REACT_APP_BACKEND_URL="):
            BASE_URL = ln.split("=", 1)[1].strip().rstrip("/")
API = f"{BASE_URL}/api"
NS = "user_ec9c6b94c866"
STATE = {}


def login(email, pw):
    s = requests.Session()
    r = s.post(f"{API}/auth/login", json={"email": email, "password": pw})
    assert r.status_code == 200, r.text
    s.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
    return s


@pytest.fixture(scope="module")
def admin():
    return login("admin@fieldwork.co", "Fieldwork-Admin-2026")


@pytest.fixture(scope="module")
def maya():
    return login("maya@northsidedental.co", "Northside-Demo-2026")


@pytest.fixture(scope="module")
def tom():
    return login("tom@haldenandsons.co", "Halden-Demo-2026")


# ---------- catalog ----------
def test_catalog_has_new_tools_no_social():
    r = requests.get(f"{API}/tools/catalog")
    assert r.status_code == 200
    data = r.json()
    items = data if isinstance(data, list) else data.get("tools", data)
    slugs = [t["slug"] for t in items]
    built = [t for t in items if t.get("built")]
    print("catalog", len(items), "built", len(built), slugs)
    for s in ("appointment-reminders", "crm-data-entry", "weekly-ops-report"):
        assert s in slugs
    assert "social-scheduler" not in slugs and "Social" not in r.text
    assert len(items) == 11  # Phase 10 added support-triage


# ---------- business timezone ----------
def test_profile_timezone(maya):
    p = maya.get(f"{API}/portal/business").json()
    tz0 = p.get("timezone")
    body = {k: v for k, v in p.items() if k not in ("logo_url", "updated_at", "id")}
    bad = maya.put(f"{API}/portal/business", json={**body, "timezone": "Mars/Olympus"})
    assert bad.status_code == 422
    ok = maya.put(f"{API}/portal/business", json={**body, "timezone": "America/Chicago"})
    assert ok.status_code == 200, ok.text
    assert ok.json()["timezone"] == "America/Chicago"
    print("tz before", tz0)


# ---------- appointments ----------
def test_feed_not_calendar(maya):
    r = maya.post(f"{API}/portal/appointments/feed", json={"url": "https://example.com"})
    assert r.status_code == 422
    assert r.json()["detail"] == "That link isn't a calendar feed. Use your calendar's private iCal address."


def test_feed_connect_and_parse(admin, maya):
    f = admin.post(f"{API}/test-feeds", json={}).json()
    STATE["fid"], STATE["furl"] = f["id"], f["url"]
    r = maya.post(f"{API}/portal/appointments/feed", json={"url": f["url"]})
    assert r.status_code == 200, r.text
    print("connect", r.json())
    assert re.match(r"Connected, \d+ upcoming appointments found", r.json()["message"])
    rows = [a for a in maya.get(f"{API}/portal/appointments").json() if a["source"] == "feed"]
    titles = [a["title"] for a in rows]
    print(titles)
    assert "Declined slot" not in titles and "Office closed (all day)" not in titles
    ortho = [a for a in rows if a["title"] == "Weekly ortho: Jo Kim"]
    assert len(ortho) == 3, [a["start_local"] for a in ortho]
    print("ortho local", [a["start_local"] for a in ortho])
    walk = [a for a in rows if a["title"] == "Consult: walk-in"][0]
    assert walk["customer_email"] == "" and walk["reminders"] == []
    lee = [a for a in rows if a["title"] == "Clean: Lee Park"][0]
    assert lee["customer_email"] == "delivered+lee@resend.dev"
    STATE["rows"] = {a["title"]: a for a in rows}
    # add email to walk-in
    e = maya.patch(f"{API}/portal/appointments/{walk['id']}/email", json={"customer_email": "delivered+walkin@resend.dev"})
    assert e.status_code == 200
    assert len(e.json()["reminders"]) == 2 and all(x["status"] == "Scheduled" for x in e.json()["reminders"])


def test_feed_edit_move_and_delete(admin, maya):
    src = admin.get(f"{API}/test-feeds/{STATE['fid']}/source").json()["ics"]
    t1 = STATE["rows"]["Check-up: Sam Rivera"]
    t2 = STATE["rows"]["Clean: Lee Park"]

    def shift(m):
        d = datetime.strptime(m.group(2), "%Y%m%dT%H%M%SZ") + timedelta(hours=2)
        return m.group(1) + d.strftime("%Y%m%dT%H%M%SZ")
    blocks = src.split("BEGIN:VEVENT")
    out = [blocks[0]]
    for b in blocks[1:]:
        if "UID:test-2@" in b:
            continue
        if "UID:test-1@" in b:
            b = re.sub(r"(DTSTART:|DTEND:)(\d{8}T\d{6}Z)", shift, b)
        out.append(b)
    new = "BEGIN:VEVENT".join(out)
    if "END:VCALENDAR" not in new:
        new = new.rstrip() + "\r\nEND:VCALENDAR\r\n"
    assert admin.put(f"{API}/test-feeds/{STATE['fid']}", json={"ics": new}).status_code == 200
    r = maya.post(f"{API}/portal/appointments/feed/sync")
    assert r.status_code == 200, r.text
    print("resync", r.json())
    rows = {a["id"]: a for a in maya.get(f"{API}/portal/appointments").json()}
    n1 = rows[t1["id"]]
    assert datetime.fromisoformat(n1["start"]) - datetime.fromisoformat(t1["start"]) == timedelta(hours=2)
    assert all(x["status"] == "Scheduled" for x in n1["reminders"])
    n2 = rows[t2["id"]]
    assert n2["status"] == "Cancelled"
    assert all(x["status"] in ("Stopped",) for x in n2["reminders"]), n2["reminders"]


def test_manual_cancel_of_feed_appt_survives_resync(maya):
    # A feed appointment the user cancels in the portal should stay cancelled after the next sync
    t = STATE["rows"]["Consult: walk-in"]
    assert maya.post(f"{API}/portal/appointments/{t['id']}/cancel").json()["status"] == "Cancelled"
    maya.post(f"{API}/portal/appointments/feed/sync")
    a = [x for x in maya.get(f"{API}/portal/appointments").json() if x["id"] == t["id"]][0]
    print("after resync", a["status"], a["reminders"])
    assert a["status"] == "Cancelled"


def test_manual_add_past_and_csv(maya):
    past = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d %H:%M")
    r = maya.post(f"{API}/portal/appointments", json={"customer_name": "TEST Past", "start": past})
    assert r.status_code == 422 and r.json()["detail"] == "That time has already passed."
    fut = (datetime.now(timezone.utc) + timedelta(days=3)).strftime("%Y-%m-%dT%H:%M:00Z")
    csvt = f"name,email,start\nTEST Csv Ok,delivered+csv@resend.dev,{fut}\nTEST Csv Past,delivered+p@resend.dev,2020-01-01 09:00\nTEST Csv Bad,not-an-email,{fut}\n"
    r = maya.post(f"{API}/portal/appointments/import", json={"csv": csvt})
    assert r.status_code == 200
    j = r.json()
    print(j)
    assert j["summary"] == "Imported 1, skipped 2" and len(j["reasons"]) == 2


def test_settings_and_write(maya):
    st = maya.get(f"{API}/portal/appointments/settings").json()
    STATE["appt_settings"] = st
    for offs, code in (([1440, 120, 30], 200), ([1440, 120, 60, 30], 422), ([], 422)):
        r = maya.put(f"{API}/portal/appointments/settings", json={"offsets": offs, "subject": st["subject"], "body": st["body"], "booking_link": ""})
        assert r.status_code == code, (offs, r.text)
    maya.put(f"{API}/portal/appointments/settings", json={"offsets": [1440, 120], "subject": st["subject"], "body": st["body"], "booking_link": ""})
    w = maya.post(f"{API}/portal/appointments/settings/write", timeout=90)
    assert w.status_code == 200, w.text
    j = w.json()
    print("written", j["subject"], "|", j["body"])
    txt = j["subject"] + j["body"]
    assert "{date}" in txt and "{time}" in txt and "\u2014" not in txt and "\u2013" not in txt


def test_public_confirm_reschedule(maya):
    fut = (datetime.now(timezone.utc) + timedelta(days=4)).strftime("%Y-%m-%dT%H:%M:00Z")
    a = maya.post(f"{API}/portal/appointments", json={"customer_name": "TEST Public", "customer_email": "delivered+pub@resend.dev", "start": fut})
    assert a.status_code == 201
    aid = a.json()["id"]
    STATE["pub_id"] = aid
    import subprocess
    tok = subprocess.run(["mongosh", "--quiet", os.environ.get("MONGO_URL", "mongodb://localhost:27017") + "/" + os.environ.get("DB_NAME", "test_database"),
                          "--eval", f'print(db.appointments.findOne({{_id:"{aid}"}}).token)'], capture_output=True, text=True).stdout.strip()
    assert len(tok) > 20, tok
    g = requests.get(f"{API}/public/appointments/{tok}")
    assert g.status_code == 200 and "noindex" in g.headers.get("X-Robots-Tag", "")
    c = requests.post(f"{API}/public/appointments/{tok}/confirm")
    assert c.json()["message"] == "Thanks, you're confirmed. See you then." and c.json()["status"] == "Confirmed"
    assert "noindex" in c.headers.get("X-Robots-Tag", "")
    rs = requests.post(f"{API}/public/appointments/{tok}/reschedule")
    j = rs.json()
    print(j)
    assert j["status"] == "Reschedule requested" and j["redirect"].startswith("mailto:")
    row = [x for x in maya.get(f"{API}/portal/appointments").json() if x["id"] == aid][0]
    assert all(r["status"] != "Scheduled" for r in row["reminders"])
    assert requests.get(f"{API}/public/appointments/{'x' * 32}").status_code == 404


# ---------- CRM ----------
DANA = ("Hi, this is Dana Ortiz, ops manager at Brightwater Cafe (brightwatercafe.com). We'd like a quote for monthly bookkeeping, "
        "budget around $800 a month. Can you call me Thursday? 555-0142, dana@brightwatercafe.com")


def test_crm_extract(maya):
    r = maya.post(f"{API}/portal/crm/extract", json={"text": DANA}, timeout=90)
    assert r.status_code == 200, r.text
    f = r.json()
    print(f)
    assert f["first_name"] == "Dana" and f["last_name"] == "Ortiz" and f["email"] == "dana@brightwatercafe.com"
    assert f["company"].startswith("Brightwater") and f["deal_value"] == 800 and "0142" in f["phone"]
    r2 = maya.post(f"{API}/portal/crm/extract", json={"text": "Note from Priya at Lumen Yoga: wants a call about class booking setup. priya@lumenyoga.example"}, timeout=90).json()
    print(r2)
    assert r2["last_name"] == "" and r2["phone"] == "" and r2["deal_value"] is None


def test_crm_save_dup_filters_export(maya):
    body = {"first_name": "TEST", "last_name": "Dana", "email": "test_dana@brightwatercafe.example", "company": "TEST Brightwater",
            "deal_name": "Bookkeeping", "deal_value": 800, "next_step": "Call", "next_step_due": (datetime.now().date() + timedelta(days=2)).isoformat()}
    r = maya.post(f"{API}/portal/crm/records", json=body)
    assert r.status_code == 201, r.text
    rid = r.json()["id"]
    STATE["crm"] = [rid]
    d = maya.post(f"{API}/portal/crm/records", json=body)
    assert d.status_code == 409 and d.json()["detail"]["match_id"] == rid
    u = maya.post(f"{API}/portal/crm/records", json={**body, "job_title": "Ops", "mode": "update", "match_id": rid})
    assert u.status_code == 201 and u.json()["id"] == rid and u.json()["job_title"] == "Ops"
    n = maya.post(f"{API}/portal/crm/records", json={**body, "mode": "new"})
    assert n.status_code == 201 and n.json()["id"] != rid
    STATE["crm"].append(n.json()["id"])
    assert any(x["id"] == rid for x in maya.get(f"{API}/portal/crm/records", params={"q": "TEST Brightwater"}).json())
    assert any(x["id"] == rid for x in maya.get(f"{API}/portal/crm/records", params={"has_deal": True}).json())
    assert any(x["id"] == rid for x in maya.get(f"{API}/portal/crm/records", params={"due": True}).json())
    e = maya.get(f"{API}/portal/crm/records.csv")
    assert e.status_code == 200 and "text/csv" in e.headers["content-type"] and "test_dana@brightwatercafe.example" in e.text
    ed = maya.put(f"{API}/portal/crm/records/{rid}", json={**body, "company": "TEST Edited"})
    assert ed.json()["company"] == "TEST Edited"
    for x in STATE["crm"]:
        assert maya.delete(f"{API}/portal/crm/records/{x}").status_code == 204
    assert maya.put(f"{API}/portal/crm/records/{rid}", json=body).status_code == 404


def test_crm_bad_hubspot_and_mask(maya):
    r = maya.put(f"{API}/portal/crm/connection", json={"provider": "hubspot", "token": "pat-na1-00000000-bad-token-1234"}, timeout=30)
    assert r.status_code == 200, r.text
    j = r.json()
    print(j)
    assert j["message"].startswith("HubSpot said 401")
    g = maya.get(f"{API}/portal/crm/connection").json()
    assert g["token"] == "pat-\u20261234" and "00000000" not in str(g)
    rec = maya.post(f"{API}/portal/crm/records", json={"first_name": "TEST", "company": "TEST Sync Co"}).json()
    s = maya.post(f"{API}/portal/crm/records/{rec['id']}/sync", timeout=30).json()
    print(s["sync"])
    assert s["sync"]["status"] == "Failed" and s["sync"].get("error")
    maya.delete(f"{API}/portal/crm/records/{rec['id']}")
    assert maya.delete(f"{API}/portal/crm/connection").json()["connected"] is False


# ---------- Weekly Ops Report ----------
def test_ops_settings_validation(maya):
    assert maya.put(f"{API}/portal/ops-report/settings", json={"recipients": ["nope"]}).json()["detail"] == "Enter a valid email address."
    assert maya.put(f"{API}/portal/ops-report/settings", json={"recipients": ["delivered+a@resend.dev"] * 4}).status_code == 422
    r = maya.put(f"{API}/portal/ops-report/settings", json={"recipients": [], "csv_link": ""})
    assert r.status_code == 200


def test_ops_preview(maya):
    assert maya.post(f"{API}/portal/ops-report/numbers", json={"csv": "metric,value\nNew patients,12\n"}).status_code == 200
    r = maya.post(f"{API}/portal/ops-report/preview", json={}, timeout=120)
    assert r.status_code == 200, r.text
    j = r.json()
    print({k: j[k] for k in ("week_start", "week_end", "status", "error", "hours_saved", "summary", "your_numbers")})
    for m in j["metrics"]:
        print(m.get("key"), m.get("display"), m.get("change_display"))
    assert datetime.fromisoformat(j["week_start"]).weekday() == 0 and datetime.fromisoformat(j["week_end"]).weekday() == 6
    assert j["status"] == "Not delivered" and j["error"]
    assert j["your_numbers"]
    assert any(x["id"] == j["id"] for x in maya.get(f"{API}/portal/ops-report/reports").json())
    maya.delete(f"{API}/portal/ops-report/numbers")


def test_ops_bad_csv_link(maya):
    maya.put(f"{API}/portal/ops-report/settings", json={"recipients": [], "csv_link": "https://example.com/nope.csv"})
    j = maya.post(f"{API}/portal/ops-report/preview", json={}, timeout=120).json()
    print(j.get("csv_note"))
    assert j.get("csv_note") == "We couldn't read your numbers this week."
    maya.put(f"{API}/portal/ops-report/settings", json={"recipients": [], "csv_link": ""})


def test_ops_admin_run_idempotent(admin):
    r1 = admin.post(f"{API}/admin/clients/{NS}/ops-report/run", json={}, timeout=120)
    assert r1.status_code == 200, r1.text
    print("run1", {k: r1.json().get(k) for k in ("sent", "status", "message", "week_start")})
    r2 = admin.post(f"{API}/admin/clients/{NS}/ops-report/run", json={}, timeout=60).json()
    assert r2 == {"sent": False, "message": "Already sent for that week"}


# ---------- gating ----------
@pytest.mark.parametrize("path", ["/portal/appointments", "/portal/crm/records", "/portal/ops-report/settings"])
def test_tom_locked(tom, path):
    assert tom.get(f"{API}{path}").status_code == 402


# ---------- cleanup ----------
def test_zz_cleanup(maya):
    maya.delete(f"{API}/portal/appointments/feed")
    st = STATE.get("appt_settings")
    if st:
        maya.put(f"{API}/portal/appointments/settings", json={"offsets": st["offsets"], "subject": st["subject"], "body": st["body"], "booking_link": st["booking_link"]})
    for a in maya.get(f"{API}/portal/appointments").json():
        if a["source"] == "feed" or a["customer_name"].startswith("TEST"):
            maya.delete(f"{API}/portal/appointments/{a['id']}")
    assert maya.get(f"{API}/portal/appointments/settings").json()["connected"] is False
