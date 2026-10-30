# Phase 8 Part B: Business Profile/logo, Quote Generator, Invoice Chaser, Client Onboarding Docs, gating, isolation, trial cap
import io
import os
import re
import time
import uuid
import subprocess
from datetime import datetime, timezone, timedelta, date

import pytest
import requests
from dotenv import load_dotenv
from pymongo import MongoClient
from PIL import Image

load_dotenv("/app/backend/.env")
load_dotenv("/app/frontend/.env")
BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
RUN = uuid.uuid4().hex[:6]
LOGO_MSG = "Use a PNG, JPG, SVG or WebP under 5 MB."
DASH = re.compile("[\u2013\u2014]")
CREATED = {"quotes": [], "invoices": [], "templates": [], "rates": []}


def login(email, pw):
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/login", json={"email": email, "password": pw})
    assert r.status_code == 200, r.text
    s.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
    return s


def png_bytes(size=(64, 32), color=(31, 111, 92)):
    b = io.BytesIO()
    Image.new("RGB", size, color).save(b, "PNG")
    return b.getvalue()


@pytest.fixture(scope="module")
def ns():
    s = login("maya@northsidedental.co", "Northside-Demo-2026")
    orig = s.get(f"{BASE_URL}/api/portal/business").json()
    yield s
    # cleanup
    for qid in CREATED["quotes"]:
        db.quotes.delete_one({"_id": qid})
    for iid in CREATED["invoices"]:
        db.chase_invoices.delete_one({"_id": iid})
        db.inv_sends.delete_many({"invoice_id": iid})
    for tid in CREATED["templates"]:
        db.onboarding_templates.delete_one({"_id": tid})
        db.onboarding_sends.delete_many({"template_id": tid})
    for rid in CREATED["rates"]:
        db.rate_items.delete_one({"_id": rid})
    body = {k: orig[k] for k in ("business_name", "brand_color", "address", "phone", "email", "currency", "tax_rate", "payment_terms", "quote_validity_days")}
    s.put(f"{BASE_URL}/api/portal/business", json=body)


@pytest.fixture(scope="module")
def tom():
    return login("tom@haldenandsons.co", "Halden-Demo-2026")


@pytest.fixture(scope="module")
def admin():
    return login("admin@fieldwork.co", "Fieldwork-Admin-2026")


