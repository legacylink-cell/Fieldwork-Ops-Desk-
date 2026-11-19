# Live widget turns for the Northside bot: clean replies (no JSON/fences/Correction), no contradiction, no dashes, counted flag + attempts stored.
import os, re, sys, time, uuid
import pytest, requests
sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv
load_dotenv("/app/backend/.env")
from pymongo import MongoClient
from bson import ObjectId

BASE_URL = os.environ["REACT_APP_BACKEND_URL"].rstrip("/")
BOT = "bot_KORfz9Qwe9HQdw"
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
DENY = re.compile(r"not sure|don't have|do not have|can't see|isn't listed|not listed|won't guess", re.I)
QUESTIONS = ["What are your opening hours?", "How much is a hygiene clean?", "Do you offer dog grooming or pet dentistry?",
             "Who are you?", "I'd like to book an appointment for next week."]


@pytest.fixture(scope="module", autouse=True)
def cleanup():
    yield
    ids = [c["_id"] for c in db.conversations.find({"visitor_id": {"$regex": "^tscheck"}}, {"_id": 1})]
    db.conversations.delete_many({"_id": {"$in": ids}})
    db.bot_leads.delete_many({"conversation_id": {"$in": [str(i) for i in ids]}})


@pytest.mark.parametrize("q", QUESTIONS)
def test_widget_turn_clean(q):
    vid = f"tscheck-{uuid.uuid4().hex[:8]}"
    r = requests.post(f"{BASE_URL}/api/widget/{BOT}/chat", json={"message": q, "visitor_id": vid}, headers={"Origin": BASE_URL}, timeout=90)
    assert r.status_code == 200, r.text
    reply = r.json()["reply"]
    print(f"\nQ: {q}\nA: {reply}")
    assert "{" not in reply and "```" not in reply and "correction" not in reply.lower()
    assert "\u2014" not in reply and "\u2013" not in reply
    assert not (DENY.search(reply) and re.search(r"\$\s?\d", reply)), "self contradiction"
    c = db.conversations.find_one({"_id": ObjectId(r.json()["conversation_id"])})
    assert c["visitor_id"] == vid
    bot_msg = c["messages"][-1]
    assert bot_msg["role"] == "bot" and bot_msg["attempts"] in (1, 2)
    assert c["counted"] is (not bot_msg.get("fallback", False))
    print("counted", c["counted"], "attempts", bot_msg["attempts"], "fallback", bot_msg.get("fallback"))


def test_second_turn_same_conversation_keeps_single_count():
    vid = f"tscheck-{uuid.uuid4().hex[:8]}"
    h = {"Origin": BASE_URL}
    r1 = requests.post(f"{BASE_URL}/api/widget/{BOT}/chat", json={"message": "Are you open Saturday?", "visitor_id": vid}, headers=h, timeout=90)
    cid = r1.json()["conversation_id"]
    r2 = requests.post(f"{BASE_URL}/api/widget/{BOT}/chat", json={"message": "And what is the phone number?", "visitor_id": vid, "conversation_id": cid}, headers=h, timeout=90)
    assert r2.status_code == 200 and r2.json()["conversation_id"] == cid
    print("\nA2:", r2.json()["reply"])
    assert db.conversations.count_documents({"visitor_id": vid}) == 1
    c = db.conversations.find_one({"_id": ObjectId(cid)})
    assert len(c["messages"]) == 4 and c["counted"] is True


def test_disallowed_origin_rejected():
    r = requests.post(f"{BASE_URL}/api/widget/{BOT}/chat", json={"message": "hi", "visitor_id": "tscheck-x"}, headers={"Origin": "https://evil.example"}, timeout=30)
    assert r.status_code == 403
