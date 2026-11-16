# ruff: noqa: F403, F405
from p30_helpers import *


def test_rules_save_limit_apply_redraft():
    adm, ns, made = admin_c(), login(*NORTHSIDE), []
    prev = mdb().triage_settings.find_one({"_id": NS_ID}, {"rules": 1, "rules_updated_at": 1}) or {}
    try:
        assert ns.put("/portal/triage/rules", json={"category": "Sales lead", "text": "x" * 1001}).status_code == 422
        rule = "Politely decline vendor pitches and say we are not taking new suppliers right now."
        r = ns.put("/portal/triage/rules", json={"category": "Sales lead", "text": rule})
        assert r.status_code == 200 and r.json()["rules"]["Sales lead"] == rule, r.text
        assert ns.get("/portal/triage/rules").json()["rules"]["Sales lead"] == rule
        j = inject(adm, raw("tscheck-p30 wholesale gloves partnership", "Hi, I sell nitrile gloves wholesale. Can I book a call to become your supplier?",
                            frm="Vic Vendor <delivered+tscheck-vic@resend.dev>"), made)
        m = ns.get(f"/portal/triage/messages/{j['id']}").json()
        assert m["category"] == "Sales lead" and (m["rule_used"] or {}).get("category") == "Sales lead", m
        low = m["draft"].lower()
        assert "supplier" in low or "not taking" in low or "decline" in low, m["draft"]
        r = ns.post(f"/portal/triage/messages/{j['id']}/redraft", timeout=90)
        assert r.status_code == 200 and r.json()["rule_used"]["category"] == "Sales lead", r.text
    finally:
        cleanup(made)
        upd = {"$unset": {"rules": "", "rules_updated_at": ""}} if "rules" not in prev else {"$set": {"rules": prev["rules"], "rules_updated_at": prev.get("rules_updated_at")}}
        mdb().triage_settings.update_one({"_id": NS_ID}, upd)
