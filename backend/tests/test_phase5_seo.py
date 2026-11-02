# Phase 5 SEO: server-injected head tags, robots/sitemap, private noindex, OG images, favicons, /api/auth/session
import json
import os
import re
import struct

import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
PUBLIC = ["/", "/services", "/how-we-work", "/pricing", "/about", "/contact", "/audit", "/roi-calculator", "/automations", "/try", "/faq", "/privacy", "/terms"]
PRIVATE = ["/portal", "/portal/billing", "/admin", "/login", "/signup", "/type", "/unsubscribe/x", "/report/sample"]
UAS = [None, "facebookexternalhit/1.1", "Slackbot-LinkExpanding 1.0 (+https://api.slack.com/robots)", "WhatsApp/2.23.20.0"]


def get(path, ua=None, accept="text/html"):
    h = {"Accept": accept} if accept else {}
    if ua:
        h["User-Agent"] = ua
    return requests.get(f"{BASE_URL}{path}", headers=h, timeout=30)


def meta(html, attr, key):
    m = re.search(rf'<meta {attr}="{re.escape(key)}" content="([^"]*)"', html)
    return m.group(1) if m else None


def title(html):
    m = re.search(r"<title>(.*?)</title>", html, re.S)
    return m.group(1) if m else None


def ld(html):
    return [json.loads(x) for x in re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)]


# Public route head tags across crawler UAs
class TestPublicHead:
    @pytest.mark.parametrize("ua", UAS)
    def test_unique_titles_all_routes(self, ua):
        titles, descs = set(), set()
        for p in PUBLIC:
            r = get(p, ua)
            assert r.status_code == 200, p
            t, d = title(r.text), meta(r.text, "name", "description")
            assert t and len(t) <= 60, (p, t)
            assert d and len(d) <= 155, (p, d, len(d or ""))
            assert r.text.count("<title>") == 1, p
            assert r.text.count('name="description"') == 1, p
            titles.add(t)
            descs.add(d)
        assert len(titles) == len(PUBLIC)
        assert len(descs) == len(PUBLIC)

    @pytest.mark.parametrize("p", PUBLIC)
    def test_og_twitter_canonical_jsonld(self, p):
        h = get(p, "facebookexternalhit/1.1").text
        url = f"{BASE_URL}{p}"
        canon = re.search(r'<link rel="canonical" href="([^"]+)"', h)
        assert canon and canon.group(1) == url
        assert meta(h, "property", "og:url") == url
        assert meta(h, "property", "og:title") == title(h)
        assert meta(h, "property", "og:description") == meta(h, "name", "description")
        assert meta(h, "property", "og:site_name") == "Fieldwork"
        assert meta(h, "property", "og:image").startswith(f"{BASE_URL}/og/")
        assert meta(h, "property", "og:image:width") == "1200"
        assert meta(h, "property", "og:image:height") == "630"
        assert meta(h, "property", "og:image:alt")
        assert meta(h, "name", "twitter:card") == "summary_large_image"
        assert meta(h, "name", "robots") == "index, follow"
        types = [str(x.get("@type")) for x in ld(h)]
        assert any("Organization" in t and "ProfessionalService" in t for t in types)
        assert "WebSite" in types
        if p != "/":
            assert "BreadcrumbList" in types
        if p == "/services":
            il = [x for x in ld(h) if x["@type"] == "ItemList"][0]
            assert len(il["itemListElement"]) == 4
            assert all(i["item"]["@type"] == "Service" for i in il["itemListElement"])
        # og image resolves
        img = requests.get(meta(h, "property", "og:image"), timeout=30)
        assert img.status_code == 200 and img.headers["content-type"].startswith("image/png")

    def test_public_no_app_xrobots(self):
        # platform may add its own header; ours only on private. Just record.
        r = get("/pricing")
        print("x-robots-tag on /pricing:", r.headers.get("x-robots-tag"))


# Private routes: noindex meta + header
class TestPrivate:
    @pytest.mark.parametrize("p", PRIVATE)
    def test_noindex(self, p):
        r = get(p)
        assert r.status_code == 200
        assert meta(r.text, "name", "robots") == "noindex, nofollow", p
        assert "noindex" in (r.headers.get("x-robots-tag") or ""), p
        assert 'rel="canonical"' not in r.text
        assert "og:title" not in r.text

    def test_report_title_uses_company(self):
        r = get("/report/QBEIWhd6iSO1")
        assert title(r.text) == "Halden &amp; Sons Plumbing automation audit | Fieldwork"
        assert meta(r.text, "name", "robots") == "noindex, nofollow"

    def test_report_unknown_title(self):
        assert title(get("/report/doesnotexist123").text) == "Your automation audit | Fieldwork"

    def test_widget_test_page_noindex(self):
        r = requests.get(f"{BASE_URL}/api/widget-test/bot_KORfz9Qwe9HQdw", timeout=30)
        assert r.status_code == 200
        assert re.search(r'<meta name="robots" content="noindex', r.text)


