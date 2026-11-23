from p32_helpers import C, fixture
cl = fixture("ai")

def test_ai_draft(cl):
    r = cl.c.post(f"{C}/ai", json={"subject": "", "notes": ""})
    assert r.status_code == 422 and r.json()["detail"] == "Tell us what the email should say first."
    r = cl.c.post(f"{C}/ai", json={"subject": "", "notes": "We are closed on Thanksgiving Day and reopen Friday at 9 AM."})
    assert r.status_code == 200, r.text
    j = r.json(); b = j["body"]
    assert j["subject"] and "{first_name}" in b.split("\n")[0], j
    assert "\u2014" not in b + j["subject"] and "\u2013" not in b + j["subject"]
    assert "Thanksgiving" in b and "9" in b
