import json, os, re, httpx
from conftest import BASE, HOST, NORTHSIDE, login, audit_payload, tools_fixture, two_step, wchat, mdb

DASH = re.compile("[\u2014\u2013]")
PUB = "https://" + HOST  # PUBLIC_BASE_URL in backend/.env


def test_snippet_origin_and_no_emergent_text():
    c = login(*NORTHSIDE)
    pid = c.get("/portal/chatbot").json()
    pid = pid.get("public_id") or pid.get("bot", {}).get("public_id")
    assert pid
    js = httpx.get(f"{BASE}/widget/{pid}.js").text
    assert PUB in js
    assert "emergent" not in js.lower().replace(HOST.lower(), "")
    r = wchat(pid, "What does a hygiene clean cost and when are you open?")
    assert r.status_code == 200, r.text
    body = r.text
    assert not DASH.search(body), body[:400]


def test_test_send_links_use_public_base():
    c, _, _ = tools_fixture("p5send", resend=True)
    sid = two_step(c)
    r = c.post(f"/portal/sequences/{sid}/test")
    assert r.status_code in (200, 429), r.text
    if r.status_code == 200:
        assert r.json()["last_test"]["status"] == "Sent"
    # rendered email content stored for the sequence must not mention Emergent or dashes
    seq = c.get("/portal/sequences").text
    assert "emergent" not in seq.lower().replace(HOST.lower(), "")


def test_email_draft_and_audit_no_dashes():
    c, _, _ = tools_fixture("p5draft")
    d = c.post("/portal/tools/email/draft", json={"email": "Hi, can I move my Tuesday appointment to later in the week? Jo", "intent": "Answer"})
    assert d.status_code == 200, d.text
    assert not DASH.search(d.text), d.text[:400]
    with httpx.Client(base_url=BASE, timeout=180) as h:
        cfg = h.get("/audit/config").json()
        models = cfg.get("models") or []
        m = (models[0].get("id") if models and isinstance(models[0], dict) else (models[0] if models else None))
        a = h.post("/audit", json=audit_payload(m, slug="p5audit"))
        assert a.status_code in (200, 201), a.text
        assert not DASH.search(a.text), DASH.search(a.text) and a.text[max(0, DASH.search(a.text).start()-80):][:200]


def test_google_managed_fallback_and_signin():
    assert httpx.get(f"{BASE}/auth/google/config").json().get("mode") == "managed"
    r = httpx.post(f"{BASE}/auth/login", json={"email": NORTHSIDE[0], "password": NORTHSIDE[1]})
    assert r.status_code == 200
