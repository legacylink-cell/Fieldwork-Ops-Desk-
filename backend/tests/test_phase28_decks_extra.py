# Phase 28 extra: validation, 404s, single-tool warning, PPTX text scan, example share links intact. Run with -n 0.
import io
import os
import re

import pytest
import requests
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv("/app/backend/.env")
load_dotenv("/app/frontend/.env")
B = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") + "/api"
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
MADE = []


@pytest.fixture(scope="module")
def admin():
    s = requests.Session()
    r = s.post(f"{B}/auth/login", json={"email": "admin@fieldwork.co", "password": "Fieldwork-Admin-2026"})
    assert r.status_code == 200
    s.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
    yield s
    for did in MADE:
        s.delete(f"{B}/admin/decks/{did}")
    db.trash.delete_many({"coll": "pitch_decks", "doc._id": {"$in": MADE}})


def base(**over):
    b = {"contact_name": "", "company": "TEST_P28X", "industry": "Home services", "team_size": 3, "hourly_cost": 38,
         "tools": [{"slug": "invoice-chaser", "tasks": 20, "minutes": 6, "share": 70}]}
    b.update(over)
    return b


def test_single_support_triage_below_fee(admin):
    p = admin.post(f"{B}/admin/decks/preview", json=base(hourly_cost=10, tools=[{"slug": "support-triage", "tasks": 5, "minutes": 2, "share": 20}])).json()
    assert p["ok"] is False and p["breakeven_month"] is None and p["warning"]
    assert p["payback_months"] is None and p["waiting_month"] == 0
    assert "Support" in p["warning"] or "support" in p["warning"].lower()
    assert "\u2014" not in p["warning"] and "\u2013" not in p["warning"]


def test_two_tools_no_discount_three_tools_discount(admin):
    meta = admin.get(f"{B}/admin/decks/meta").json()
    pre = meta["presets"]["Home services"]
    two = admin.post(f"{B}/admin/decks/preview", json=base(tools=[{"slug": s, **pre[s]} for s in ("invoice-chaser", "lead-follow-up")])).json()
    assert two["discounted"] is False and two["monthly"] == two["full_monthly"]
    three = admin.post(f"{B}/admin/decks/preview", json=base(tools=[{"slug": s, **pre[s]} for s in ("invoice-chaser", "lead-follow-up", "appointment-reminders")])).json()
    assert three["discounted"] is True and three["percent"] == 15
    assert abs(three["net_12"] - (three["savings_month"] * 12 - three["setup"] - three["monthly"] * 12)) < 1e-6


@pytest.mark.parametrize("over", [
    {"company": ""},
    {"tools": []},
    {"tools": [{"slug": "nope", "tasks": 1, "minutes": 1, "share": 10}]},
    {"tools": [{"slug": "invoice-chaser", "tasks": 1, "minutes": 1, "share": 10}] * 2},
    {"tools": [{"slug": "invoice-chaser", "tasks": 1, "minutes": 1, "share": 101}]},
    {"hourly_cost": 1},
    {"industry": "Space"},
])
def test_validation_422(admin, over):
    assert admin.post(f"{B}/admin/decks/preview", json=base(**over)).status_code == 422


def test_404s(admin):
    assert admin.get(f"{B}/admin/decks/doesnotexist").status_code == 404
    assert admin.post(f"{B}/admin/decks/doesnotexist/share").status_code == 404
    assert admin.delete(f"{B}/admin/decks/doesnotexist").status_code == 404


def test_generate_pptx_text_and_unknown_ext(admin):
    from pptx import Presentation
    d = admin.post(f"{B}/admin/decks", json=base(company="TEST_P28X Colour Co")).json()
    MADE.append(d["id"])
    assert admin.get(f"{B}/admin/decks/{d['id']}/file/docx").status_code == 404
    prs = Presentation(io.BytesIO(admin.get(f"{B}/admin/decks/{d['id']}/file/pptx").content))
    text = "\n".join(sh.text_frame.text for s in prs.slides for sh in s.shapes if sh.has_text_frame)
    assert "\u2014" not in text and "\u2013" not in text
    assert "Your results will vary" in text
    # share link for a fresh deck, then unknown ext through public link
    tok = admin.post(f"{B}/admin/decks/{d['id']}/share").json()["share"]["token"]
    assert requests.get(f"{B}/decks/s/{tok}/exe").status_code == 404
    admin.delete(f"{B}/admin/decks/{d['id']}/share")


def test_example_share_links_still_live(admin):
    ex = [d for d in admin.get(f"{B}/admin/decks").json() if d["example"]]
    assert {d["example"] for d in ex} == {"landscaping", "dental"}
    for d in ex:
        if d["share"]["active"]:
            r = requests.get(f"{B}/decks/s/{d['share']['token']}/pdf")
            assert r.status_code == 200 and r.content[:4] == b"%PDF"
