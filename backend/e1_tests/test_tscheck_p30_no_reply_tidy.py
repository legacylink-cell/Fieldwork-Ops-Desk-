# ruff: noqa: F403, F405
from p30_helpers import *


def test_auto_filed_people_open_needs_reply():
    adm, ns, made = admin_c(), login(*NORTHSIDE), []
    try:
        autos = [
            raw("Report domain: northsidedental.example Submitter: google.com Report-ID: tscheck", "DMARC aggregate report.",
                frm="noreply-dmarc-support@google.com", extra="Auto-Submitted: auto-generated\r\n"),
            raw("tscheck-p30 offers", "Big savings.\r\nClick here to unsubscribe.", frm="Smile Co <no-reply@smileco.example>",
                extra="List-Unsubscribe: <mailto:u@smileco.example>\r\n"),
            raw("Renewal desk: 3 renewals due this week", "Your renewal desk digest.", frm="Fieldwork Desk <desk@ops.example>"),
        ]
        ids = []
        for r in autos:
            j = inject(adm, r, made)
            assert j.get("status") == "No reply needed", j
            ids.append(j["id"])
        for i in ids:
            m = ns.get(f"/portal/triage/messages/{i}").json()
            assert m["status"] == "No reply needed" and m["draft"] == "", m
        assert not {m["id"] for m in ns.get("/portal/triage/messages").json()} & set(ids)
        assert set(ids) <= {m["id"] for m in ns.get("/portal/triage/messages", params={"status": "No reply needed"}).json()}
        j = inject(adm, raw("norway", "", frm="Bill Farr <delivered+tscheck-bill@resend.dev>"), made)
        m = ns.get(f"/portal/triage/messages/{j['id']}").json()
        assert m["status"] == "Open" and m["draft"], m
        r = ns.post(f"/portal/triage/messages/{ids[2]}/needs-reply", timeout=90)
        assert r.status_code == 200, r.text
        m = r.json()
        assert m["status"] == "Open" and len(m["draft"].strip()) > 20 and not m["draft"].lower().startswith("no reply"), m["draft"]
    finally:
        cleanup(made)


def test_tidy_only_on_click():
    uid, c = triage_user()
    try:
        now = datetime.now(timezone.utc).isoformat()
        mid = "tscheck-p30-tidy-" + sfx()
        mdb().triage_msgs.insert_one({"_id": mid, "client_id": uid, "from_name": "DMARC", "from_email": "noreply-dmarc-support@google.com",
                                      "subject": "Report domain: x.example Submitter: google.com", "body": "aggregate report",
                                      "status": "Open", "processed": True, "category": "Other", "priority": "Normal", "draft": "",
                                      "received_at": now, "created_at": now, "month": now[:7], "attachments": "[]", "summary": ""})
        g = c.get("/portal/triage/tidy")
        assert g.status_code == 200 and g.json()["count"] == 1, g.text
        assert mdb().triage_msgs.find_one({"_id": mid})["status"] == "Open"
        p = c.post("/portal/triage/tidy").json()
        assert p["closed"] == 1, p
        assert mdb().triage_msgs.find_one({"_id": mid})["status"] == "No reply needed"
        assert c.get("/portal/triage/tidy").json()["count"] == 0
    finally:
        drop_user(uid)
