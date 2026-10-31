# Phase 10 API: catalog, triage portal, admin inject pipeline (triage/dup/auto/own/unmatched/forwarding/bounce), reply gating, mailer status, digest, ops-report fix
import subprocess
import uuid

import pytest
import requests

BASE = [ln.split("=", 1)[1].strip() for ln in open("/app/frontend/.env") if ln.startswith("REACT_APP_BACKEND_URL=")][0].rstrip("/") + "/api"
ADDR = "support+northside-7k2p@fieldworkopsdesk.com"


def mongo(js):
    env = dict(l.strip().split("=", 1) for l in open("/app/backend/.env") if "=" in l and not l.startswith("#"))
    url = env["MONGO_URL"].strip('"') + "/" + env["DB_NAME"].strip('"')
    return subprocess.run(["mongosh", "--quiet", url, "--eval", js], capture_output=True, text=True).stdout.strip()


def login(e, p):
    s = requests.Session()
    r = s.post(f"{BASE}/auth/login", json={"email": e, "password": p})
    assert r.status_code == 200, r.text
    return s


@pytest.fixture(scope="module")
def adm():
    return login("admin@fieldwork.co", "Fieldwork-Admin-2026")


@pytest.fixture(scope="module")
def ns():
    s = login("maya@northsidedental.co", "Northside-Demo-2026")
    yield s
    # cleanup: remove injected test messages + forwarding
    cid = s.get(f"{BASE}/auth/me").json()["id"]
    mongo(f'db.triage_msgs.deleteMany({{client_id:"{cid}", source:"test"}}); db.triage_settings.updateOne({{tag:"northside-7k2p"}},{{$unset:{{forwarding:""}}}}); db.triage_unmatched.deleteMany({{source:"test"}})')


def raw(mid, frm="Test Kim <delivered+kim@resend.dev>", to=ADDR, subject="My crown fell out and it hurts", extra="", body=None):
    body = body or ("Hi, my crown came off last night and it really hurts. Can I come in today? How much will a re-cement cost?\r\n\r\n"
                    "On Thu, Oct 29, 2026 Northside wrote:\r\n> old stuff\r\n> more old stuff\r\n")
    return (f"Message-ID: <{mid}>\r\nFrom: {frm}\r\nTo: hello@northsidedental.example\r\nDelivered-To: {to}\r\n{extra}"
            f"Subject: {subject}\r\nDate: Fri, 30 Oct 2026 09:00:00 -0500\r\nContent-Type: text/plain; charset=utf-8\r\n\r\n{body}")


def inject(adm, r):
    res = adm.post(f"{BASE}/admin/triage/inject", json={"raw": r}, timeout=90)
    assert res.status_code == 200, res.text
    return res.json()


# ---------- catalog ----------
def test_catalog_support_triage():
    items = requests.get(f"{BASE}/tools/catalog").json()
    st = next(t for t in items if t["slug"] == "support-triage")
    assert st["setup"] == 2000 and st["monthly"] == 129
    assert len(items) == 11 and "social-scheduler" not in [t["slug"] for t in items]


# ---------- portal setup ----------
def test_setup_and_alerts_toggle(ns):
    s = ns.get(f"{BASE}/portal/triage/setup").json()
    assert s["address"] == ADDR and s["cap"] == 2000
    orig = s["alerts_on"]
    assert ns.put(f"{BASE}/portal/triage/setup", json={"alerts_on": not orig}).json()["alerts_on"] == (not orig)
    assert ns.get(f"{BASE}/portal/triage/setup").json()["alerts_on"] == (not orig)
    ns.put(f"{BASE}/portal/triage/setup", json={"alerts_on": orig})


def test_seeded_and_filters(ns):
    rows = ns.get(f"{BASE}/portal/triage/messages").json()
    seeded = [r for r in rows if r["from_email"].startswith("delivered+") and r["subject"] in (
        "Tooth knocked out at soccer, can you see us today?", "Question about my last invoice", "Do you open on Saturdays?",
        "Very unhappy with my wait time", "Dental plan for our 12 staff", "October newsletter: new whitening kits")]
    assert len(seeded) >= 6
    assert all(r["category"] == "Urgent" for r in ns.get(f"{BASE}/portal/triage/messages", params={"category": "Urgent"}).json())
    assert all(r["priority"] == "High" for r in ns.get(f"{BASE}/portal/triage/messages", params={"priority": "High"}).json())
    assert all(r["status"] == "Done" for r in ns.get(f"{BASE}/portal/triage/messages", params={"status": "Done"}).json())
    q = ns.get(f"{BASE}/portal/triage/messages", params={"q": "saturday"}).json()
    assert len(q) >= 1 and all("saturday" in (r["subject"] + r["summary"]).lower() for r in q)


