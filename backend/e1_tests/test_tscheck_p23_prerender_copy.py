import re, html, httpx, pytest
from conftest import HOST

U = f"https://{HOST}"
ROUTES = "/ /services /how-we-work /pricing /about /audit /roi-calculator /contact /automations /try /privacy /terms /faq".split()
_cache = {}


def get(r):
    if r not in _cache:
        _cache[r] = httpx.get(U + r, timeout=60)
    return _cache[r]


def visible(h):
    t = re.sub(r"<script.*?</script>|<style.*?</style>", "", h, flags=re.S)
    return html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", t)))


@pytest.mark.parametrize("r", ROUTES)
def test_prerendered(r):
    res = get(r); h = res.text
    assert res.status_code == 200
    assert len(re.findall(r"[A-Za-z]{2,}", visible(h))) >= 100
    assert len(re.findall(r"<h1[\s>]", h)) == 1
    assert 'rel="canonical"' in h and 'property="og:title"' in h
    assert re.search(r'<meta[^>]+name="description"', h)


def test_unique_titles_and_404():
    titles = {re.search(r"<title[^>]*>(.*?)</title>", get(r).text, re.S).group(1) for r in ROUTES}
    assert len(titles) == len(ROUTES)
    assert httpx.get(U + "/tscheck-no-such-page", timeout=60).status_code == 404


def test_faq_has_answers():
    v = visible(get("/faq").text)
    assert "Do you connect to QuickBooks or Xero?" in v and "Invoice Chaser works from" in v


@pytest.mark.parametrize("r", ROUTES)
def test_copy_rules(r):
    h = get(r).text; v = visible(h)
    assert not re.search("[\u2013\u2014]", v), "dash"
    assert "Emergent" not in v and "$4,500" not in v
    assert not re.search(r"\bour team\b|Zoho|two-way sync", v, re.I)
    assert not re.search(r"\b(organis|optimis|recognis|prioritis|colour|behaviour|favour)", v, re.I)
    assert not re.search(r"\b(monthly|annual|starter|growth|pricing) plans?\b|\bplans? (start|from)\b", v, re.I)
    assert "tel:+19083007491" in h
    for b in re.findall(r"<a[^>]*>([^<]*discovery call[^<]*)</a>", h):
        assert b.strip() == "Book a 20-minute discovery call", b
