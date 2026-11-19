import os
import re
import json
import time
import uuid
import asyncio
import logging
from typing import List, Optional, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from emergentintegrations.llm.chat import LlmChat, UserMessage

from core import db, now_iso, oid_or_404, MODELS, ModelLabel, BaseDocument, NO_DASH_RULE, US_RULE, us_spelling, undash, deep_undash
from auth import require_client
from billing import email_limit_for, emails_used, enforce_trial_cap
from tool_catalog import BY_SLUG, SELF_SERVE, tool_active
from models import User
from llm_json import parse_json, first_json, leaked

logger = logging.getLogger("fieldwork.tools")
EMERGENT_LLM_KEY = os.environ["EMERGENT_LLM_KEY"]

PAUSED = "Your tools are paused by Fieldwork"
FAILED = "That didn't go through. Try again"
EMPTY_EMAIL = "Paste the email you want to reply to"
EMPTY_REVIEW = "Paste the review you want to reply to"
HISTORY_KEEP = 20

Tone = Literal["Friendly", "Professional", "Warm", "Concise", "Playful"]
Intent = Literal["Answer", "Apologize", "Apologise", "Decline politely", "Ask for details"]
Platform = Literal["Google", "Yelp", "Facebook", "Other"]

router = APIRouter(prefix="/api/portal/tools", tags=["tools"])

TONE_HINT = {
    "Friendly": "friendly and approachable, plain everyday words, contractions are fine",
    "Professional": "polished, courteous and professional, no slang",
    "Warm": "warm, kind and personal",
    "Concise": "brief and direct, no small talk, short sentences",
    "Playful": "light and good-humored, but never flippant about a problem",
}
SELF_REF = re.compile(r"\b(as an ai|as a language model|ai language model|i am an ai|i'm an ai|large language model|chatgpt|openai|anthropic|claude|gemini)\b", re.I)


# ---------- models ----------
class VoiceIn(BaseModel):
    description: str = Field(default="", max_length=1500)
    tone: Tone = "Friendly"
    signoff: str = Field(default="", max_length=60)
    avoid: List[str] = Field(default_factory=list, max_length=30)


class ModelIn(BaseModel):
    model: ModelLabel


class ToolsOut(BaseModel):
    access: bool
    reason: Optional[str] = None
    message: Optional[str] = None
    tools: dict = {}
    model: str
    voice: VoiceIn
    emails_used: int
    emails_limit: int


class EmailDraftIn(BaseModel):
    email: str = Field(default="", max_length=8000)
    intent: Intent = "Answer"


class ReviewDraftIn(BaseModel):
    review: str = Field(default="", max_length=5000)
    stars: int = Field(ge=1, le=5)
    platform: Platform = "Google"


class HistoryItem(BaseDocument):
    client_id: str
    tool: Literal["email", "review"]
    input: dict
    output: str
    model: str
    seconds: float = 0
    created_at: str


# ---------- access ----------
def voice_of(doc: dict) -> VoiceIn:
    return VoiceIn(**(doc.get("brand_voice") or {}))


def model_of(doc: dict) -> str:
    m = doc.get("tools_model")
    return m if m in MODELS else "Claude Sonnet 5.5"


def locked_msg(slug: str) -> str:
    t = BY_SLUG[slug]
    return f"{t['name']} isn't active yet. ${t['setup']:,} setup + ${t['monthly']}/month"


def tools_access(doc: dict, slug: Optional[str] = None):
    if not (tool_active(doc, slug) if slug else any(tool_active(doc, s) for s in SELF_SERVE)):
        return False, "plan", locked_msg(slug or "email-reply-drafter")
    if doc.get("suspended"):
        return False, "suspended", PAUSED
    return True, None, None