def test_tom_locked():
    tom = login("tom@haldenandsons.co", "Halden-Demo-2026")
    assert tom.get(f"{BASE}/portal/triage/setup").status_code == 402
    assert tom.get(f"{BASE}/portal/triage/messages").status_code == 402


# ---------- inject pipeline ----------
def test_inject_triaged_dup_and_body(adm, ns):
    mid = f"{uuid.uuid4().hex}@example.com"
    r = inject(adm, raw(mid))
    print("triaged", r)
    assert r["action"] == "triaged" and r["category"] and r["priority"]
    assert r["label"].startswith("Fieldwork Triage/")
    m = ns.get(f"{BASE}/portal/triage/messages/{r['id']}").json()
    print("DRAFT:", m["draft"], "\nBODY:", repr(m["body"]))
    assert "wrote:" not in m["body"] and ">" not in m["body"]
    assert "crown" in m["body"]
    import re
    allowed = {"$95", "$85", "$140", "$350", "$120", "$500"}  # Northside prices page
    assert set(re.findall(r"\$\s?\d[\d,]*(?:\.\d+)?", m["draft"])) <= allowed  # no invented prices
    phones = re.findall(r"\+?\d[\d\s().-]{7,}\d", m["draft"])
    assert all(p.strip() == "555-0142-7788" for p in phones)
    assert inject(adm, raw(mid))["action"] == "duplicate"


def test_inject_attachment_names(adm, ns):
    mid = f"{uuid.uuid4().hex}@example.com"
    mp = (f"Message-ID: <{mid}>\r\nFrom: Ana <delivered+ana@resend.dev>\r\nDelivered-To: {ADDR}\r\nSubject: X-ray copy request\r\n"
          "MIME-Version: 1.0\r\nContent-Type: multipart/mixed; boundary=\"Z\"\r\n\r\n--Z\r\nContent-Type: text/plain\r\n\r\n"
          "Please see my insurance form attached and send me my x-ray.\r\n--Z\r\nContent-Type: application/pdf; name=\"form.pdf\"\r\n"
          "Content-Disposition: attachment; filename=\"form.pdf\"\r\nContent-Transfer-Encoding: base64\r\n\r\nJVBERi0xLjQK\r\n--Z--\r\n")
    r = inject(adm, mp)
    assert r["action"] == "triaged"
    m = ns.get(f"{BASE}/portal/triage/messages/{r['id']}").json()
    assert m["attachments"] == ["form.pdf"] and "JVBER" not in m["body"]


def test_inject_ignored_cases(adm):
    assert inject(adm, raw(f"a{uuid.uuid4().hex}@x", extra="Auto-Submitted: auto-replied\r\n"))["action"] == "ignored"
    assert inject(adm, raw(f"o{uuid.uuid4().hex}@x", frm="Fieldwork <hello@fieldworkopsdesk.com>"))["action"] == "ignored"


def test_inject_unmatched(adm):
    mid = f"un{uuid.uuid4().hex}@x"
    r = inject(adm, raw(mid, to="support+nobody-0000@fieldworkopsdesk.com"))
    assert r == {"action": "unmatched", "route": "unmatched", "label": "Fieldwork Triage/Unmatched"}
    assert any(u["message_id"] == mid for u in adm.get(f"{BASE}/admin/triage/unmatched").json())


def test_forwarding_confirmation(adm, ns):
    fwd = (f"Message-ID: <fwd{uuid.uuid4().hex}@google.com>\r\nFrom: Gmail Team <forwarding-noreply@google.com>\r\nTo: {ADDR}\r\n"
           "Subject: (#384912773) Gmail Forwarding Confirmation - Receive Mail from maya@gmail.com\r\n\r\n"
           "maya@gmail.com has requested to automatically forward mail to your email address.\r\nConfirmation code: 384912773\r\n"
           "To allow, click https://mail-settings.google.com/mail/vf-%5BANGjdJ8x%5D-abc\r\n")
    assert inject(adm, fwd)["action"] == "forwarding_confirmation"
    f = ns.get(f"{BASE}/portal/triage/setup").json()["forwarding"]
    assert f["code"] == "384912773" and f["link"].startswith("https://mail-settings.google.com/mail/vf-")


