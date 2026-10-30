# ruff: noqa: F403, F405
from p10_helpers import *
def test_unmatched_auto_daemon_bounce():
    adm = admin_c(); ns = login(*NORTHSIDE)
    mid = f"tscheck-un-{sfx()}@example.com"; subj = f"tscheck unmatched {sfx()}"
    r = inject(adm, raw(subj, "hello", to="support+tscheck-nobody-0000@fieldworkopsdesk.com", mid=mid))
    assert r["action"] == "unmatched", r
    assert any(u.get("message_id") == mid for u in adm.get("/admin/triage/unmatched").json())
    assert not any(m["subject"] == subj for m in ns.get("/portal/triage/messages", params={"q": "tscheck unmatched"}).json())
    assert inject(adm, raw("tscheck Out of office", "I am away", extra="Auto-Submitted: auto-replied\r\n"))["action"] == "ignored"
    assert inject(adm, raw("tscheck daemon", "Delivery failed generic", frm="Mail Delivery Subsystem <mailer-daemon@googlemail.com>"))["action"] in ("ignored", "bounce")
    # bounce DSN against our own fixture lead/send
    c, email, uid = tools_fixture("p10bounce")
    lid, s0, s1 = "tscheck-lead-" + sfx(), "tscheck-send-" + sfx(), "tscheck-send-" + sfx()
    omid = f"tscheck-orig-{sfx()}@fieldworkopsdesk.com"; rcpt = rlead()
    mdb().seq_leads.insert_one({"_id": lid, "client_id": uid, "email": rcpt, "status": "Active", "name": "tscheck", "unsub_token": "tscheck-" + sfx()})
    mdb().seq_sends.insert_one({"_id": s0, "client_id": uid, "lead_id": lid, "step_index": 0, "status": "Sent", "message_id": omid})
    mdb().seq_sends.insert_one({"_id": s1, "client_id": uid, "lead_id": lid, "step_index": 1, "status": "Scheduled"})
    dsn = (f"Message-ID: <tscheck-dsn-{sfx()}@google.com>\r\nFrom: Mail Delivery Subsystem <mailer-daemon@googlemail.com>\r\nTo: hello@fieldworkopsdesk.com\r\n"
           "Subject: Delivery Status Notification (Failure)\r\nMIME-Version: 1.0\r\nContent-Type: multipart/report; report-type=delivery-status; boundary=\"B\"\r\n\r\n"
           "--B\r\nContent-Type: text/plain\r\n\r\nAddress not found\r\n--B\r\nContent-Type: message/delivery-status\r\n\r\nReporting-MTA: dns; googlemail.com\r\n\r\n"
           f"Final-Recipient: rfc822; {rcpt}\r\nAction: failed\r\nStatus: 5.1.1\r\nDiagnostic-Code: smtp; 550 5.1.1 user unknown\r\n\r\n"
           f"--B\r\nContent-Type: text/rfc822-headers\r\n\r\nMessage-ID: <{omid}>\r\nTo: {rcpt}\r\n\r\n--B--\r\n")
    r = inject(adm, dsn); print(r)
    assert r["action"] == "bounce" and r["matched"], r
    assert mdb().seq_sends.find_one({"_id": s0})["status"] == "Bounced"
    assert mdb().seq_sends.find_one({"_id": s1})["status"] != "Scheduled"
    assert mdb().seq_leads.find_one({"_id": lid})["status"] != "Active"