def tool_client(slug: Optional[str] = None):
    async def dep(user: User = Depends(require_client)) -> dict:
        doc = await db.users.find_one({"_id": user.id})
        ok, reason, msg = tools_access(doc, slug)
        if not ok:
            raise HTTPException(402 if reason == "plan" else 423, msg)
        return doc
    return dep


tools_client = tool_client()


async def tools_state(doc: dict) -> ToolsOut:
    ok, reason, msg = tools_access(doc)
    return ToolsOut(access=ok, reason=reason, message=msg, tools={s: tool_active(doc, s) for s in SELF_SERVE},
                    model=model_of(doc), voice=voice_of(doc), emails_used=await emails_used(doc["_id"]), emails_limit=email_limit_for(doc))


# ---------- generation ----------
def voice_rules(doc: dict) -> str:
    v = voice_of(doc)
    company = doc.get("company") or doc.get("name") or "the business"
    signoff = signoff_of(doc)
    avoid = ", ".join(f'"{a}"' for a in v.avoid if a.strip()) or "(none)"
    return f"""You write messages on behalf of {company}, as a real person who works there.
About the business (the ONLY business facts you may use): {v.description.strip() or '(not provided)'}
Rules:
- Tone: {TONE_HINT.get(v.tone, TONE_HINT['Friendly'])}.
- End with a short closing line and then the sign-off name exactly: {signoff}
- Never use these words or phrases, in any form: {avoid}.
- Only mention opening hours, prices or other business facts when the message needs them, and then copy them exactly as written above. Never change a day, time or number.
- Don't promise specific actions (holding, reserving, booking, refunding, calling back at a set time) unless the input asks for them and the business description supports it; say you'll confirm instead.
- Never invent facts. Do not make up offers, discounts, refunds, credits, freebies, prices, dates, times, opening hours, staff names, policies or promises that are not stated in the input or in the business description above. If a detail is needed but unknown, say you'll confirm it, or leave a bracketed placeholder like [date].
- Never mention AI, assistants, automation, language models or that the text was generated or drafted. Write it as the person signing it.
- Plain text only: no markdown, no asterisks, no emoji, no subject line, no notes to the reader.
- {NO_DASH_RULE}"""


def _clean(text: str) -> str:
    t = str(text).strip().strip('"').strip()
    t = re.sub(r"^\s*subject:.*\n+", "", t, flags=re.I)
    t = re.sub(r"\*\*(.+?)\*\*", r"\1", t)
    t = re.sub(r"^\s*#+\s*", "", t, flags=re.M)
    return undash(t.strip())


def problems(text: str, doc: dict) -> List[str]:
    v = voice_of(doc)
    out = []
    if SELF_REF.search(text):
        out.append("It mentioned AI or a model. Remove that completely.")
    low = text.lower()
    hits = [a for a in v.avoid if a.strip() and re.search(rf"\b{re.escape(a.strip().lower())}", low)]
    if hits:
        out.append(f"It used banned words: {', '.join(hits)}. Rewrite without them.")
    return out


def ensure_signoff(text: str, doc: dict) -> str:
    s = voice_of(doc).signoff.strip()
    if s and s.lower() not in text[-160:].lower():
        text = f"{text.rstrip()}\n\n{s}"
    return text


async def llm(model_label: str, system: str, prompt: str, timeout: float = 40) -> str:
    provider, model_id = MODELS.get(model_label, MODELS["Claude Sonnet 5.5"])
    chat = LlmChat(api_key=EMERGENT_LLM_KEY, session_id=f"tool-{uuid.uuid4()}", system_message=f"{system}\n{US_RULE}").with_model(provider, model_id)
    try:
        return us_spelling(str(await asyncio.wait_for(chat.send_message(UserMessage(text=prompt)), timeout=timeout)))
    except Exception as e:
        logger.warning("Tool model call failed (%s): %s", model_label, e)
        from events import note
        await note("ai_fail", where="tools", model=model_label, error=type(e).__name__)
        raise HTTPException(503, FAILED)


