# Phase 23: every public route returns its own full HTML without JavaScript; unknown routes are a real 404.
import os
import re
import requests
import pytest

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
PUBLIC = ["/", "/services", "/how-we-work", "/pricing", "/about", "/audit", "/roi-calculator", "/contact",
          "/automations", "/try", "/faq", "/privacy", "/terms"]


def body(html):
    i = html.find('<div id="root"')
    return html[i:html.rfind("</body>")]


def words(b):
    t = re.sub(r"<script[\s\S]*?</script>|<style[\s\S]*?</style>", " ", b)
    return len(re.sub(r"<[^>]+>", " ", t).split())


@pytest.mark.parametrize("route", PUBLIC)
def test_route_has_full_html_and_one_h1(route):
    r = requests.get(f"{BASE_URL}{route}", headers={"Accept": "text/html"}, timeout=60)
    assert r.status_code == 200
    b = body(r.text)
    assert f'data-route="{route}"' in r.text
    assert len(re.findall(r"<h1[\s>]", b)) == 1
    assert words(b) >= 100
    assert "tel:+19083007491" in b
    assert "\u2014" not in b and "\u2013" not in b


def test_unique_titles():
    titles = [re.search(r"<title>([^<]*)", requests.get(f"{BASE_URL}{r}", timeout=60).text).group(1) for r in PUBLIC]
    assert len(set(titles)) == len(titles)


def test_unknown_route_is_404():
    r = requests.get(f"{BASE_URL}/no-such-page-p23", headers={"Accept": "text/html"}, timeout=60)
    assert r.status_code == 404 and "noindex" in r.text


def test_private_route_not_prerendered():
    r = requests.get(f"{BASE_URL}/portal", headers={"Accept": "text/html"}, timeout=60)
    assert r.status_code == 200 and 'data-route=' not in r.text


def test_faq_html_has_all_answers_and_phone():
    b = body(requests.get(f"{BASE_URL}/faq", timeout=60).text)
    assert "(908) 300-7491" in b and b.count('data-testid="faq-item-') >= 30


def test_pricing_html_has_stored_prices():
    b = body(requests.get(f"{BASE_URL}/pricing", timeout=60).text)
    for t in requests.get(f"{BASE_URL}/api/tools/catalog", timeout=30).json():
        assert t["name"] in b.replace("&amp;", "&")


def test_org_schema_has_phone_and_email():
    h = requests.get(f"{BASE_URL}/", timeout=60).text
    assert '"telephone":"+1-908-300-7491"' in h.replace(" ", "") and "hello@fieldworkopsdesk.com" in h


def test_home_form_saves_without_company():
    r = requests.post(f"{BASE_URL}/api/contact", json={"name": "TEST p23", "email": "test.p23.pytest@example.com", "message": "TEST", "form": "home"}, timeout=30)
    assert r.status_code == 201 and r.json()["source"] == "contact"
    r = requests.post(f"{BASE_URL}/api/contact", json={"name": "TEST p23", "email": "test.p23.pytest@example.com", "message": "TEST"}, timeout=30)
    assert r.status_code == 422
