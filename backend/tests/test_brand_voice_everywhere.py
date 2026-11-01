# Brand voice applies everywhere: avoid-list retry/scrub in each writer, quote numbers untouched, chatbot tone default. LLM calls are mocked.
import asyncio
import json
import os
import sys

sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv  # noqa: E402

load_dotenv("/app/backend/.env")
import pytest  # noqa: E402
from motor.motor_asyncio import AsyncIOMotorClient  # noqa: E402

import appointments  # noqa: E402
import chatbot  # noqa: E402
import invoices  # noqa: E402
import onboarding  # noqa: E402
import quotes  # noqa: E402
import tools  # noqa: E402
import triage  # noqa: E402

LOOP = asyncio.new_event_loop()
DBN = os.environ["DB_NAME"] + "_voicetest"
DOC = {"_id": "tscheck-voice", "email": "voice@x.test", "name": "Maya Lopez", "company": "Northside Dental",
       "brand_voice": {"description": "Family dentist in Austin.", "tone": "Warm", "signoff": "", "avoid": ["cheap", "no worries"]},
       "business_profile": {"business_name": "Northside Dental", "currency": "USD", "payment_terms": "Due in 14 days"}}


def run(c):
    return LOOP.run_until_complete(c)


@pytest.fixture(autouse=True)
def scratch_db():
    asyncio.set_event_loop(LOOP)
    db = AsyncIOMotorClient(os.environ["MONGO_URL"])[DBN]
    for m in (triage, invoices, appointments, chatbot, quotes, onboarding, tools):
        m.db = db
    yield db
    run(db.client.drop_database(DBN))


class FakeLLM:
    """Returns the queued answers in order and records every prompt."""
    def __init__(self, answers):
        self.answers, self.prompts = list(answers), []

    async def __call__(self, model, system, prompt, timeout=40):
        self.prompts.append((system, prompt))
        return self.answers.pop(0)


def use(monkeypatch, answers):
    f = FakeLLM(answers)
    monkeypatch.setattr(tools, "llm", f)
    return f


def test_voice_brief_and_signoff_fallbacks():
    b = tools.voice_brief(DOC, "Northside Dental")
    assert '"cheap"' in b and "warm, kind and personal" in b and "Sign off as: Northside Dental" in b
    assert tools.signoff_of(DOC) == "Maya"
    assert tools.signoff_of({**DOC, "name": ""}) == "The Northside Dental team"
    assert tools.signoff_of({**DOC, "brand_voice": {**DOC["brand_voice"], "signoff": "Dr. Maya"}}, "Northside Dental") == "Dr. Maya"


def test_triage_retries_then_clean(monkeypatch):
    bad = json.dumps({"category": "Question", "priority": "Normal", "summary": "Asks about whitening", "draft": "Hi, our cheap whitening is great."})
    good = json.dumps({"category": "Question", "priority": "Normal", "summary": "Asks about whitening", "draft": "Hi, whitening is available. Maya"})
    f = use(monkeypatch, [bad, good])
    out = run(triage.classify(DOC, {"subject": "Whitening?", "body": "Do you do whitening?", "from_name": "Ann", "from_email": "ann@x.test"}))
    assert len(f.prompts) == 2 and "banned words: cheap" in f.prompts[1][1]
    assert "cheap" not in out["draft"].lower() and "Brand voice" in f.prompts[0][0]


def test_scrub_after_failed_retry(monkeypatch):
    bad = json.dumps({"subject": "See you {date}", "body": "No worries, see you on {date} at {time}. It's cheap to reschedule."})
    use(monkeypatch, [bad, bad])
    out = run(appointments.write_reminder(DOC))
    text = (out["subject"] + " " + out["body"]).lower()
    assert "cheap" not in text and "no worries" not in text and "{date}" in out["body"]


def test_invoice_writer_uses_voice(monkeypatch):
    steps = {"steps": [{"subject": f"Invoice {{invoice_number}} step {i}", "body": "A cheap reminder: {amount} for {invoice_number}. Pay: {pay_link}"} for i in range(4)]}
    clean = {"steps": [{"subject": f"Invoice {{invoice_number}} step {i}", "body": "A reminder: {amount} for {invoice_number}. Pay: {pay_link}"} for i in range(4)]}
    run(invoices.db.inv_settings.insert_one({"_id": DOC["_id"], "schedule": [-3, 0, 7, 14], "steps": [], "written": False}))
    f = use(monkeypatch, [json.dumps(steps), json.dumps(clean)])
    out = run(invoices.write_reminders(DOC))
    assert len(f.prompts) == 2 and all("cheap" not in s["body"] for s in out["steps"]) and "Brand voice" in f.prompts[0][0]


