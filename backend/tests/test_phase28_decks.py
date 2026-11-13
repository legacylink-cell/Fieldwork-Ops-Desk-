# Phase 28: admin pitch decks. One test per journey. Run serially in its own process.
import io
import os
import re
import sys

import pytest
import requests
from dotenv import load_dotenv
from pymongo import MongoClient

sys.path.insert(0, "/app/backend")
load_dotenv("/app/backend/.env")
load_dotenv("/app/frontend/.env")
B = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") + "/api"
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
MADE = []


def session(email, pw):
    s = requests.Session()
    r = s.post(f"{B}/auth/login", json={"email": email, "password": pw})
    assert r.status_code == 200, r.text
    s.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
    return s


@pytest.fixture(scope="module")
def admin():
    s = session("admin@fieldwork.co", "Fieldwork-Admin-2026")
    yield s
    db.pitch_decks.delete_many({"_id": {"$in": MADE}})
    db.trash.delete_many({"coll": "pitch_decks", "doc._id": {"$in": MADE}})


def landscaper(admin, **over):
    meta = admin.get(f"{B}/admin/decks/meta").json()
    pre = meta["presets"]["Home services"]
    body = {"contact_name": "Test owner", "company": "P28 Test Landscaping", "industry": "Home services", "team_size": 6, "hourly_cost": 38,
            "tools": [{"slug": s, **pre[s]} for s in ("invoice-chaser", "appointment-reminders", "lead-follow-up")]}
    body.update(over)
    return meta, body


def test_jrn350_preview_matches_roi_formulas_and_pricing(admin):
    meta, body = landscaper(admin)
    p = admin.post(f"{B}/admin/decks/preview", json=body).json()
    prices = {t["slug"]: t for t in meta["tools"]}
    hours = sum(t["tasks"] * t["minutes"] * t["share"] / 100 / 60 for t in body["tools"])
    assert abs(p["hours_week"] - hours) < 1e-9
    assert abs(p["savings_month"] - hours * 52 * 38 / 12) < 1e-6
    assert p["dfy_setup"] == sum(prices[t["slug"]]["setup"] for t in body["tools"]) and p["setup"] == 0 and p["setup_mode"] == "client"
    full = sum(prices[t["slug"]]["monthly"] for t in body["tools"])
    assert p["discounted"] and p["full_monthly"] == full
    assert p["monthly"] == round(full * (100 - meta["bundle"]["percent"])) / 100
    pub = requests.get(f"{B}/tools/catalog").json()
    pub = {t["slug"]: t for t in (pub if isinstance(pub, list) else pub.get("tools", []))}
    for t in body["tools"]:
        pt = pub[t["slug"]]
        assert pt.get("setup", pt.get("setup_price")) == prices[t["slug"]]["setup"]
        assert pt.get("monthly", pt.get("monthly_price")) == prices[t["slug"]]["monthly"]
    rules = requests.get(f"{B}/tools/pricing-rules").json()
    assert rules["bundle_percent"] == meta["bundle"]["percent"] and rules["bundle_min"] == meta["bundle"]["min"]
    m = 1
    while p["savings_month"] * m < p["setup"] + p["monthly"] * m:
        m += 1
    assert p["breakeven_month"] == m and p["ok"] and p["warning"] is None


def test_jrn351_generate_download_and_payback_slide(admin):
    import pymupdf
    global BY_SLUG_SETUP
    BY_SLUG_SETUP = next(t for t in admin.get(f"{B}/admin/decks/meta").json()["tools"] if t["slug"] == "invoice-chaser")["setup"]
    _, body = landscaper(admin)
    d = admin.post(f"{B}/admin/decks", json=body).json()
    MADE.append(d["id"])
    assert 11 <= d["slides"] <= 14
    pdf = admin.get(f"{B}/admin/decks/{d['id']}/file/pdf")
    pptx = admin.get(f"{B}/admin/decks/{d['id']}/file/pptx")
    assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF"
    assert pptx.status_code == 200 and pptx.content[:2] == b"PK"
    doc = pymupdf.open(stream=pdf.content, filetype="pdf")
    assert len(doc) == d["slides"]
    text = "\n".join(pg.get_text() for pg in doc)
    assert f"Paid for itself in month {d['numbers']['breakeven_month']}" in text
    assert "Free" in text and f"${BY_SLUG_SETUP:,}" in text
    assert any(d["id"] == x["id"] for x in admin.get(f"{B}/admin/decks").json())


def test_jrn352_pptx_is_editable_with_safe_fonts(admin):
    from pptx import Presentation
    d = next(x for x in admin.get(f"{B}/admin/decks").json() if x["id"] in MADE)
    prs = Presentation(io.BytesIO(admin.get(f"{B}/admin/decks/{d['id']}/file/pptx").content))
    charts = [sh for s in prs.slides for sh in s.shapes if sh.has_chart]
    assert len(charts) == 2 and charts[0].chart.plots[0].categories[0] == "M1"
    fonts = {r.font.name for s in prs.slides for sh in s.shapes if sh.has_text_frame for p in sh.text_frame.paragraphs for r in p.runs}
    assert fonts <= {"Georgia", "Arial"}
    assert any("Paid for itself" in sh.text_frame.text for s in prs.slides for sh in s.shapes if sh.has_text_frame)


