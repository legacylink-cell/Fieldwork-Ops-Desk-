# ruff: noqa: F403, F405
from conftest import *
ADDR = "support+northside-7k2p@fieldworkopsdesk.com"
def raw(subject, body, frm="Tess Check <delivered+tscheck-p10@resend.dev>", to=ADDR, extra="", mid=None):
    mid = mid or f"tscheck-p10-{sfx()}@example.com"
    return (f"Message-ID: <{mid}>\r\nFrom: {frm}\r\nTo: hello@northsidedental.example\r\nDelivered-To: {to}\r\n{extra}"
            f"Subject: {subject}\r\nDate: Fri, 30 Oct 2026 09:00:00 -0500\r\nContent-Type: text/plain; charset=utf-8\r\n\r\n{body}\r\n")
def inject(adm, r):
    for _ in range(3):
        res = adm.post("/admin/triage/inject", json={"raw": r}, timeout=180)
        if res.status_code != 429: break
        time.sleep(20)
    assert res.status_code == 200, res.text
    return res.json()
def nsid(ns): return ns.get("/auth/me").json()["id"]