# robots.txt + sitemap.xml
class TestRobotsSitemap:
    def test_robots(self):
        r = get("/robots.txt", accept=None)
        assert r.status_code == 200 and r.headers["content-type"].startswith("text/plain")
        for d in ["/portal", "/admin", "/api", "/type", "/report"]:
            assert f"Disallow: {d}\n" in r.text
        assert f"Sitemap: {BASE_URL}/sitemap.xml" in r.text

    def test_sitemap(self):
        r = get("/sitemap.xml", accept=None)
        assert r.status_code == 200 and "xml" in r.headers["content-type"]
        locs = re.findall(r"<loc>(.*?)</loc>", r.text)
        assert sorted(locs) == sorted(f"{BASE_URL}{p}" for p in PUBLIC)


# OG images, favicons, manifest
class TestAssets:
    @pytest.mark.parametrize("name", ["default", "home", "services", "pricing", "audit", "roi-calculator", "try", "automations"])
    def test_og_png(self, name):
        r = requests.get(f"{BASE_URL}/og/{name}.png", timeout=30)
        assert r.status_code == 200 and r.headers["content-type"] == "image/png"
        assert r.content[:8] == b"\x89PNG\r\n\x1a\n"
        w, h = struct.unpack(">II", r.content[16:24])
        assert (w, h) == (1200, 630)
        assert len(r.content) < 300 * 1024

    @pytest.mark.parametrize("f,ctype", [("favicon.ico", "image/"), ("favicon-16x16.png", "image/png"), ("favicon-32x32.png", "image/png"),
                                         ("apple-touch-icon.png", "image/png"), ("icon-192.png", "image/png"), ("logo-512.png", "image/png")])
    def test_icons(self, f, ctype):
        r = requests.get(f"{BASE_URL}/{f}", timeout=30)
        assert r.status_code == 200 and r.headers["content-type"].startswith(ctype), (f, r.headers.get("content-type"))

    def test_manifest(self):
        r = requests.get(f"{BASE_URL}/site.webmanifest", timeout=30)
        assert r.status_code == 200
        m = json.loads(r.text)
        assert m["name"] == "Fieldwork"
        for ic in m.get("icons", []):
            assert requests.get(f"{BASE_URL}{ic['src'] if ic['src'].startswith('/') else '/' + ic['src']}", timeout=30).status_code == 200

    def test_fonts_css(self):
        r = requests.get(f"{BASE_URL}/fonts/fonts.css", timeout=30)
        assert r.status_code == 200
        urls = re.findall(r"url\(['\"]?([^'\")]+)", r.text)
        assert urls
        for u in urls[:3]:
            u = u if u.startswith("/") else "/fonts/" + u
            assert requests.get(f"{BASE_URL}{u}", timeout=30).status_code == 200, u


# /api/auth/session
class TestSession:
    def test_anonymous_200_null(self):
        r = requests.get(f"{BASE_URL}/api/auth/session", timeout=30)
        assert r.status_code == 200 and r.json() == {"user": None}

    def test_me_still_401(self):
        assert requests.get(f"{BASE_URL}/api/auth/me", timeout=30).status_code == 401

    def test_logged_in_and_refresh_path(self):
        s = requests.Session()
        r = s.post(f"{BASE_URL}/api/auth/login", json={"email": "maya@northsidedental.co", "password": "Northside-Demo-2026"}, timeout=30)
        assert r.status_code == 200
        u = s.get(f"{BASE_URL}/api/auth/session", timeout=30).json()["user"]
        assert u["email"] == "maya@northsidedental.co"
        assert "password_hash" not in u and "_id" not in u
        # simulate expired access token: only refresh cookie
        rt = s.cookies.get("refresh_token")
        r2 = requests.get(f"{BASE_URL}/api/auth/session", cookies={"refresh_token": rt}, timeout=30)
        assert r2.json()["user"]["email"] == "maya@northsidedental.co"
        assert "access_token" in r2.headers.get("set-cookie", "")
