# Phase 7: Cal.com booking replacement - backend + SSR/SEO regression
import os, re, pytest, requests
from pymongo import MongoClient

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/") or open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].split()[0].rstrip("/")


def _db():
    env = dict(l.split("=", 1) for l in open("/app/backend/.env").read().splitlines() if "=" in l)
    return MongoClient(env["MONGO_URL"].strip('"'))[env["DB_NAME"].strip('"')]


# Contact page initial HTML title (SEO middleware)
def test_contact_initial_title():
    r = requests.get(f"{BASE_URL}/contact", timeout=30)
    assert r.status_code == 200
    m = re.search(r"<title>(.*?)</title>", r.text, re.S)
    assert m and m.group(1).strip().replace("&amp;", "&") == "Contact us or book a 20-minute discovery call | Fieldwork"


# Booking embed is lazy only, and no em dashes in public initial HTML
@pytest.mark.parametrize("path", ["/", "/contact", "/pricing", "/how-it-works", "/privacy", "/terms"])
def test_initial_html_booking_lazy(path):
    r = requests.get(f"{BASE_URL}{path}", timeout=30)
    assert r.status_code == 200
    low = r.text.lower()
    assert "app.cal.com/embed" not in low  # lazy only


# Demo limit message contains exact CTA phrase
def test_demo_limit_message():
    db = _db()
    db.demo_runs.delete_many({})
    last = None
    for _ in range(7):
        last = requests.post(f"{BASE_URL}/api/demo", json={"url": "https://example.com"}, timeout=90)
        if last.status_code == 429:
            break
    db.demo_runs.delete_many({})
    assert last.status_code == 429, last.text
    assert "Book a 20-minute discovery call" in last.text
    assert "—" not in last.text and "–" not in last.text


# Contact form still works
def test_contact_form_submit():
    r = requests.post(f"{BASE_URL}/api/contact", json={"name": "TEST_cal", "email": "test_cal@example.com",
                                                       "company": "TEST co", "message": "Testing the cal swap form."}, timeout=30)
    assert r.status_code in (200, 201), r.text


# Login regression
def test_login_client():
    r = requests.post(f"{BASE_URL}/api/auth/login", json={"email": "tom@haldenandsons.co", "password": "Halden-Demo-2026"}, timeout=30)
    assert r.status_code == 200
    assert r.json()["user"]["email"] == "tom@haldenandsons.co"