def signoff_of(doc: dict, business: str = "") -> str:
    """Sign-off order: brand voice sign-off, then the business name (tools that sign as the business), then first name, then 'The {company} team'."""
    company = doc.get("company") or doc.get("name") or "the business"
    return voice_of(doc).signoff.strip() or (business or "").strip() or (doc.get("name") or "").split(" ")[0] or f"The {company} team"


def voice_brief(doc: dict, business: str = "") -> str:
    """The brand voice as extra rules for tools that keep their own task instructions."""
    v = voice_of(doc)
    avoid = ", ".join(f'"{a}"' for a in v.avoid if a.strip()) or "(none)"
    return (f"\nBrand voice:\n- Tone: {TONE_HINT.get(v.tone, TONE_HINT['Friendly'])}.\n"
            f"- About the business (facts you may use, copied exactly): {v.description.strip() or '(not provided)'}\n"
            f"- Sign off as: {signoff_of(doc, business)}\n- Never use these words or phrases, in any form: {avoid}.")


def scrub_avoid(x, doc: dict):
    """Last resort after one retry: remove any avoid-list word still present. Walks strings inside lists and dicts."""
    words = [a.strip() for a in voice_of(doc).avoid if a.strip()]
    if not words:
        return x
    if isinstance(x, list):
        return [scrub_avoid(i, doc) for i in x]
    if isinstance(x, dict):
        return {k: scrub_avoid(v, doc) for k, v in x.items()}
    if not isinstance(x, str):
        return x
    return scrub_words(x, words)


def scrub_words(x: str, words: list) -> str:
    for w in words:
        x = re.sub(rf"\b{re.escape(w)}\w*", "", x, flags=re.I)
    return re.sub(r"[ \t]{2,}", " ", re.sub(r" +([,.!?;:])", r"\1", x)).strip()


def _strings(x) -> str:
    if isinstance(x, dict):
        return " ".join(_strings(v) for v in x.values())
    if isinstance(x, list):
        return " ".join(_strings(v) for v in x)
    return x if isinstance(x, str) else ""


def _json(raw: str) -> dict:
    return parse_json(raw)


def _fenceless(x):
    if isinstance(x, list):
        return [_fenceless(i) for i in x]
    if isinstance(x, dict):
        return {k: _fenceless(v) for k, v in x.items()}
    return re.sub(r"```[a-zA-Z]*", "", x).strip() if isinstance(x, str) else x


async def voiced_json(doc: dict, system: str, prompt: str, timeout: float = 40, business: str = "") -> dict:
    """JSON tool call with the shared brand voice. One internal retry if the output wasn't one clean JSON object, used avoid-list words
    or mentioned AI. Only one attempt's object is ever used; text from different attempts is never joined."""
    model, sysv = model_of(doc), system + voice_brief(doc, business)
    raw = await llm(model, sysv, prompt, timeout)
    data = first_json(raw)
    if data is None:
        issues = ["It was not one valid JSON object."]
    else:
        issues = problems(_strings(data), doc) + (["A text field contained raw JSON, code fences or notes about the format."] if leaked(_strings(data)) else [])
    if issues:
        prev = f"\nPrevious answer:\n{json.dumps(data)[:6000]}" if data is not None else ""
        again = first_json(await llm(model, sysv, f"{prompt}\n\nYour previous answer had problems: {' '.join(issues)}{prev}\n\nReply with the corrected JSON object only.", timeout))
        if again is not None and not leaked(_strings(again)):
            data = again
        elif data is None or leaked(_strings(data)):
            data = again if again is not None and not leaked(_strings(again)) else None
        if data is None:
            logger.warning("Tool model returned no usable JSON after a retry")
            raise HTTPException(503, FAILED)
    return scrub_avoid(_fenceless(data), doc)