def test_onboarding_pack_uses_voice(monkeypatch):
    pack = {"welcome": "Welcome to Northside Dental. No worries, we keep it simple.", "timeline": [{"step": "Visit", "detail": "First check-up"}],
            "checklist": ["Bring ID"], "faqs": [{"q": "Parking?", "a": "Yes"}], "contact": "Northside Dental",
            "form": [{"label": "Name", "type": "short_text", "required": True, "options": []}]}
    use(monkeypatch, [json.dumps(pack), json.dumps(pack)])
    p, form = run(onboarding.generate_pack(DOC, "New patient check-up"))
    assert "no worries" not in p.welcome.lower() and form


def test_quote_numbers_unchanged_by_voice(monkeypatch):
    use(monkeypatch, [json.dumps({"message": "Thanks for thinking of us for your check-up. We'd love to help."})])
    prof = quotes.profile_of(DOC)
    msg = run(quotes.cover_message(DOC, prof, "Check-up and clean"))
    assert msg.startswith("Thanks for thinking")
    lines = [{"id": "a", "rate_id": None, "name": "Clean", "description": "", "unit": "each", "qty": 2, "unit_price": 80.0, "custom": False}]
    before = quotes.calc(lines, 8.25)
    q = {"number": "Q-0001", "lines": lines, "tax_rate": 8.25, "currency": "USD", "customer": {"name": "Ann Lee"}, "token": "t", "valid_until": "2026-12-01"}
    _, plain = quotes.quote_email(q, prof)
    _, voiced = quotes.quote_email({**q, "message": msg, "signoff": "Maya"}, prof)
    total = quotes.money(before["total"], "USD")
    assert quotes.calc(lines, 8.25) == before and total in plain and total in voiced and msg in voiced and "Maya" in voiced


def test_quote_cover_note_rejects_numbers(monkeypatch):
    use(monkeypatch, [json.dumps({"message": "This comes to $160 for 2 cleans."})])
    assert run(quotes.cover_message(DOC, quotes.profile_of(DOC), "Two cleans")) == ""


def test_chatbot_tone_default_mapping(scratch_db):
    assert [chatbot.bot_tone_from_voice({"brand_voice": {"tone": t}}) for t in ("Warm", "Playful", "Friendly", "Professional", "Concise")] == \
        ["Friendly", "Friendly", "Friendly", "Professional", "Concise"]
    assert chatbot.bot_tone_from_voice({}) == "Friendly"
    run(scratch_db.users.insert_one({"_id": "tscheck-bot1", "brand_voice": {"tone": "Professional"}}))
    assert run(chatbot.get_bot("tscheck-bot1")).tone == "Professional"
    run(scratch_db.users.insert_one({"_id": "tscheck-bot2", "brand_voice": {"tone": "Professional"}}))
    run(scratch_db.bots.insert_one({"client_id": "tscheck-bot2", "public_id": "bot_x", "tone": "Concise", "name": "B", "created_at": "x", "updated_at": "x"}))
    assert run(chatbot.get_bot("tscheck-bot2")).tone == "Concise"
    run(scratch_db.bots.update_one({"client_id": "tscheck-bot2"}, {"$unset": {"tone": ""}}))
    assert run(chatbot.get_bot("tscheck-bot2")).tone == "Professional"
    assert "tone" not in run(scratch_db.bots.find_one({"client_id": "tscheck-bot2"}))


def test_chatbot_reply_avoid_list(monkeypatch):
    replies = iter(['{"reply": "We are cheap and fast."}', '{"reply": "We are quick and friendly."}'])

    class Chat:
        def __init__(self, **kw):
            pass

        def with_model(self, *a):
            return self

        async def send_message(self, m):
            return next(replies)
    monkeypatch.setattr(chatbot, "LlmChat", Chat)
    out = run(chatbot.answer("Claude Sonnet 5.5", "sys", "prompt", "hi", ["cheap"]))
    assert out["reply"] == "We are quick and friendly."
    replies = iter(['{"reply": "Cheap prices here."}', '{"reply": "Still cheap."}'])
    out = run(chatbot.answer("Claude Sonnet 5.5", "sys", "prompt", "hi", ["cheap"]))
    assert "cheap" not in out["reply"].lower()
