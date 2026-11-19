# Chatbot hardening: robust JSON, no leaked format text, contradiction check, crawl priority, usage counting. Unit level plus one live widget turn.
import asyncio
import os
import sys

import pytest

sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv  # noqa: E402
load_dotenv("/app/backend/.env")
import chatbot  # noqa: E402
from llm_json import first_json, leaked  # noqa: E402

MO_RAW = ('{"reply": "Our newest featured project is The Vault Barber Co.", "lead": null} ```\n\nCorrection: here is the reply in the required format only.\n\n'
          '{"reply": "I\'m not sure which project was the latest.", "lead": null}')
FENCED = '```json\n{"reply": "Hi, we are open 9 to 5.", "lead": null}\n```'


def test_first_json_takes_only_the_first_object():
    assert first_json(MO_RAW)["reply"] == "Our newest featured project is The Vault Barber Co."
    assert first_json(FENCED)["reply"] == "Hi, we are open 9 to 5."
    assert first_json("no json here") is None
    assert first_json('{"reply": "a {curly} word", "lead": null}')["reply"] == "a {curly} word"


def test_check_rejects_leaks_in_reply():
    for bad in ('{"reply": "Sure. {\\"reply\\": \\"x\\"}", "lead": null}', '{"reply": "Here you go ```", "lead": null}',
                '{"reply": "Correction: here is the reply in the required format only.", "lead": null}', 'Sure! {"reply": broken'):
        assert chatbot._check(bad, [])[2] == "format", bad
    assert chatbot._check("We are open 9 to 5.", []) == ("We are open 9 to 5.", None, None)
    assert chatbot._check(MO_RAW, [])[0] == "Our newest featured project is The Vault Barber Co."
    assert leaked("Thanks, see you Friday.") is False


def test_contradiction_detected_and_resolved():
    bad = ("I don't have Mo Studio's website pricing in front of me, so I won't guess. Projects are fixed price. Custom wedding websites start from $499. "
           "Email design@mozeid.com for a quote.")
    assert chatbot.contradicts(bad)
    kept = chatbot.resolve_contradiction(bad, "Custom wedding websites start from $499")
    assert kept and "$499" in kept and not chatbot.DENY.search(kept)
    dropped = chatbot.resolve_contradiction(bad, "no prices here")
    assert dropped and "$" not in dropped
    assert not chatbot.contradicts("Business websites start at $2,500. See https://mozeid.com/pricing")
    assert not chatbot.contradicts("Saturday slots are not available, but a hygiene clean is $85.")
    assert not chatbot.contradicts("I'm not sure about implants. Cleanings start at $85.")
    assert not leaked("We accept files in JSON object format.")


LOOP = asyncio.new_event_loop()


def run(coro):
    return LOOP.run_until_complete(coro)


def test_answer_uses_one_attempt_never_joins(monkeypatch):
    calls = []

    async def fake(model, system, prompt, timeout):
        calls.append(prompt)
        return MO_RAW if len(calls) == 1 else '{"reply": "Second attempt", "lead": null}'
    monkeypatch.setattr(chatbot, "_ask", fake)
    out = run(chatbot.answer("Claude Sonnet 5.5", "s", "p", "", company="Mo Studio", contact="design@mozeid.com"))
    assert out["reply"] == "Our newest featured project is The Vault Barber Co." and out["attempts"] == 1 and not out["fallback"]


def test_answer_retries_once_then_safe_fallback(monkeypatch):
    calls = []

    async def fake(model, system, prompt, timeout):
        calls.append(prompt)
        return 'Sure! ```{"reply": broken'
    monkeypatch.setattr(chatbot, "_ask", fake)
    out = run(chatbot.answer("Claude Sonnet 5.5", "s", "p", "", company="Mo Studio", contact="design@mozeid.com"))
    assert len(calls) == 2 and out["fallback"] and out["reply"] == "Sorry, I couldn't answer that just now. You can reach Mo Studio at design@mozeid.com."
    assert "{" not in out["reply"] and "```" not in out["reply"]

    calls.clear()

    async def fixed(model, system, prompt, timeout):
        calls.append(prompt)
        return "garbage {broken" if len(calls) == 1 else '{"reply": "Fixed reply", "lead": null}'
    monkeypatch.setattr(chatbot, "_ask", fixed)
    out = run(chatbot.answer("Claude Sonnet 5.5", "s", "p", ""))
    assert out["reply"] == "Fixed reply" and out["attempts"] == 2 and not out["fallback"]


def test_voiced_json_never_joins_attempts(monkeypatch):
    import tools
    calls = []

    async def fake(model, system, prompt, timeout=40):
        calls.append(prompt)
        return '{"draft": "Hello there"} ```\nCorrection: {"draft": "Other"}'
    monkeypatch.setattr(tools, "llm", fake)
    out = run(tools.voiced_json({"_id": "x", "email": "a@b.co"}, "sys", "prompt"))
    assert out == {"draft": "Hello there"} and len(calls) == 1


def test_crawl_ranks_key_pages_first():
    assert chatbot._rank("https://x.com/pricing", 1) < chatbot._rank("https://x.com/careers", 1)
    assert chatbot._rank("https://x.com/work/acme", 2) < chatbot._rank("https://x.com/careers", 1)
    pages = [chatbot.Page(url="https://x.com", title="Home", text="a" * 50), chatbot.Page(url="https://x.com/pricing", title="Pricing", text="Websites from $2,500")]
    assert 1 in chatbot.intent_pages(pages, "how much do you charge for a website?")
    assert "Websites from $2,500" in chatbot.select_knowledge(pages, "how much do you charge for a website?")


def test_uncounted_conversations_are_excluded_from_usage():
    from pymongo import MongoClient
    from billing import chats_used
    db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
    uid = "user_tscheckchat"
    from datetime import datetime, timezone
    from core import current_month
    now, month = datetime.now(timezone.utc).isoformat(), current_month()
    db.users.insert_one({"_id": uid, "email": "tscheck-chat@capture.fieldwork.test", "is_test": True, "created_env": "preview",
                         "tools": {"website-chatbot": {"status": "active", "source": "comp", "updated_at": now}}})
    try:
        base = run(chats_used(uid))
        db.conversations.insert_many([{"client_id": uid, "created_at": now, "month": month, "counted": False, "messages": []},
                                      {"client_id": uid, "created_at": now, "month": month, "counted": True, "messages": []},
                                      {"client_id": uid, "created_at": now, "month": month, "messages": []}])
        assert run(chats_used(uid)) == base + 2
    finally:
        db.conversations.delete_many({"client_id": uid})
        db.users.delete_one({"_id": uid})