async def write(doc: dict, prompt: str, clean=_clean) -> tuple:
    model = model_of(doc)
    system = voice_rules(doc)
    t0 = time.monotonic()
    text = clean(await llm(model, system, prompt))
    issues = problems(text, doc)
    if issues:
        text = clean(await llm(model, system, f"{prompt}\n\nYour previous draft had problems: {' '.join(issues)}\nPrevious draft:\n{text}\n\nWrite the corrected version only."))
    return text, model, round(time.monotonic() - t0, 2)


async def save_history(doc: dict, tool: str, inp: dict, output: str, model: str, seconds: float) -> HistoryItem:
    item = HistoryItem(client_id=doc["_id"], tool=tool, input=inp, output=output, model=model, seconds=seconds, created_at=now_iso())
    item.id = str((await db.tool_history.insert_one(item.to_mongo())).inserted_id)
    old = await db.tool_history.find({"client_id": doc["_id"], "tool": tool}, {"_id": 1}).sort("created_at", -1).skip(HISTORY_KEEP).to_list(1000)
    if old:
        await db.tool_history.delete_many({"_id": {"$in": [o["_id"] for o in old]}})
    return item


INTENTS = {
    "Answer": "Answer their question or handle their request clearly and helpfully, using only facts from the business description or their email.",
    "Apologize": "Apologize sincerely for the problem they describe, without excuses or blame, and say what you'll do next in general terms. Do not invent compensation.",
    "Decline politely": "Decline their request politely and briefly, with a kind reason if one is obvious from the input, and leave the door open.",
    "Ask for details": "Ask for the specific details you need before you can help, as a few short, clear questions.",
}
INTENTS["Apologise"] = INTENTS["Apologize"]  # older saved value


def review_brief(stars: int) -> str:
    if stars <= 2:
        return ("This is a negative review. Apologize sincerely and specifically for their experience. Do not argue, correct them, make excuses or blame them. "
                "Say you'd like to put it right and invite them to get in touch directly so you can talk it through offline (use the phone or email from the business description if given, otherwise say 'please get in touch with us directly'). "
                "Do not offer refunds, discounts, credits or anything free.")
    if stars == 3:
        return "This is a mixed review. Thank them, acknowledge what fell short without being defensive, mention what they liked, and invite them back."
    return "This is a positive review. Thank them warmly, pick up one or two specifics they mentioned, and invite them back. Do not add offers."


# ---------- routes ----------
@router.get("", response_model=ToolsOut)
async def get_tools(user: User = Depends(require_client)):
    from billing import sync_user
    return await tools_state(await sync_user(await db.users.find_one({"_id": user.id})))


@router.put("/voice", response_model=ToolsOut)
async def save_voice(body: VoiceIn, doc: dict = Depends(tools_client)):
    v = VoiceIn(description=body.description.strip(), tone=body.tone, signoff=body.signoff.strip(),
                avoid=list(dict.fromkeys(a.strip() for a in body.avoid if a.strip()))[:30])
    await db.users.update_one({"_id": doc["_id"]}, {"$set": {"brand_voice": v.model_dump()}})
    return await tools_state(await db.users.find_one({"_id": doc["_id"]}))


@router.put("/model", response_model=ToolsOut)
async def save_model(body: ModelIn, doc: dict = Depends(tools_client)):
    await db.users.update_one({"_id": doc["_id"]}, {"$set": {"tools_model": body.model}})
    return await tools_state(await db.users.find_one({"_id": doc["_id"]}))


@router.post("/email/draft", response_model=HistoryItem, response_model_by_alias=False)
async def draft_email(body: EmailDraftIn, doc: dict = Depends(tool_client("email-reply-drafter"))):
    email = body.email.strip()
    if not email:
        raise HTTPException(422, EMPTY_EMAIL)
    await enforce_trial_cap(doc, "email-reply-drafter")
    prompt = f'''A customer sent this email:
"""
{email}
"""
What the reply should do: {INTENTS[body.intent]}
Write the reply email body only. Start with a greeting using their first name if it appears in their email, otherwise "Hi,". Keep it under 170 words.'''
    text, model, secs = await write(doc, prompt)
    return await save_history(doc, "email", {"email": email, "intent": body.intent}, ensure_signoff(text, doc), model, secs)


