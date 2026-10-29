# Phase 6: legal pages SEO (prerender), sitemap, Stripe checkout for fresh client
import os
import re
import time
import uuid
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")


# Legal pages: initial HTML has title, robots index, canonical
@pytest.mark.parametrize("path,title", [("/privacy", "Privacy Policy | Fieldwork"), ("/terms", "Terms of Service | Fieldwork")])
def test_legal_initial_html(path, title):
    r = requests.get(f"{BASE_URL}{path}", timeout=30)
    assert r.status_code == 200
    html = r.text
    assert f"<title>{title}</title>" in html or title in html
    m = re.search(r'<meta[^>]+name="robots"[^>]+content="([^"]+)"', html)
    assert m and "noindex" not in m.group(1) and "index" in m.group(1)
    assert re.search(r'<link[^>]+rel="canonical"[^>]+href="[^"]*' + path + '"', html)


# Sitemap contains legal pages
def test_sitemap_has_legal():
    r = requests.get(f"{BASE_URL}/sitemap.xml", timeout=30)
    assert r.status_code == 200
    assert "/privacy</loc>" in r.text and "/terms</loc>" in r.text


# Billing checkout for a fresh client returns a Stripe session
def test_checkout_fresh_client():
    s = requests.Session()
    email = f"test_p6_{uuid.uuid4().hex[:8]}@example.com"
    r = s.post(f"{BASE_URL}/api/auth/register", json={"name": "TEST P6", "company": "TEST Co", "email": email, "password": "Test-Pass-2026!"}, timeout=30)
    assert r.status_code in (200, 201), r.text
    t0 = time.time()
    r = s.post(f"{BASE_URL}/api/billing/checkout", json={"plan": "starter"}, timeout=60)
    print("checkout secs", round(time.time() - t0, 2))
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["checkout_url"].startswith("https://checkout.stripe.com")
    assert d["session_id"].startswith("cs_")
    pytest.p6_email = email
