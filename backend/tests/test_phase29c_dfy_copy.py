# Phase 29c: done-for-you setup scope copy, Terms line, example decks. Run serially.
import json
import os
import re
import sys

import requests
from dotenv import load_dotenv

sys.path.insert(0, "/app/backend")
load_dotenv("/app/frontend/.env")
B = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") + "/api"
from tool_catalog import BUILT, DFY_ANALOGY, DFY_STEPS  # noqa: E402

TERMS_LINE = "Done-for-you setup is a one-time charge and is not refundable once your setup call has taken place."


def test_every_built_tool_has_scope_and_frontend_matches_backend():
    assert {t["slug"] for t in BUILT} == set(DFY_STEPS)
    js = open("/app/frontend/src/lib/dfy.js").read()
    front = json.loads(re.search(r"DFY_STEPS = (\{.*?\});", js, re.S).group(1))
    assert front == DFY_STEPS
    assert json.loads(re.search(r"DFY_ANALOGY = (\".*?\");", js).group(1)) == DFY_ANALOGY


def test_faq_has_both_questions_with_analogy_and_scope():
    d = json.load(open("/app/frontend/src/content/faq.json"))
    items = {it["q"]: " ".join(it["a"]) for s in d["sections"] for it in (s["items"] if isinstance(s["items"], list) else [])}
    assert DFY_ANALOGY in items["Is there an upfront fee?"]
    inc = items["What does done-for-you setup include?"]
    assert "We connect HubSpot or Pipedrive and import your contacts." in inc and "not refundable" in inc


def test_terms_line_present_once_in_billing_section_and_built_page():
    src = open("/app/frontend/src/lib/legalText.js").read()
    assert src.count(TERMS_LINE) == 1
    billing = src[src.index('"Subscriptions, billing and renewal"'):]
    assert billing.index(TERMS_LINE) < billing.index("]]")
    assert TERMS_LINE in open("/app/frontend/build/terms/index.html").read()


def test_pricing_build_shows_analogy_and_scope():
    html = open("/app/frontend/build/pricing/index.html").read()
    assert "flat-pack furniture" in html and "We enter your rate card." in html


def test_confirmation_email_has_analogy_scope_and_booking_link():
    src = open("/app/backend/setup_requests.py").read()
    body = src[src.index("async def notify"):src.index("ahtml, atext")]
    assert "DFY_ANALOGY" in body and "DFY_STEPS" in body and "booking_link()" in body


def test_no_dashes_in_new_copy():
    for txt in list(DFY_STEPS.values()) + [DFY_ANALOGY, TERMS_LINE]:
        assert "\u2014" not in txt and "\u2013" not in txt


def test_example_deck_share_links_serve_new_wording():
    import pymupdf
    for tok in ("EP6bpSj4mi6ATySjIOLkOxSayQDwqEXW", "0W8U7urbfM5aCl7SIELOyONBXDwv71wb"):
        r = requests.get(f"{B}/decks/s/{tok}/pdf?download=1", timeout=60)
        assert r.status_code == 200
        text = "\n".join(p.get_text() for p in pymupdf.open(stream=r.content, filetype="pdf"))
        assert "flat-pack furniture" in text and "WHAT WE DO ON THE CALL" in text