# ---------- Business profile + logo ----------
class TestBusinessProfile:
    def test_put_get_profile(self, ns):
        r = ns.get(f"{BASE_URL}/api/portal/business")
        assert r.status_code == 200
        body = {**{k: r.json()[k] for k in ("business_name", "brand_color", "address", "phone", "email", "currency", "payment_terms", "quote_validity_days")}, "tax_rate": 8.25}
        r = ns.put(f"{BASE_URL}/api/portal/business", json=body)
        assert r.status_code == 200, r.text
        assert ns.get(f"{BASE_URL}/api/portal/business").json()["tax_rate"] == 8.25

    def test_bad_color_422(self, ns):
        r = ns.put(f"{BASE_URL}/api/portal/business", json={"business_name": "X", "brand_color": "red"})
        assert r.status_code == 422

    def test_logo_png_upload_and_serve(self, ns):
        r = ns.post(f"{BASE_URL}/api/portal/business/logo", files={"file": ("logo.png", png_bytes(), "image/png")})
        assert r.status_code == 200, r.text
        url = r.json()["logo_url"]
        assert url and "/api/public/logo/" in url
        g = requests.get(url)
        assert g.status_code == 200 and g.headers["content-type"].startswith("image/png")
        assert g.content[:8] == b"\x89PNG\r\n\x1a\n"

    @pytest.mark.parametrize("name,data,ct", [
        ("a.gif", b"GIF89a" + b"\0" * 20, "image/gif"),
        ("a.txt", b"hello", "text/plain"),
        ("big.png", b"\x89PNG" + b"\0" * (5 * 1024 * 1024 + 10), "image/png"),
        ("evil.svg", b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>', "image/svg+xml"),
        ("evil2.svg", b'<svg xmlns="http://www.w3.org/2000/svg" onload="alert(1)"></svg>', "image/svg+xml"),
        ("fake.png", b"not a png at all", "image/png"),
    ])
    def test_logo_rejected(self, ns, name, data, ct):
        r = ns.post(f"{BASE_URL}/api/portal/business/logo", files={"file": (name, data, ct)})
        assert r.status_code == 422, r.text
        assert r.json()["detail"] == LOGO_MSG


# ---------- Quote generator ----------
class TestQuotes:
    def test_rates_crud(self, ns):
        rates = ns.get(f"{BASE_URL}/api/portal/quotes/rates").json()
        assert len(rates) >= 6
        r = ns.post(f"{BASE_URL}/api/portal/quotes/rates", json={"name": f"TEST_item{RUN}", "unit": "each", "unit_price": 12.5})
        assert r.status_code == 201
        rid = r.json()["id"]
        r = ns.put(f"{BASE_URL}/api/portal/quotes/rates/{rid}", json={"name": f"TEST_item{RUN}", "unit": "each", "unit_price": 15})
        assert r.json()["unit_price"] == 15
        assert ns.delete(f"{BASE_URL}/api/portal/quotes/rates/{rid}").status_code == 204
        assert ns.delete(f"{BASE_URL}/api/portal/quotes/rates/{rid}").status_code == 404

    def test_draft_price_send_accept(self, ns):
        rates = {r["id"]: r for r in ns.get(f"{BASE_URL}/api/portal/quotes/rates").json()}
        r = ns.post(f"{BASE_URL}/api/portal/quotes/draft", json={
            "customer": {"name": "TEST Pat Quinn", "email": "delivered+quoteA@resend.dev"},
            "job": "New patient exam and one filling, plus a porcelain crown on the upper molar."}, timeout=90)
        assert r.status_code == 201, r.text
        q = r.json()
        CREATED["quotes"].append(q["id"])
        print("LINES", [(l["name"], l["qty"], l["unit_price"], l["custom"]) for l in q["lines"]])
        assert q["status"] == "Draft" and q["tax_rate"] == 8.25
        priced = [l for l in q["lines"] if not l["custom"]]
        assert priced, "no rate-card lines"
        for l in priced:
            assert l["unit_price"] == rates[l["rate_id"]]["unit_price"]
        customs = [l for l in q["lines"] if l["custom"]]
        assert customs and all(l["unit_price"] is None and l["description"] == "Custom, set a price" for l in customs)
        assert q["missing_prices"] is True
        s = ns.post(f"{BASE_URL}/api/portal/quotes/{q['id']}/send")
        assert s.status_code == 422 and s.json()["detail"] == "Set a price for every line before sending."
        # price custom lines so subtotal = 1525
        lines = [dict(l) for l in q["lines"]]
        rest = sum(l["qty"] * l["unit_price"] for l in priced)
        for l in lines:
            l.pop("total", None)
            if l["custom"]:
                l["unit_price"] = 0
        lines[[i for i, l in enumerate(lines) if l["custom"]][0]]["unit_price"] = round(1525 - rest, 2)
        lines.reverse()  # reorder
        body = {"customer": q["customer"], "job": q["job"], "lines": lines, "tax_rate": 8.25, "valid_until": q["valid_until"], "terms": q["terms"]}
        u = ns.put(f"{BASE_URL}/api/portal/quotes/{q['id']}", json=body)
        assert u.status_code == 200, u.text
        u = u.json()
        assert u["subtotal"] == 1525 and u["tax"] == 125.81 and u["total"] == 1650.81
        assert [l["id"] for l in u["lines"]] == [l["id"] for l in lines]
        assert u["missing_prices"] is False
        pdf = ns.get(f"{BASE_URL}/api/portal/quotes/{q['id']}/pdf")
        assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF"
        sent = ns.post(f"{BASE_URL}/api/portal/quotes/{q['id']}/send", timeout=60)
        assert sent.status_code == 200, sent.text
        sent = sent.json()
        assert sent["status"] == "Sent" and re.match(r"^Q-\d{4}$", sent["number"]) and sent["public_url"]
        token = sent["public_url"].rsplit("/", 1)[-1]
        p = requests.get(f"{BASE_URL}/api/public/quotes/{token}")
        assert p.status_code == 200 and "noindex" in p.headers.get("x-robots-tag", "")
        assert p.json()["status"] == "Viewed" and p.json()["business"]["logo_url"]
        assert ns.get(f"{BASE_URL}/api/portal/quotes/{q['id']}").json()["status"] == "Viewed"
        bad = requests.post(f"{BASE_URL}/api/public/quotes/{token}/accept", json={"name": " "})
        assert bad.status_code == 422
        a = requests.post(f"{BASE_URL}/api/public/quotes/{token}/accept", json={"name": "Pat Quinn"})
        assert a.status_code == 200 and a.json()["status"] == "Accepted"
        acc = ns.get(f"{BASE_URL}/api/portal/quotes/{q['id']}").json()["accepted"]
        assert acc["name"] == "Pat Quinn" and acc["at"] and acc.get("ip")
        again = requests.post(f"{BASE_URL}/api/public/quotes/{token}/accept", json={"name": "Pat Quinn"})
        assert again.status_code == 409
        ppdf = requests.get(f"{BASE_URL}/api/public/quotes/{token}/pdf")
        assert ppdf.status_code == 200 and ppdf.content[:4] == b"%PDF"
        time.sleep(3)
        notes = ns.get(f"{BASE_URL}/api/portal/notifications").json()
        assert any(sent["number"] in n["text"] and n["kind"] == "quote_accepted" for n in notes)
        # sent quote cannot be deleted
        assert ns.delete(f"{BASE_URL}/api/portal/quotes/{q['id']}").status_code == 409

    def _sent_quote(self, ns, email):
        """Insert a sent quote directly to avoid extra LLM calls/emails."""
        uid = db.users.find_one({"email": "maya@northsidedental.co"})["_id"]
        qid, tok = uuid.uuid4().hex, uuid.uuid4().hex
        db.quotes.insert_one({"_id": qid, "client_id": uid, "number": f"Q-T{RUN[:3]}", "status": "Sent", "customer": {"name": "TEST Dee", "email": email},
                              "job": "test", "lines": [{"id": "l1", "rate_id": None, "name": "x", "description": "", "unit": "", "qty": 1, "unit_price": 10, "custom": False}],
                              "currency": "USD", "tax_rate": 0, "valid_until": (date.today() + timedelta(days=5)).isoformat(), "terms": "",
                              "reminders_on": False, "reminders_sent": [], "token": tok, "sent_at": datetime.now(timezone.utc).isoformat(),
                              "created_at": datetime.now(timezone.utc).isoformat()})
        CREATED["quotes"].append(qid)
        return qid, tok

    def test_decline(self, ns):
        qid, tok = self._sent_quote(ns, "delivered+qd@resend.dev")
        r = requests.post(f"{BASE_URL}/api/public/quotes/{tok}/decline", json={"reason": "Too expensive"})
        assert r.status_code == 200 and r.json()["status"] == "Declined"
        assert db.quotes.find_one({"_id": qid})["declined"]["reason"] == "Too expensive"

    def test_expired(self, ns):
        qid, tok = self._sent_quote(ns, "delivered+qe@resend.dev")
        db.quotes.update_one({"_id": qid}, {"$set": {"valid_until": "2025-01-01"}})
        r = requests.get(f"{BASE_URL}/api/public/quotes/{tok}")
        assert r.json()["status"] == "Expired"
        assert r.json()["expired_message"] == "This quote has expired. Contact Northside Dental for an updated quote."
        assert requests.post(f"{BASE_URL}/api/public/quotes/{tok}/accept", json={"name": "Dee Dee"}).status_code == 409

    def test_draft_token_not_public(self, ns):
        q = db.quotes.find_one({"status": "Draft"})
        if q:
            assert requests.get(f"{BASE_URL}/api/public/quotes/{q['token']}").status_code == 404


# ---------- Invoice chaser ----------
class TestChaser:
    def test_dashboard(self, ns):
        r = ns.get(f"{BASE_URL}/api/portal/chaser/dashboard")
        assert r.status_code == 200, r.text
        print("DASH", r.json())
        assert len(ns.get(f"{BASE_URL}/api/portal/chaser").json()) >= 4

    def test_add_and_status(self, ns):
        due = (date.today() + timedelta(days=3)).isoformat()
        body = {"customer_name": "TEST Ann", "customer_email": "delivered+inv@resend.dev", "invoice_number": f"TEST-{RUN}-1", "amount": 120.555,
                "issue_date": date.today().isoformat(), "due_date": due}
        r = ns.post(f"{BASE_URL}/api/portal/chaser", json=body)
        assert r.status_code == 201, r.text
        inv = r.json()
        CREATED["invoices"].append(inv["id"])
        assert inv["status"] == "Not due" and inv["amount"] == 120.56 and len(inv["steps"]) == 5
        assert ns.post(f"{BASE_URL}/api/portal/chaser", json=body).status_code == 409
        bad = {**body, "invoice_number": f"TEST-{RUN}-x", "customer_email": "nope"}
        assert ns.post(f"{BASE_URL}/api/portal/chaser", json=bad).status_code == 422
        p = ns.post(f"{BASE_URL}/api/portal/chaser/{inv['id']}/status", json={"action": "pause"}).json()
        assert p["status"] == "Paused" and all(s["status"] in ("Stopped", "Sent", "Skipped") for s in p["steps"])
        p = ns.post(f"{BASE_URL}/api/portal/chaser/{inv['id']}/status", json={"action": "resume"}).json()
        assert p["status"] == "Not due" and any(s["status"] == "Scheduled" for s in p["steps"])
        p = ns.post(f"{BASE_URL}/api/portal/chaser/{inv['id']}/status", json={"action": "dispute"}).json()
        assert p["status"] == "Disputed"
        ns.post(f"{BASE_URL}/api/portal/chaser/{inv['id']}/status", json={"action": "reopen"})
        # claim paid via public token
        tok = db.chase_invoices.find_one({"_id": inv["id"]})["claim_token"]
        g = requests.get(f"{BASE_URL}/api/public/invoices/{tok}")
        assert g.status_code == 200 and "noindex" in g.headers.get("x-robots-tag", "")
        c = requests.post(f"{BASE_URL}/api/public/invoices/{tok}/paid")
        assert c.status_code == 200, c.text
        got = ns.get(f"{BASE_URL}/api/portal/chaser/{inv['id']}").json()
        assert got["status"] == "Payment claimed" and not any(s["status"] in ("Scheduled", "Waiting") for s in got["steps"])
        p = ns.post(f"{BASE_URL}/api/portal/chaser/{inv['id']}/status", json={"action": "paid"}).json()
        assert p["status"] == "Paid"

    def test_import_csv(self, ns):
        csv = ("Customer,Email,Invoice #,Amount,Due Date\n"
               f"TEST Bo,delivered+bo@resend.dev,TEST-{RUN}-2,$1,200.00,2026-03-01\n"
               f"TEST Cy,delivered+cy@resend.dev,TEST-{RUN}-3,50,03/15/2026\n"
               f"TEST Di,not-an-email,TEST-{RUN}-4,50,2026-03-01\n"
               f"TEST Ed,delivered+ed@resend.dev,TEST-{RUN}-3,50,2026-03-01\n"
               f"TEST Fy,delivered+fy@resend.dev,TEST-{RUN}-5,50,31-31-2026\n")
        r = ns.post(f"{BASE_URL}/api/portal/chaser/import", json={"csv": csv})
        assert r.status_code == 200, r.text
        d = r.json()
        print("IMPORT", d)
        for i in db.chase_invoices.find({"invoice_number": {"$regex": f"^TEST-{RUN}"}}):
            if i["_id"] not in CREATED["invoices"]:
                CREATED["invoices"].append(i["_id"])
        reasons = {x["invoice_number"]: x["reason"] for x in d["reasons"]}
        assert f"TEST-{RUN}-4" in reasons and f"TEST-{RUN}-5" in reasons and reasons[f"TEST-{RUN}-5"] == "Invalid date"
        assert d["summary"] == f"Imported {d['imported']}, skipped {d['skipped']}"

    def test_import_csv_quoted_amount(self, ns):
        csv = ("Customer,Email,Invoice #,Amount,Due Date\n"
               f'TEST Go,delivered+go@resend.dev,TEST-{RUN}-6,"$1,200.00",2026-03-01\n')
        d = ns.post(f"{BASE_URL}/api/portal/chaser/import", json={"csv": csv}).json()
        for i in db.chase_invoices.find({"invoice_number": {"$regex": f"^TEST-{RUN}"}}):
            if i["_id"] not in CREATED["invoices"]:
                CREATED["invoices"].append(i["_id"])
        assert d["imported"] == 1
        assert db.chase_invoices.find_one({"invoice_number": f"TEST-{RUN}-6"})["amount"] == 1200.0

    def test_write_reminders_and_save(self, ns):
        orig = ns.get(f"{BASE_URL}/api/portal/chaser/settings").json()
        r = ns.post(f"{BASE_URL}/api/portal/chaser/settings/write", timeout=90)
        assert r.status_code == 200, r.text
        steps = r.json()["steps"]
        assert len(steps) == 5
        allt = " ".join(s["subject"] + " " + s["body"] for s in steps)
        assert "{invoice_number}" in allt or "{amount}" in allt
        assert not DASH.search(allt)
        assert not re.search(r"legal action|late fee|lawyer|collections agency|interest", allt, re.I)
        sv = ns.put(f"{BASE_URL}/api/portal/chaser/settings", json={"schedule": orig["schedule"], "steps": steps})
        assert sv.status_code == 200
        bad = ns.put(f"{BASE_URL}/api/portal/chaser/settings", json={"schedule": [5, 1], "steps": steps[:2]})
        assert bad.status_code == 422


# ---------- Onboarding docs ----------
class TestOnboarding:
    def test_generate_edit_send_submit(self, ns):
        r = ns.post(f"{BASE_URL}/api/portal/onboarding/generate", json={"service": "Invisalign clear aligner treatment for adults, about 12 months"}, timeout=120)
        assert r.status_code == 201, r.text
        t = r.json()
        CREATED["templates"].append(t["id"])
        p = t["pack"]
        assert p["welcome"] and p["timeline"] and p["checklist"] and p["faqs"] and len(t["form"]) >= 1
        txt = str(p)
        print("TO_CONFIRM", "[To confirm:" in txt, "DASH", bool(DASH.search(txt)))
        assert not DASH.search(txt)
        form = t["form"]
        form.append({"id": f"f{RUN}", "label": "Preferred day", "type": "single_choice", "required": True, "options": ["Mon", "Tue"], "help": ""})
        bad = ns.put(f"{BASE_URL}/api/portal/onboarding/templates/{t['id']}", json={"name": t["name"], "pack": p, "form": form[:-1] + [{**form[-1], "options": ["Mon"]}]})
        assert bad.status_code == 422, bad.text
        s = ns.put(f"{BASE_URL}/api/portal/onboarding/templates/{t['id']}", json={"name": t["name"], "pack": p, "form": form})
        assert s.status_code == 200, s.text
        form = s.json()["form"]
        pdf = ns.get(f"{BASE_URL}/api/portal/onboarding/templates/{t['id']}/pdf")
        assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF"
        # packs with unresolved blanks can't be sent; fill them first
        import json as _j, re as _re
        if "[to confirm:" in _j.dumps(p).lower():
            blocked = ns.post(f"{BASE_URL}/api/portal/onboarding/templates/{t['id']}/send", json={"name": "TEST Ola Park", "email": "delivered+onb@resend.dev"})
            assert blocked.status_code == 422 and "blank" in blocked.text
            p = _j.loads(_re.sub(r"\[To confirm:[^\]]*\]", "filled in", _j.dumps(p), flags=_re.I))
            assert ns.put(f"{BASE_URL}/api/portal/onboarding/templates/{t['id']}", json={"name": t["name"], "pack": p, "form": form}).status_code == 200
        sd = ns.post(f"{BASE_URL}/api/portal/onboarding/templates/{t['id']}/send", json={"name": "TEST Ola Park", "email": "delivered+onb@resend.dev", "reminders_on": False}, timeout=60)
        assert sd.status_code == 201, sd.text
        sid = sd.json()["id"]
        tok = db.onboarding_sends.find_one({"_id": sid})["token"]
        g = requests.get(f"{BASE_URL}/api/public/onboarding/{tok}")
        assert g.status_code == 200 and g.json()["status"] == "Opened" and "noindex" in g.headers.get("x-robots-tag", "")
        e = requests.post(f"{BASE_URL}/api/public/onboarding/{tok}/submit", json={"answers": {}})
        assert e.status_code == 422
        req = [f["id"] for f in form if f["required"]]
        assert set(req) <= set(e.json()["errors"].keys())
        sample = {"email": "ola@example.com", "phone": "555 123 4567", "date": "2026-05-01", "checkbox": True}
        ans = {}
        for f in form:
            if f["type"] in ("single_choice",):
                ans[f["id"]] = f["options"][0]
            elif f["type"] == "multiple_choice":
                ans[f["id"]] = f["options"][:1]
            else:
                ans[f["id"]] = sample.get(f["type"], "Some answer")
        ok = requests.post(f"{BASE_URL}/api/public/onboarding/{tok}/submit", json={"answers": ans})
        assert ok.status_code == 200, ok.text
        sends = {x["id"]: x for x in ns.get(f"{BASE_URL}/api/portal/onboarding/sends").json()}
        assert sends[sid]["status"] == "Completed" and sends[sid].get("answers")
        assert requests.post(f"{BASE_URL}/api/public/onboarding/{tok}/submit", json={"answers": ans}).status_code == 409
        notes = ns.get(f"{BASE_URL}/api/portal/notifications").json()
        assert any(n["kind"] == "onboarding_completed" and "TEST Ola Park" in n["text"] for n in notes)


# ---------- Gating ----------
class TestGating:
    @pytest.mark.parametrize("path", ["/api/portal/quotes", "/api/portal/quotes/rates", "/api/portal/chaser", "/api/portal/chaser/dashboard", "/api/portal/onboarding/templates"])
    def test_tom_402(self, tom, path):
        assert tom.get(f"{BASE_URL}{path}").status_code == 402

    def test_unauth_401(self):
        assert requests.get(f"{BASE_URL}/api/portal/quotes").status_code == 401

    def test_brightline_isolation(self, ns, admin):
        bl = db.users.find_one({"email": "sam@brightlinebikes.co"})
        slugs = ["quote-generator", "invoice-chaser", "client-onboarding-docs"]
        had = {s: (bl.get("tools") or {}).get(s, {}).get("status") for s in slugs}
        for s in slugs:
            if had[s] != "active":
                admin.post(f"{BASE_URL}/api/admin/clients/{bl['_id']}/tools/{s}/comp", json={"on": True})
        try:
            b = login("sam@brightlinebikes.co", "Brightline-Demo-2026")
            q = ns.get(f"{BASE_URL}/api/portal/quotes").json()[0]
            i = ns.get(f"{BASE_URL}/api/portal/chaser").json()[0]
            t = ns.get(f"{BASE_URL}/api/portal/onboarding/templates").json()[0]
            assert b.get(f"{BASE_URL}/api/portal/quotes/{q['id']}").status_code == 404
            assert b.get(f"{BASE_URL}/api/portal/quotes/{q['id']}/pdf").status_code == 404
            assert b.get(f"{BASE_URL}/api/portal/chaser/{i['id']}").status_code == 404
            assert b.post(f"{BASE_URL}/api/portal/chaser/{i['id']}/status", json={"action": "paid"}).status_code == 404
            assert b.get(f"{BASE_URL}/api/portal/onboarding/templates/{t['id']}/pdf").status_code == 404
            assert b.post(f"{BASE_URL}/api/portal/onboarding/templates/{t['id']}/send", json={"name": "x", "email": "delivered+x@resend.dev"}).status_code == 404
        finally:
            for s in slugs:
                if had[s] != "active":
                    admin.post(f"{BASE_URL}/api/admin/clients/{bl['_id']}/tools/{s}/comp", json={"on": False})


class TestTrialQuoteCap:
    def test_trial_quote_cap(self):
        email = f"delivered+TEST_b{RUN}@resend.dev"
        db.trial_claims.delete_many({})
        s = requests.Session()
        r = s.post(f"{BASE_URL}/api/auth/register", json={"name": "TEST B", "company": "TEST Co B", "email": email, "password": "Trial-Test-2026"})
        assert r.status_code == 201, r.text
        s.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
        tok = subprocess.check_output(["python", "/app/scripts/verify_token.py", email], text=True).strip()
        assert s.post(f"{BASE_URL}/api/auth/verify", json={"token": tok}).status_code == 200
        tools = s.get(f"{BASE_URL}/api/portal/trial").json()
        print("TRIAL", tools)
        uid = db.users.find_one({"email": email.lower()})["_id"]
        try:
            for n in range(3):
                d = s.post(f"{BASE_URL}/api/portal/quotes/draft", json={"customer": {"name": "A"}, "job": "Fix a leaking tap"}, timeout=90)
                assert d.status_code == 201, d.text
            d4 = s.post(f"{BASE_URL}/api/portal/quotes/draft", json={"customer": {"name": "A"}, "job": "Fix a leaking tap"}, timeout=90)
            assert d4.status_code == 402
            assert d4.json()["detail"] == "You've used your trial allowance for Quote Generator. Get started to keep going."
            assert s.get(f"{BASE_URL}/api/portal/chaser/dashboard").status_code == 200
            assert s.get(f"{BASE_URL}/api/portal/onboarding/templates").status_code == 200
        finally:
            db.quotes.delete_many({"client_id": uid})
