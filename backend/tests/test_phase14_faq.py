# Phase 14: public FAQ page - pricing-rules API, SSR meta, JSON-LD, sitemap, OG image
import json
import os
import re

import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")


@pytest.fixture(scope="module")
def rules():
    r = requests.get(f"{BASE_URL}/api/tools/pricing-rules", timeout=20)
    assert r.status_code == 200
    return r.json()


@pytest.fixture(scope="module")
def catalog():
    r = requests.get(f"{BASE_URL}/api/tools/catalog", timeout=20)
    assert r.status_code == 200
    return r.json()


@pytest.fixture(scope="module")
def faq_html():
    r = requests.get(f"{BASE_URL}/faq", timeout=30)
    assert r.status_code == 200
    return r.text


# pricing-rules API
class TestPricingRules:
    def test_top_level(self, rules):
        assert rules["bundle_percent"] == 15
        assert rules["bundle_min"] == 3
        assert rules["trial_days"] == 14

    def test_caps_and_limits_per_slug(self, rules, catalog):
        slugs = {t["slug"] for t in catalog}
        assert len(slugs) == 11
        assert set(rules["trial_caps"]) == slugs
        assert set(rules["limits"]) == slugs
        for s, caps in rules["trial_caps"].items():
            assert caps, s
            for c in caps:
                assert isinstance(c["n"], int) and c["n"] > 0 and isinstance(c["unit"], str)

    def test_caps_match_code(self, rules):
        import sys
        sys.path.insert(0, "/app/backend")
        from tool_catalog import TRIAL_CAPS
        for slug, caps in TRIAL_CAPS.items():
            got = sorted(c["n"] for c in rules["trial_caps"][slug] if c["unit"] != "leads")
            assert got == sorted(caps.values()), slug
        assert {"n": 50, "unit": "leads"} in rules["trial_caps"]["lead-follow-up"]

    def test_in_openapi(self):
        r = requests.get(f"{BASE_URL}/api/openapi.json", timeout=20)
        assert r.status_code == 200
        assert "/api/tools/pricing-rules" in r.json()["paths"]


# Server-rendered SEO for /faq
class TestFaqSeo:
    def test_title_canonical_og(self, faq_html):
        assert "<title>FAQ: questions, answered | Fieldwork</title>" in faq_html
        assert re.search(r'<link[^>]+rel="canonical"[^>]+/faq"', faq_html)
        assert re.search(r'og:image"[^>]+/og/faq\.png', faq_html) or re.search(r'/og/faq\.png[^>]+og:image', faq_html)

    def test_faqpage_jsonld(self, faq_html):
        blocks = re.findall(r'<script type="application/ld\+json"[^>]*>(.*?)</script>', faq_html, re.S)
        lds = [json.loads(b) for b in blocks]
        flat = []
        for d in lds:
            flat.extend(d if isinstance(d, list) else d.get("@graph", [d]))
        faq = [d for d in flat if d.get("@type") == "FAQPage"]
        assert faq, "no FAQPage JSON-LD"
        ents = faq[0]["mainEntity"]
        assert len(ents) >= 30
        for e in ents:
            assert e["@type"] == "Question" and e["name"] and e["acceptedAnswer"]["text"]
            txt = e["name"] + e["acceptedAnswer"]["text"]
            assert "{" not in txt, txt[:120]
            assert "\u2014" not in txt and "\u2013" not in txt

    def test_no_dashes_or_emergent_in_source(self, faq_html):
        # strip preview-injected tooling scripts (not app content); keep JSON-LD
        body = re.sub(r"<script(?![^>]*ld\+json)[^>]*>.*?</script>", "", faq_html, flags=re.S)
        assert "\u2014" not in body and "\u2013" not in body
        assert "emergent" not in re.sub(r"https?://[^\s\"']+", "", body).lower()

    def test_sitemap_lists_faq(self):
        r = requests.get(f"{BASE_URL}/sitemap.xml", timeout=20)
        assert r.status_code == 200
        assert re.search(r"<loc>[^<]*/faq</loc>", r.text)

    def test_og_image(self):
        r = requests.get(f"{BASE_URL}/og/faq.png", timeout=20)
        assert r.status_code == 200
        assert r.content[:8] == b"\x89PNG\r\n\x1a\n"
