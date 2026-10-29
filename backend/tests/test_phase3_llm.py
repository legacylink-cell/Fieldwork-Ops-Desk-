# Phase 3 LLM flows: preview per model (latency), persona, unknown question, widget lead capture, crawl, demo
import os
import json
import time
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
API = f"{BASE_URL}/api"
ORIGIN = BASE_URL


def login(email, pw):
    s = requests.Session()
    r = s.post(f"{API}/auth/login", json={"email": email, "password": pw})
    assert r.status_code == 200
    return s


@pytest.fixture(scope="module")
def maya():
    return login("maya@northsidedental.co", "Northside-Demo-2026")


def set_model(s, model):
    b = s.get(f"{API}/portal/chatbot").json()["bot"]
    r = s.put(f"{API}/portal/chatbot/settings", json={"name": b["name"], "greeting": b["greeting"], "accent": b["accent"], "tone": b["tone"], "model": model})
    assert r.status_code == 200 and r.json()["bot"]["model"] == model


@pytest.mark.parametrize("model", ["GPT 5.5", "Gemini 3.1 Pro", "Claude Sonnet 5.5"])
def test_preview_models(maya, model):
    set_model(maya, model)
    t0 = time.time()
    r = maya.post(f"{API}/portal/chatbot/preview", json={"message": "Do you take walk-ins?"}, timeout=60)
    dt = time.time() - t0
    print(f"\n{model}: {dt:.1f}s server={r.json().get('seconds')} -> {r.json().get('reply')}")
    assert r.status_code == 200
    assert r.json()["model"] == model
    assert "11" in r.json()["reply"] or "emergency" in r.json()["reply"].lower()
    assert dt < 10, f"latency {dt:.1f}s"


def test_unknown_question(maya):
    r = maya.post(f"{API}/portal/chatbot/preview", json={"message": "What's your CEO's birthday?"}, timeout=60)
    reply = r.json()["reply"]
    print("\nunknown:", reply)
    assert "sure" in reply.lower() or "don't" in reply.lower() or "not" in reply.lower()


def test_who_are_you_widget_and_lead(maya):
    pid = maya.get(f"{API}/portal/chatbot").json()["bot"]["public_id"]
    h = {"Origin": ORIGIN, "Content-Type": "text/plain"}
    vid = f"t-{int(time.time())}"
    r = requests.post(f"{API}/widget/{pid}/chat", data=json.dumps({"message": "Who are you?", "visitor_id": vid}), headers=h, timeout=60)
    assert r.status_code == 200, r.text
    reply, cid = r.json()["reply"], r.json()["conversation_id"]
    print("\nwho:", reply)
    assert "Robin" in reply and "Northside Dental" in reply
    assert "language model" not in reply.lower() and " ai " not in f" {reply.lower()} "
    r = requests.post(f"{API}/widget/{pid}/chat", data=json.dumps({"message": "I'd like to book a visit", "visitor_id": vid, "conversation_id": cid}), headers=h, timeout=60)
    print("book:", r.json()["reply"])
    email = f"test_lead_{vid}@example.com"
    r = requests.post(f"{API}/widget/{pid}/chat", data=json.dumps({"message": f"I'm Jane Tester, {email}", "visitor_id": vid, "conversation_id": cid}), headers=h, timeout=60)
    print("lead:", r.json()["reply"])
    leads = maya.get(f"{API}/portal/chatbot/stats").json()["leads"]
    assert email in [l["email"] for l in leads]
    conv = maya.get(f"{API}/portal/chatbot/conversations/{cid}").json()
    assert len(conv["messages"]) == 6


def test_crawl_real_site(maya):
    r = maya.post(f"{API}/portal/chatbot/crawl", json={"url": "https://example.com"}, timeout=90)
    print("\ncrawl:", r.status_code, r.json().get("message"))
    assert r.status_code == 200 and r.json()["bot"]["pages_read"] >= 1
