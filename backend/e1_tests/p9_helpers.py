# ruff: noqa: F403, F405
from conftest import *
def set_tz(c, tz):
    p = c.get("/portal/business"); assert p.status_code == 200, p.text
    body = p.json(); body = body.get("profile", body); body["timezone"] = tz
    body = {k: v for k, v in body.items() if k not in ("logo_url", "id")}
    r = c.put("/portal/business", json=body); assert r.status_code == 200, r.text
    return r.json()
def ev(uid, start, name, email=None, extra=""):
    att = f"ATTENDEE;CN={name};PARTSTAT=ACCEPTED:mailto:{email}\n" if email else ""
    return f"BEGIN:VEVENT\nUID:{uid}\nDTSTART:{start:%Y%m%dT%H%M%SZ}\nDTEND:{start + timedelta(minutes=30):%Y%m%dT%H%M%SZ}\nSUMMARY:Visit {name}\n{att}{extra}END:VEVENT\n"
def cal(*evs): return "BEGIN:VCALENDAR\nVERSION:2.0\nPRODID:-//tscheck//EN\n" + "".join(evs) + "END:VCALENDAR\n"
def appts(c):
    r = c.get("/portal/appointments"); assert r.status_code == 200, r.text; return r.json()