@router.post("/review/draft", response_model=HistoryItem, response_model_by_alias=False)
async def draft_review(body: ReviewDraftIn, doc: dict = Depends(tool_client("review-replies"))):
    review = body.review.strip()
    if not review:
        raise HTTPException(422, EMPTY_REVIEW)
    await enforce_trial_cap(doc, "review-replies")
    prompt = f'''A customer left this {body.stars}-star review on {body.platform}:
"""
{review}
"""
{review_brief(body.stars)}
Write the public reply from the business only. Keep it between 40 and 110 words. No greeting like "Dear valued customer".'''
    text, model, secs = await write(doc, prompt)
    return await save_history(doc, "review", {"review": review, "stars": body.stars, "platform": body.platform}, ensure_signoff(text, doc), model, secs)


@router.get("/history", response_model=List[HistoryItem], response_model_by_alias=False)
async def history(tool: Literal["email", "review"], user: User = Depends(require_client)):
    docs = await db.tool_history.find({"client_id": user.id, "tool": tool}).sort("created_at", -1).to_list(HISTORY_KEEP)
    return [HistoryItem.from_mongo(deep_undash(d)) for d in docs]


@router.get("/history/{hid}", response_model=HistoryItem, response_model_by_alias=False)
async def history_item(hid: str, user: User = Depends(require_client)):
    d = await db.tool_history.find_one({"_id": oid_or_404(hid), "client_id": user.id})
    if not d:
        raise HTTPException(404, "Not found")
    return HistoryItem.from_mongo(deep_undash(d))


async def write_step(doc: dict, index: int, total: int, delay: str, others: List[str], hint: str) -> tuple:
    prompt = f"""Write email {index + 1} of {total} in a short follow-up sequence sent to a person who recently inquired with the business (through its website chat or contact form). This email goes out {delay}.
Earlier/later subjects in the sequence, for context: {', '.join(others) or '(none)'}
{('Extra direction from the business: ' + hint) if hint.strip() else ''}
Goal: {'thank them for getting in touch and make it easy to take the next step' if index == 0 else 'a gentle, useful nudge that does not repeat the earlier email'}.
Address the reader with the literal placeholder {{first_name}} (keep the curly braces exactly). You may use {{company}} for the reader's company name, but only if it reads naturally.
Keep the body under 120 words. No offers or discounts unless they are in the business description.
Reply with one JSON object only: {{"subject": "...", "body": "..."}}"""
    model = model_of(doc)
    system = voice_rules(doc)
    t0 = time.monotonic()
    data = None
    for attempt in range(2):
        raw = await llm(model, system, prompt if attempt == 0 else prompt + "\nReturn valid JSON only, and no banned words or AI mentions.")
        try:
            data = parse_json(raw)
            subject, text = _clean(str(data.get("subject", ""))).strip()[:200], _clean(str(data.get("body", "")))
            if subject and text and not problems(subject + "\n" + text, doc):
                break
        except (ValueError, json.JSONDecodeError):
            data = None
    if not data or not subject or not text:
        raise HTTPException(503, FAILED)
    if "{first_name}" not in text:
        text = re.sub(r"^(Hi|Hello|Hey|Dear)\b[^,\n]*,", r"\1 {first_name},", text, count=1) if re.match(r"^(Hi|Hello|Hey|Dear)\b", text) else "Hi {first_name},\n\n" + text
    return subject, ensure_signoff(text, doc)[:5000], model, round(time.monotonic() - t0, 2)


async def ensure_tools_indexes():
    await db.tool_history.create_index([("client_id", 1), ("tool", 1), ("created_at", -1)])
