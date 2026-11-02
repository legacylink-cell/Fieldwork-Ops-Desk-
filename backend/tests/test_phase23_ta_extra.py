# Phase 23 TA extra: no-JS SSR HTML checks, 404, private routes, home contact form, sample v3, legal wording
import os, re, json, html as H
import pytest, requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
ROUTES = ["/", "/services", "/how-we-work", "/pricing", "/about", "/audit", "/roi-calculator", "/contact",
          "/automations", "/try", "/faq", "/privacy", "/terms"]
HDR = {"Accept": "text/html"}
_cache = {}


def get(p):
    if p not in _cache:
        _cache[p] = requests.get(BASE_URL + p, headers=HDR, timeout=60)
    return _cache[p]


def text_of(body):
    m = re.search(r'<div id="root"[^>]*>(.*)</div>\s*(<script|</body>)', body, re.S)
    inner = m.group(1) if m else body
    inner = re.sub(r"<script.*?</script>|<style.*?</style>", " ", inner, flags=re.S)
    return H.unescape(re.sub(r"<[^>]+>", " ", inner))


@pytest.mark.parametrize("p", ROUTES)
def test_public_route_ssr(p):
    r = get(p)
    assert r.status_code == 200
    b = r.text
    m = re.search(r'<div id="root"([^>]*)>', b)
    assert m and f'data-route="{p}"' in m.group(1), m and m.group(1)
    assert len(text_of(b).split()) > 100
    assert len(re.findall(r"<h1[\s>]", b)) == 1
    assert len(re.findall(r"<title>", b)) == 1
    assert re.search(r'<link rel="canonical"[^>]*>', b)
    assert 'property="og:title"' in b and 'property="og:description"' in b
    assert "application/ld+json" in b
    assert "tel:+19083007491" in b
    assert "\u2014" not in text_of(b) and "\u2013" not in text_of(b), "em/en dash in body"


def test_titles_descriptions_unique():
    titles, descs = set(), set()
    for p in ROUTES:
        b = get(p).text
        titles.add(re.search(r"<title>(.*?)</title>", b, re.S).group(1))
        descs.add(re.search(r'<meta name="description" content="([^"]*)"', b).group(1))
    assert len(titles) == len(ROUTES) and len(descs) == len(ROUTES)


def test_404_unknown():
    r = requests.get(BASE_URL + "/no-such-page", headers=HDR, timeout=60)
    assert r.status_code == 404
    assert "noindex" in r.text.lower()
    assert 'data-route="/__not-found"' in r.text


@pytest.mark.parametrize("p", ["/portal", "/admin"])
def test_private_not_prerendered(p):
    r = requests.get(BASE_URL + p, headers=HDR, timeout=60)
    assert r.status_code == 200
    assert "data-route" not in re.search(r'<div id="root"[^>]*>', r.text).group(0)


def test_org_jsonld_phone_email():
    b = get("/").text
    blocks = re.findall(r'<script type="application/ld\+json"[^>]*>(.*?)</script>', b, re.S)
    joined = " ".join(blocks)
    assert "+1-908-300-7491" in joined and "hello@fieldworkopsdesk.com" in joined


def test_faq_content():
    t = text_of(get("/faq").text)
    assert "(908) 300-7491" in t
    assert "we're a small team" not in t.lower().replace("\u2019", "'") and "we are a small team" not in t.lower() and "no phone line" not in t.lower()


def test_legal_wording():
    for p in ["/terms", "/privacy"]:
        t = text_of(get(p).text)
        for bad in ["Plans are billed", "Plans include", "your plan and billing status"]:
            assert bad not in t, (p, bad)
    assert "Each tool is billed monthly in advance" in text_of(get("/terms").text)


def test_pricing_has_prices_in_html():
    t = text_of(get("/pricing").text)
    assert re.search(r"\$\d", t)


def test_home_contact_ok_without_company():
    r = requests.post(BASE_URL + "/api/contact", json={"name": "TEST_Home", "email": "test_home_ta@example.com",
                      "message": "TEST message", "form": "home"}, timeout=30)
    assert r.status_code == 201, r.text
    assert r.json()["source"] == "contact"


def test_contact_page_requires_company():
    r = requests.post(BASE_URL + "/api/contact", json={"name": "TEST_C", "email": "test_c@example.com",
                      "message": "x", "form": "contact"}, timeout=30)
    assert r.status_code == 422 and "company" in r.json()["detail"]["errors"]
    r = requests.post(BASE_URL + "/api/contact", json={"form": "home"}, timeout=30)
    assert r.status_code == 422
    assert set(r.json()["detail"]["errors"]) == {"name", "email", "message"}


def test_sample_v3_no_our_team():
    r = requests.get(BASE_URL + "/api/reports/sample", timeout=30)
    assert r.status_code == 200
    assert "our team" not in json.dumps(r.json()).lower()
