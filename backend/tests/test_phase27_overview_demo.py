# Phase 27 regression: Overview endpoint against the seeded demo accounts (read only)
import os
import time

import pytest
import requests
from dotenv import load_dotenv

load_dotenv("/app/frontend/.env")
B = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") + "/api"
DASHES = ("\u2014", "\u2013")


def login(email, pw):
    s = requests.Session()
    r = s.post(f"{B}/auth/login", json={"email": email, "password": pw})
    if r.status_code != 200:
        pytest.skip(f"login failed for {email}: {r.status_code}")
    s.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
    return s


@pytest.fixture(scope="module")
def demo():
    return login("overview.demo@fieldwork.test", "Overview-Demo-2026")


# Overview demo: counts, alerts, savings
def test_demo_overview_shape(demo):
    t0 = time.time()
    r = demo.get(f"{B}/portal/overview")
    assert r.status_code == 200 and time.time() - t0 < 2.0
    o = r.json()
    assert len(o["tools"]) == 11 and o["others"] == []
    assert o["running"] == 4 and o["needs_setup"] == 7
    assert [a["key"] for a in o["alerts"]] == ["invoice-replies"]
    assert o["alerts"][0]["path"] == "/portal/chaser"
    assert o["savings"]["hours"] == 2.3
    assert all(t["access"]["label"] == "Free access" for t in o["tools"])
    txt = str(o)
    assert not any(d in txt for d in DASHES)


def test_demo_card_paths(demo):
    by = {t["slug"]: t for t in demo.get(f"{B}/portal/overview").json()["tools"]}
    assert by["website-chatbot"]["path"] == "/portal/chatbot"
    assert by["lead-follow-up"]["path"] == "/portal/tools/follow-ups"
    assert by["appointment-reminders"]["setup_path"] == "/portal/appointments#appt-calendar"
    for t in by.values():
        if t["state"] == "Needs setup":
            assert t["next_step"]
        else:
            assert t["next_step"] is None


def test_demo_summary_tools_on(demo):
    assert demo.get(f"{B}/portal/summary").json()["tools_on"] == 11


# Halden demo: no tools, legacy data intact
def test_halden_no_tools():
    s = login("tom@haldenandsons.co", "Halden-Demo-2026")
    o = s.get(f"{B}/portal/overview").json()
    sm = s.get(f"{B}/portal/summary").json()
    assert o["tools"] == [] and len(o["others"]) == 11
    assert sm["tools_on"] == 0
    assert len(sm["projects"]) >= 1 and len(sm["automations"]) >= 1 and len(sm["monthly"]) >= 1


# Auth gates
def test_auth_gates():
    assert requests.get(f"{B}/portal/overview").status_code == 401
    a = login("admin@fieldwork.co", "Fieldwork-Admin-2026")
    assert a.get(f"{B}/portal/overview").status_code == 403
