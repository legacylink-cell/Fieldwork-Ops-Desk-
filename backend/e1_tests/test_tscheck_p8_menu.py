# ruff: noqa: F403, F405
from conftest import *
def test_catalog_only_four_built_tools(client):
    r = client.get("/tools/catalog"); assert r.status_code == 200
    got = {t["slug"]: (t["setup"], t["monthly"]) for t in r.json()}
    assert got == {"website-chatbot": (900, 79), "email-reply-drafter": (300, 29), "review-replies": (600, 39), "lead-follow-up": (1200, 79)}
    txt = client.get("/catalog").text
    for w in ("Starter", "Growth", "Pro plan"): assert w not in txt, w
