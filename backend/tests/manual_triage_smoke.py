import uuid
import requests

API = open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].split()[0] + "/api"


def login(e, p):
    s = requests.Session()
    assert s.post(f"{API}/auth/login", json={"email": e, "password": p}).status_code == 200
    return s


adm = login("admin@fieldwork.co", "Fieldwork-Admin-2026")
ns = login("maya@northsidedental.co", "Northside-Demo-2026")
setup = ns.get(f"{API}/portal/triage/setup").json()
print("setup", setup)
addr = setup["address"]


def inject(raw):
    r = adm.post(f"{API}/admin/triage/inject", json={"raw": raw})
    return r.status_code, r.json()


mid = f"<{uuid.uuid4().hex}@example.com>"
msg = (f"Message-ID: {mid}\r\nFrom: Test Kim <delivered+kim@resend.dev>\r\nTo: hello@northsidedental.example\r\nDelivered-To: {addr}\r\n"
       "Subject: My crown fell out and it hurts\r\nDate: Fri, 30 Oct 2026 09:00:00 -0500\r\nContent-Type: text/plain\r\n\r\n"
       "Hi, my crown came off last night and it really hurts. Can I come in today? How much will a re-cement cost?\r\n\r\nOn Thu, Oct 29, 2026 Northside wrote:\r\n> old stuff\r\n")
print("triage", inject(msg))
print("dup", inject(msg))
print("auto", inject(msg.replace(mid, "<auto1@x>").replace("Subject:", "Auto-Submitted: auto-replied\r\nSubject:")))
print("own", inject(msg.replace(mid, "<own1@x>").replace("From: Test Kim <delivered+kim@resend.dev>", "From: Fieldwork <hello@fieldworkopsdesk.com>")))
print("unmatched", inject(msg.replace(mid, "<un1@x>").replace(addr, "support+nobody-0000@fieldworkopsdesk.com")))
fwd = (f"Message-ID: <fwd1@google.com>\r\nFrom: Gmail Team <forwarding-noreply@google.com>\r\nTo: {addr}\r\n"
       "Subject: (#384912773) Gmail Forwarding Confirmation - Receive Mail from maya@gmail.com\r\n\r\n"
       "maya@gmail.com has requested to automatically forward mail to your email address.\r\nConfirmation code: 384912773\r\n"
       "To allow, click https://mail-settings.google.com/mail/vf-%5BANGjdJ8x%5D-abc\r\n")
print("fwd", inject(fwd))
print("fwd on setup", ns.get(f"{API}/portal/triage/setup").json().get("forwarding"))
dsn = ("Message-ID: <dsn1@google.com>\r\nFrom: Mail Delivery Subsystem <mailer-daemon@googlemail.com>\r\nTo: hello@fieldworkopsdesk.com\r\n"
       "Subject: Delivery Status Notification (Failure)\r\nMIME-Version: 1.0\r\nContent-Type: multipart/report; report-type=delivery-status; boundary=\"B\"\r\n\r\n"
       "--B\r\nContent-Type: text/plain\r\n\r\nAddress not found\r\n--B\r\nContent-Type: message/delivery-status\r\n\r\nReporting-MTA: dns; googlemail.com\r\n\r\n"
       "Final-Recipient: rfc822; nobody@nowhere.example\r\nAction: failed\r\nStatus: 5.1.1\r\nDiagnostic-Code: smtp; 550 5.1.1 The email account does not exist\r\n"
       "--B\r\nContent-Type: text/rfc822-headers\r\n\r\nMessage-ID: <orig-123@fieldworkopsdesk.com>\r\nTo: nobody@nowhere.example\r\n--B--\r\n")
print("bounce", inject(dsn))
rows = ns.get(f"{API}/portal/triage/messages").json()
m = next(r for r in rows if r["subject"].startswith("My crown"))
print("msg", m["category"], m["priority"], m["summary"], "\nDRAFT:", m["draft"], "\nBODY:", repr(m["body"]))
print("blank send", ns.post(f"{API}/portal/triage/messages/{m['id']}/reply", json={"draft": "Hi [To confirm: x]"}).json())
r = ns.post(f"{API}/portal/triage/messages/{m['id']}/reply", json={"draft": "Hi Kim,\n\nPlease call us now and we'll fit you in today.\n\nMaya"})
print("send", r.status_code, r.json().get("status"))
print("filters", len(ns.get(f"{API}/portal/triage/messages", params={"category": "Urgent"}).json()), len(ns.get(f"{API}/portal/triage/messages", params={"q": "crown"}).json()))
cid = ns.get(f"{API}/auth/me").json()["id"]
print("digest", adm.post(f"{API}/admin/triage/digest/{cid}").json())
print("mailer", adm.get(f"{API}/admin/mailer").json())
