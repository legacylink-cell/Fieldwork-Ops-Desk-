# ruff: noqa: F403, F405
from p9_helpers import *
def test_catalog_ten_tools_and_timezone():
    cat = httpx.get(f"{BASE}/tools/catalog").json(); items = cat if isinstance(cat, list) else cat.get("tools", cat)
    by = {i["slug"]: i for i in items}
    assert len(items) == 10, list(by)
    assert (by["appointment-reminders"]["setup"], by["appointment-reminders"]["monthly"]) == (900, 49)
    assert (by["crm-data-entry"]["setup"], by["crm-data-entry"]["monthly"]) == (1800, 89)
    assert (by["weekly-ops-report"]["setup"], by["weekly-ops-report"]["monthly"]) == (1100, 49)
    assert not any("social" in s or "triage" in s for s in by)
    c, _, _ = trial_user("p9tz")
    set_tz(c, "America/New_York")
    assert "America/New_York" in c.get("/portal/business").text
    p = c.get("/portal/business").json(); p = p.get("profile", p); p["timezone"] = "Mars/Base"
    p = {k: v for k, v in p.items() if k not in ("logo_url", "id")}
    assert c.put("/portal/business", json=p).status_code == 422
