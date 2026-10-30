# ruff: noqa: F403, F405
from p10_helpers import *
def test_setup_and_gmail_forwarding():
    ns = login(*NORTHSIDE); adm = admin_c()
    s = ns.get("/portal/triage/setup"); assert s.status_code == 200, s.text
    assert s.json()["address"] == ADDR
    code = str(int(time.time()))[-9:]
    fwd = (f"Message-ID: <tscheck-fwd-{sfx()}@google.com>\r\nFrom: Gmail Team <forwarding-noreply@google.com>\r\nTo: {ADDR}\r\n"
           f"Subject: (#{code}) Gmail Forwarding Confirmation - Receive Mail from maya@gmail.com\r\n\r\n"
           f"maya@gmail.com has requested to automatically forward mail to your email address.\r\nConfirmation code: {code}\r\n"
           "To allow, click https://mail-settings.google.com/mail/vf-%5BTSCHECK%5D-abc\r\n")
    assert inject(adm, fwd)["action"] == "forwarding_confirmation"
    f = ns.get("/portal/triage/setup").json()["forwarding"]
    assert f["code"] == code and f["link"].startswith("https://mail-settings.google.com/mail/vf-")
