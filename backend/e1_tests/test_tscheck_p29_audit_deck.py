from conftest import audit_payload, admin_c
import httpx
BASE = "http://localhost:8001/api"
def test_audit_negative_volume_422():
    p = audit_payload("GPT 5.5", slug="p29neg"); p["tasks"]["leads"]["volume"] = -5
    r = httpx.post(BASE + "/audit", json=p, timeout=60); assert r.status_code == 422, r.text
    assert {"field": "tasks.leads.volume", "message": "Enter 0 or more"} in r.json()["fields"]
def test_deck_preview_modes():
    a = admin_c()
    base = {"company": "tscheck-p29deck", "industry": "Home services", "team_size": 6, "hourly_cost": 38,
            "tools": [{"slug": "email-reply-drafter", "tasks": 100, "minutes": 5, "share": 60}]}
    out = {}
    for m in ("client", "fieldwork", "both"):
        r = a.post("/admin/decks/preview", json={**base, "setup_mode": m}); assert r.status_code == 200, r.text; out[m] = r.json()
    assert not out["client"].get("setup"), out["client"]
    assert out["fieldwork"].get("setup"), out["fieldwork"]
    print({m: {k: v for k, v in o.items() if k in ("setup", "payback_weeks", "payback_months", "slides", "setup_mode")} for m, o in out.items()})

def _make(a, mode, s):
    r = a.post("/admin/decks", json={"company": f"tscheck-p29deck-{mode}-{s}", "industry": "Home services", "team_size": 6, "hourly_cost": 38,
        "tools": [{"slug": "email-reply-drafter", "tasks": 100, "minutes": 5, "share": 60}], "setup_mode": mode}, timeout=180)
    assert r.status_code in (200, 201), r.text
    return r.json()
def test_deck_both_adds_comparison_slide():
    import io, uuid
    a = admin_c(); s = uuid.uuid4().hex[:6]
    c = _make(a, "client", s); b = _make(a, "both", s)
    try:
        assert b["slides"] == c["slides"] + 1, (c["slides"], b["slides"])
        f = a.get(f"/admin/decks/{b['id']}/file/pptx", timeout=60); assert f.status_code == 200
        try:
            from pptx import Presentation
            txt = " ".join(sh.text_frame.text for sl in Presentation(io.BytesIO(f.content)).slides for sh in sl.shapes if sh.has_text_frame)
            assert "Fieldwork" in txt and ("yourself" in txt.lower() or "self" in txt.lower()), txt[:300]
        except ImportError:
            pass
    finally:
        a.delete(f"/admin/decks/{c['id']}"); a.delete(f"/admin/decks/{b['id']}")
def test_example_share_links_still_download():
    a = admin_c()
    ex = [d for d in a.get("/admin/decks").json() if d.get("example") and (d.get("share") or {}).get("active")]
    assert ex
    for d in ex:
        for e in ("pptx", "pdf"):
            r = httpx.get(f"{BASE}/decks/s/{d['share']['token']}/{e}", timeout=60)
            assert r.status_code == 200 and len(r.content) > 10000, (d["company"], e, r.status_code)