def test_jrn353_savings_below_fee_warns_and_claims_no_payback(admin):
    import pymupdf
    _, body = landscaper(admin, hourly_cost=10, tools=[{"slug": "support-triage", "tasks": 5, "minutes": 2, "share": 20},
                                                       {"slug": "crm-data-entry", "tasks": 3, "minutes": 2, "share": 20}])
    p = admin.post(f"{B}/admin/decks/preview", json=body).json()
    assert not p["ok"] and p["breakeven_month"] is None and p["warning"] and p["suggest_remove"]
    d = admin.post(f"{B}/admin/decks", json=body).json()
    MADE.append(d["id"])
    text = "\n".join(pg.get_text() for pg in pymupdf.open(stream=admin.get(f"{B}/admin/decks/{d['id']}/file/pdf").content, filetype="pdf"))
    assert "Paid for itself" not in text and "Pays for itself" not in text and "Every $1" not in text
    assert "We won't claim a payback here" in text


def test_jrn354_share_link_works_without_sign_in_and_revokes(admin):
    did = MADE[0]
    d = admin.post(f"{B}/admin/decks/{did}/share").json()
    tok = d["share"]["token"]
    assert d["share"]["active"] and len(tok) >= 24
    r = requests.get(f"{B}/decks/s/{tok}/pdf")
    assert r.status_code == 200 and r.content[:4] == b"%PDF" and "inline" in r.headers["content-disposition"]
    assert requests.get(f"{B}/decks/s/{tok}/pptx").status_code == 200
    assert not admin.delete(f"{B}/admin/decks/{did}/share").json()["share"]["active"]
    assert requests.get(f"{B}/decks/s/{tok}/pdf").status_code == 404
    assert requests.get(f"{B}/decks/s/not-a-real-token/pdf").status_code == 404


def test_jrn355_two_general_decks_exist_and_download(admin):
    ex = admin.post(f"{B}/admin/decks/examples").json()
    assert {e["example"] for e in ex} == {"landscaping", "dental"}
    assert {e["industry"] for e in ex} == {"Home services", "Clinics and studios"}
    for e in ex:
        assert e["numbers"]["ok"] and e["numbers"]["breakeven_month"]
        assert admin.get(f"{B}/admin/decks/{e['id']}/file/pdf").content[:4] == b"%PDF"
    again = admin.post(f"{B}/admin/decks/examples").json()
    assert [e["id"] for e in again] == [e["id"] for e in ex]


def test_jrn356_client_and_anonymous_are_blocked():
    c = session("tom@haldenandsons.co", "Halden-Demo-2026")
    assert c.get(f"{B}/admin/decks").status_code == 403
    assert c.post(f"{B}/admin/decks/examples").status_code == 403
    assert requests.get(f"{B}/admin/decks").status_code == 401


def test_jrn357_text_scan_dashes_spelling_claims(admin):
    import pymupdf
    bad_uk = re.compile(r"\b(colour|organis|optimis|analys(e|ing)|centre|behaviour|favour|cancelled|licence|catalogue)\w*", re.I)
    claims = re.compile(r"testimonial|our clients say|trusted by|guarantee|\d+% of (businesses|clients)|emergent", re.I)
    for did in MADE + [e["id"] for e in admin.post(f"{B}/admin/decks/examples").json()]:
        text = "\n".join(pg.get_text() for pg in pymupdf.open(stream=admin.get(f"{B}/admin/decks/{did}/file/pdf").content, filetype="pdf"))
        assert "\u2014" not in text and "\u2013" not in text
        assert not bad_uk.search(text), bad_uk.search(text)
        assert not claims.search(text), claims.search(text)
        assert "Your results will vary" in text


def test_delete_moves_to_trash(admin):
    did = MADE[-1]
    assert "30-day trash" in admin.delete(f"{B}/admin/decks/{did}").json()["message"]
    assert admin.get(f"{B}/admin/decks/{did}").status_code == 404
    assert db.trash.find_one({"coll": "pitch_decks", "doc._id": did})


def test_share_page_api_filenames_and_download_param(admin):
    from decks import filename
    assert filename("Example Landscaping Co.", "pdf") == "Fieldwork-proposal-Example-Landscaping-Co.pdf"
    assert filename("Café & Sons, LLC.", "pptx") == "Fieldwork-proposal-Caf-and-Sons-LLC.pptx"
    _, body = landscaper(admin, company="Smith & Co.")
    d = admin.post(f"{B}/admin/decks", json=body).json()
    MADE.append(d["id"])
    assert d["files"]["pdf"] == "Fieldwork-proposal-Smith-and-Co.pdf"
    tok = admin.post(f"{B}/admin/decks/{d['id']}/share").json()["share"]["token"]
    info = requests.get(f"{B}/decks/s/{tok}").json()
    assert info["company"] == "Smith & Co." and info["slides"] == d["slides"] and info["files"]["pptx"]["name"].endswith(".pptx")
    for ext, kind in (("pdf", "inline"), ("pdf?download=1", "attachment"), ("pptx", "attachment"), ("pptx?download=1", "attachment")):
        r = requests.get(f"{B}/decks/s/{tok}/{ext}")
        cd = r.headers["content-disposition"]
        assert r.status_code == 200 and cd.startswith(kind) and "filename*=UTF-8''" in cd and ".." not in cd
        assert int(r.headers["content-length"]) == len(r.content)
    png = requests.get(f"{B}/decks/s/{tok}/preview.png")
    assert png.status_code == 200 and png.content[:8] == b"\x89PNG\r\n\x1a\n"
    admin.delete(f"{B}/admin/decks/{d['id']}/share")
    assert requests.get(f"{B}/decks/s/{tok}").status_code == 404
    assert requests.get(f"{B}/decks/s/{tok}/preview.png").status_code == 404