def test_bounce_dsn_stops_lead(adm, ns):
    cid = ns.get(f"{BASE}/auth/me").json()["id"]
    lid, sid, omid = "TEST_lead_" + uuid.uuid4().hex[:8], "TEST_send_" + uuid.uuid4().hex[:8], f"orig-{uuid.uuid4().hex}@fieldworkopsdesk.com"
    mongo(f'db.seq_leads.insertOne({{_id:"{lid}", client_id:"{cid}", email:"nobody@nowhere.example", status:"Active", name:"TEST", unsub_token:"{lid}"}});'
          f'db.seq_sends.insertOne({{_id:"{sid}", client_id:"{cid}", lead_id:"{lid}", step:0, status:"Sent", message_id:"{omid}"}})')
    try:
        dsn = (f"Message-ID: <dsn{uuid.uuid4().hex}@google.com>\r\nFrom: Mail Delivery Subsystem <mailer-daemon@googlemail.com>\r\nTo: hello@fieldworkopsdesk.com\r\n"
               "Subject: Delivery Status Notification (Failure)\r\nMIME-Version: 1.0\r\nContent-Type: multipart/report; report-type=delivery-status; boundary=\"B\"\r\n\r\n"
               "--B\r\nContent-Type: text/plain\r\n\r\nAddress not found\r\n--B\r\nContent-Type: message/delivery-status\r\n\r\nReporting-MTA: dns; googlemail.com\r\n\r\n"
               "Final-Recipient: rfc822; nobody@nowhere.example\r\nAction: failed\r\nStatus: 5.1.1\r\nDiagnostic-Code: smtp; 550 5.1.1 The email account does not exist\r\n"
               f"--B\r\nContent-Type: text/rfc822-headers\r\n\r\nMessage-ID: <{omid}>\r\nTo: nobody@nowhere.example\r\n--B--\r\n")
        r = inject(adm, dsn)
        print("bounce", r)
        assert r["action"] == "bounce" and "follow-up" in r["matched"]
        st = mongo(f'print(db.seq_sends.findOne({{_id:"{sid}"}}).status + "|" + db.seq_leads.findOne({{_id:"{lid}"}}).status)')
        print("states", st)
        assert st.startswith("Bounced|") and not st.endswith("Active")
    finally:
        mongo(f'db.seq_leads.deleteOne({{_id:"{lid}"}}); db.seq_sends.deleteOne({{_id:"{sid}"}})')


# ---------- reply ----------
def test_reply_blocked_then_sent(adm, ns):
    r = inject(adm, raw(f"rep{uuid.uuid4().hex}@example.com", subject="Can I move my cleaning?", body="Hi, can I move my cleaning to next week?\r\n"))
    mid = r["id"]
    b = ns.post(f"{BASE}/portal/triage/messages/{mid}/reply", json={"draft": "Hi [To confirm: time]"})
    assert b.status_code == 422 and b.json()["detail"] == "Fill in the [To confirm] parts before sending."
    s = ns.post(f"{BASE}/portal/triage/messages/{mid}/reply", json={"draft": "Hi Kim,\n\nYes, reply with a day that suits.\n\nMaya"}, timeout=60)
    print("send", s.status_code, s.text[:300])
    assert s.status_code == 200 and s.json()["status"] == "Done" and s.json()["replied_at"]
    assert ns.patch(f"{BASE}/portal/triage/messages/{mid}", json={"status": "Open"}).json()["status"] == "Open"
    assert ns.patch(f"{BASE}/portal/triage/messages/{mid}", json={"category": "Billing", "priority": "Low"}).json()["category"] == "Billing"


# ---------- admin ----------
def test_admin_mailer(adm):
    m = adm.get(f"{BASE}/admin/mailer").json()
    print("mailer", m)
    assert m["active"] == "Managed" and m["cap"] == 1800
    for k in ("today", "warn", "last_error"):
        assert k in m


def test_admin_digest(adm, ns):
    cid = ns.get(f"{BASE}/auth/me").json()["id"]
    r = adm.post(f"{BASE}/admin/triage/digest/{cid}", timeout=60).json()
    print("digest", r)
    assert "counts" in r or r.get("message")


# ---------- grounding unit ----------
def test_ground_replaces_invented():
    import sys
    sys.path.insert(0, "/app/backend")
    from triage import ground
    out = ground("It costs $999 or $85. Call 555-999-1234 or email x@y.com. We'll reply within 2 days.", "Hygiene clean $85.")
    print(out)
    assert "$999" not in out and "$85" in out and "555-999-1234" not in out and "x@y.com" not in out and "within 2 days" not in out
    assert out.count("[To confirm:") == 4
