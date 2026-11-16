# ruff: noqa: F403, F405
from p30_helpers import *


def test_rewrite_fill_send_gate_persist():
    adm, ns, made = admin_c(), login(*NORTHSIDE), []
    try:
        j = inject(adm, raw("tscheck-p30 lead sample", "Here is the sample of leads. What do you think?",
                            frm="Dana Lee <delivered+tscheck-dana@resend.dev>"), made)
        mid = j["id"]
        before = ns.get(f"/portal/triage/messages/{mid}").json()["draft"]
        r = ns.post(f"/portal/triage/messages/{mid}/rewrite", json={"notes": "  "})
        assert r.status_code == 422, r.text
        assert ns.get(f"/portal/triage/messages/{mid}").json()["draft"] == before
        notes = "Thanks, the sample is close. Send 50 more leads in the Dallas area and we will review by Friday."
        r = ns.post(f"/portal/triage/messages/{mid}/rewrite", json={"notes": notes}, timeout=90)
        assert r.status_code == 200, r.text
        d = r.json()["draft"]
        assert "50" in d and "Dallas" in d and "Friday" in d and not any(x in d for x in DASHES), d
        assert ns.get(f"/portal/triage/messages/{mid}").json()["draft"] == d
        dr = "Hi Dana,\n\nPrice is [To confirm: price] and start is [To confirm: start date].\n\nMaya"
        assert ns.patch(f"/portal/triage/messages/{mid}", json={"draft": dr}).status_code == 200
        r = ns.post(f"/portal/triage/messages/{mid}/reply", json={"draft": dr})
        assert r.status_code == 422, r.text
        assert ns.get(f"/portal/triage/messages/{mid}").json()["status"] == "Open"
        r = ns.post(f"/portal/triage/messages/{mid}/fill", json={"draft": dr, "answers": [{"n": 1, "answer": "$400"}, {"n": 2, "answer": "Monday"}]}, timeout=90)
        assert r.status_code == 200 and "[to confirm" not in r.json()["draft"].lower() and "$400" in r.json()["draft"], r.text
    finally:
        cleanup(made)
