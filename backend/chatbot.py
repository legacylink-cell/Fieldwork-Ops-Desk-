import re
import json
import time
import uuid
import secrets
import asyncio
import logging
from datetime import datetime, timezone, timedelta
from typing import List, Optional, Literal
from urllib.parse import urlparse, urljoin, urldefrag

import httpx
from bs4 import BeautifulSoup
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response, HTMLResponse
from pydantic import BaseModel, Field
from emergentintegrations.llm.chat import LlmChat, UserMessage

from core import db, now_iso, oid_or_404, MODELS, ModelLabel, host_is_public, current_month, BaseDocument, client_ip as core_client_ip, NO_DASH_RULE, US_RULE, us_spelling, undash, deep_undash
from auth import require_client
from billing import limits_for, chats_used
from models import User
from widget_assets import WIDGET_JS, TEST_PAGE

import os

logger = logging.getLogger("fieldwork.chatbot")
EMERGENT_LLM_KEY = os.environ["EMERGENT_LLM_KEY"]
PUBLIC_BASE = os.environ["PUBLIC_BASE_URL"].rstrip("/")

RESTING = "This chat is resting for now. Please use the contact details on this site"
NO_PLAN = "Website Chatbot isn't active yet. $79/month, setup free if you do it yourself"
CRAWL_FAIL = "We couldn't read that site. Add your FAQs below instead"
DEMO_LIMIT = "You've hit the demo limit. Book a 20-minute discovery call and we'll set one up properly"
DEMO_SPENT = "This demo has used its 10 messages. Book a 20-minute discovery call and we'll set one up properly"
DEMO_MAX_MESSAGES = 10
DEMO_PER_HOUR = 5
CONVO_MAX_MESSAGES = 40
Tone = Literal["Friendly", "Professional", "Concise"]

router = APIRouter(prefix="/api/portal/chatbot", tags=["chatbot"])
widget = APIRouter(prefix="/api", tags=["widget"])
demo = APIRouter(prefix="/api/demo", tags=["demo"])


# ---------- models ----------
class Page(BaseModel):
    url: str
    title: str = ""
    text: str = ""


class Bot(BaseDocument):
    client_id: str
    public_id: str
    name: str = "Robin"
    greeting: str = "Hi there. What can I help you with today?"
    accent: str = "#BF3A1D"
    tone: Tone = "Friendly"
    site_url: Optional[str] = None
    pages: List[Page] = Field(default_factory=list)
    domains: List[str] = Field(default_factory=list)
    created_at: str
    updated_at: str


class PageOut(BaseModel):
    url: str
    title: str
    chars: int


class BotOut(BaseModel):
    public_id: str
    name: str
    greeting: str
    accent: str
    tone: str
    model: str
    site_url: Optional[str]
    pages_read: int
    pages: List[PageOut]
    domains: List[str]


class Faq(BaseDocument):
    client_id: str
    question: str
    answer: str
    created_at: str
    updated_at: Optional[str] = None


class FaqIn(BaseModel):
    question: str = Field(min_length=1, max_length=500)
    answer: str = Field(min_length=1, max_length=3000)


class FaqPatch(BaseModel):
    question: Optional[str] = Field(default=None, min_length=1, max_length=500)
    answer: Optional[str] = Field(default=None, min_length=1, max_length=3000)


class SettingsIn(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    greeting: str = Field(min_length=1, max_length=300)
    accent: str = Field(pattern=r"^#[0-9a-fA-F]{6}$")
    tone: Tone
    model: ModelLabel


class Turn(BaseModel):
    role: Literal["visitor", "bot"]
    text: str = Field(max_length=4000)


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=1000)
    history: List[Turn] = Field(default_factory=list, max_length=30)


class BuilderOut(BaseModel):
    active: bool
    suspended: bool
    chats_limit: Optional[int]
    domains_limit: int
    chats_used: int
    bot: BotOut
    faqs: List[Faq]
    message: Optional[str] = None
    snippet: str = ""
    embed_origin: str = ""
    test_page_url: str = ""


# ---------- crawling ----------
SKIP_EXT = re.compile(r"\.(pdf|jpe?g|png|gif|svg|webp|zip|mp4|mp3|docx?|xlsx?|pptx?|css|js|ico|xml)$", re.I)


def bare(host: str) -> str:
    host = (host or "").lower().strip().rstrip(".")
    return host[4:] if host.startswith("www.") else host


def normalize_url(raw: str) -> str:
    url = raw.strip()
    if not re.match(r"^https?://", url, re.I):
        url = "https://" + url
    return url


async def crawl(start: str, max_pages: int = 15, deadline: float = 40.0) -> List[Page]:
    start = normalize_url(start)
    host = bare(urlparse(start).hostname or "")
    if not host or not await asyncio.to_thread(host_is_public, host):
        return []
    t0 = time.monotonic()
    queue, seen, pages = [start], {urldefrag(start)[0].rstrip("/")}, []
    async with httpx.AsyncClient(timeout=httpx.Timeout(6.0), follow_redirects=True, max_redirects=4,
                                 headers={"User-Agent": "Mozilla/5.0 (compatible; FieldworkBot/1.0)"}) as hc:
        async def fetch(u):
            try:
                r = await hc.get(u)
                if r.status_code >= 400 or "html" not in r.headers.get("content-type", "html") or bare(r.url.host) != host:
                    return None
                return str(r.url), r.text[:1_500_000]
            except Exception:
                return None

        while queue and len(pages) < max_pages and time.monotonic() - t0 < deadline:
            batch, queue = queue[:4], queue[4:]
            for res in await asyncio.gather(*(fetch(u) for u in batch)):
                if not res or len(pages) >= max_pages:
                    continue
                url, html = res
                soup = BeautifulSoup(html, "lxml")
                for a in soup.find_all("a", href=True):
                    link = urldefrag(urljoin(url, a["href"]))[0].split("?")[0].rstrip("/")
                    p = urlparse(link)
                    if p.scheme in ("http", "https") and bare(p.hostname or "") == host and not SKIP_EXT.search(p.path) and link not in seen:
                        seen.add(link)
                        queue.append(link)
                for tag in soup(["script", "style", "noscript", "svg", "iframe", "template"]):
                    tag.decompose()
                title = (soup.title.string or "").strip()[:160] if soup.title and soup.title.string else ""
                desc = soup.find("meta", attrs={"name": "description"})
                text = re.sub(r"\s+", " ", f"{desc.get('content', '') if desc else ''} {soup.get_text(' ')}").strip()
                if len(text) >= 40:
                    pages.append(Page(url=url, title=title, text=text[:4000]))
    return pages


# ---------- answering ----------
STOP = set("the a an and or of to in on for is are was be with at by it this that what when where how who why do does can you your our we i my me have has from about any there their they".split())
EMAIL_FIND = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
PHONE_FIND = re.compile(r"(?:\+?\d[\d\s().-]{7,}\d)")


def select_knowledge(pages: List[Page], query: str, budget: int = 9000) -> str:
    terms = {w for w in re.findall(r"[a-z0-9]+", query.lower()) if len(w) > 2 and w not in STOP}
    chunks = []
    for pi, p in enumerate(pages):
        for ci in range(0, len(p.text), 800):
            c = p.text[ci:ci + 800]
            score = sum(c.lower().count(t) for t in terms) + (3 if pi == 0 and ci == 0 else 0)
            chunks.append((score, pi, ci, p, c))
    chunks.sort(key=lambda x: (-x[0], x[1], x[2]))
    out, used = [], 0
    for _, _, _, p, c in chunks:
        if used + len(c) > budget:
            break
        out.append(f"[{p.title or p.url}] {c}")
        used += len(c)
    return "\n".join(out)


def contacts(pages: List[Page], faqs: List[Faq]) -> str:
    blob = " ".join([p.text for p in pages] + [f.answer for f in faqs])
    emails = list(dict.fromkeys(e.rstrip(".") for e in EMAIL_FIND.findall(blob)))[:2]
    phones = list(dict.fromkeys(p.strip() for p in PHONE_FIND.findall(blob) if sum(ch.isdigit() for ch in p) >= 9))[:2]
    return ", ".join(emails + phones) or "none listed; suggest the contact page of the website"


TONE_HINT = {"Friendly": "warm and friendly, plain words", "Professional": "polished and professional", "Concise": "brief and to the point, no small talk"}


def build_prompts(name, company, tone, pages, faqs, history, message, capture_leads=True):
    system = f"""You are {name}, the assistant for {company}. You chat with visitors on {company}'s website.
Rules:
- Answer ONLY from the KNOWLEDGE and FAQ sections. If the answer is not there, say plainly that you're not sure and offer the contact details. Never guess, never invent names, prices, dates, policies or facts.
- If asked who you are, say "I'm {name}, the assistant for {company}." Do not mention AI, bots, models or language models unless the visitor asks directly whether you are an AI; then say briefly that you're an automated assistant for {company}.
- Tone: {TONE_HINT.get(tone, 'friendly')}. Keep replies under 80 words. No emoji, no markdown headings.
- {NO_DASH_RULE}
{"- Only when the visitor clearly says they want to book, buy, order, get a quote or visit (not after ordinary questions), and hasn't yet given both, ask for their name and email so the team can follow up." if capture_leads else ""}
- Reply with a single JSON object only: {{"reply": "...", "lead": null}} or, only when the visitor has given BOTH their name and email in this conversation, {{"reply": "...", "lead": {{"name": "...", "email": "..."}}}}."""
    faq_txt = "\n".join(f"Q: {f.question}\nA: {f.answer}" for f in faqs) or "(none)"
    hist = "\n".join(f"{'Visitor' if t.role == 'visitor' else name}: {t.text}" for t in history[-10:])
    prompt = f"""KNOWLEDGE (from {company}'s website):
{select_knowledge(pages, message + ' ' + ' '.join(t.text for t in history[-2:])) or '(none)'}

FAQ:
{faq_txt}

CONTACT DETAILS: {contacts(pages, faqs)}

CONVERSATION SO FAR:
{hist or '(start)'}

Visitor: {message}"""
    return system, prompt


async def answer(model_label: str, system: str, prompt: str, visitor_text: str, avoid: Optional[list] = None, _retry: bool = True) -> dict:
    provider, model_id = MODELS.get(model_label, MODELS["Claude Sonnet 5.5"])
    chat = LlmChat(api_key=EMERGENT_LLM_KEY, session_id=f"bot-{uuid.uuid4()}", system_message=f"{system}\n{US_RULE}").with_model(provider, model_id)
    try:
        raw = await asyncio.wait_for(chat.send_message(UserMessage(text=prompt)), timeout=25)
    except Exception as e:
        from events import note
        await note("ai_fail", where="chatbot", model=model_label, error=type(e).__name__)
        if isinstance(e, asyncio.TimeoutError):
            raise HTTPException(503, "The assistant is slow to respond right now. Try again in a moment")
        raise
    raw = us_spelling(str(raw).strip())
    reply, lead = raw, None
    try:
        s, e = raw.find("{"), raw.rfind("}")
        data = json.loads(raw[s:e + 1])
        reply = str(data.get("reply") or "").strip() or raw
        lead = data.get("lead") if isinstance(data.get("lead"), dict) else None
    except (ValueError, json.JSONDecodeError):
        pass
    if lead:
        email = str(lead.get("email", "")).strip().lower()
        if not email or email not in visitor_text.lower():
            lead = None
        else:
            lead = {"name": str(lead.get("name", "")).strip()[:120], "email": email[:254]}
    words = [a.strip() for a in (avoid or []) if a.strip()]
    hits = [w for w in words if re.search(rf"\b{re.escape(w.lower())}", reply.lower())]
    if hits:
        from tools import scrub_words
        if _retry:
            try:
                again = await answer(model_label, system, f"{prompt}\n\nNever use these words or phrases: {', '.join(hits)}.", visitor_text, words, _retry=False)
                return {"reply": again["reply"], "lead": lead or again["lead"]}
            except HTTPException:
                pass
        reply = scrub_words(reply, words)
    return {"reply": undash(reply), "lead": lead}


# ---------- builder (portal) ----------
def new_public_id() -> str:
    return "bot_" + secrets.token_urlsafe(10).replace("-", "x").replace("_", "y")


BOT_TONE = {"Friendly": "Friendly", "Warm": "Friendly", "Playful": "Friendly", "Professional": "Professional", "Concise": "Concise"}


def bot_tone_from_voice(user: Optional[dict]) -> str:
    return BOT_TONE.get(((user or {}).get("brand_voice") or {}).get("tone") or "", "Friendly")


async def get_bot(client_id: str) -> Bot:
    doc = await db.bots.find_one({"client_id": client_id})
    if not doc:
        now = now_iso()
        user = await db.users.find_one({"_id": client_id}, {"brand_voice": 1})
        bot = Bot(client_id=client_id, public_id=new_public_id(), tone=bot_tone_from_voice(user), created_at=now, updated_at=now)
        await db.bots.insert_one(bot.to_mongo())
        doc = await db.bots.find_one({"client_id": client_id})
    elif not doc.get("tone"):
        # Read-time default only; a saved tone is never changed.
        doc = {**doc, "tone": bot_tone_from_voice(await db.users.find_one({"_id": client_id}, {"brand_voice": 1}))}
    return Bot.from_mongo(doc)


def bot_out(bot: Bot, user_doc: dict) -> BotOut:
    return BotOut(public_id=bot.public_id, name=bot.name, greeting=bot.greeting, accent=bot.accent, tone=bot.tone,
                  model=user_doc.get("tools_model") or "Claude Sonnet 5.5", site_url=bot.site_url, pages_read=len(bot.pages),
                  pages=[PageOut(url=p.url, title=p.title, chars=len(p.text)) for p in bot.pages], domains=bot.domains)


async def faqs_for(client_id: str) -> List[Faq]:
    return [Faq.from_mongo(d) for d in await db.faqs.find({"client_id": client_id}).sort("created_at", 1).to_list(200)]


async def active_client(user: User = Depends(require_client)) -> dict:
    doc = await db.users.find_one({"_id": user.id})
    if not limits_for(doc)[0]:
        raise HTTPException(402, NO_PLAN)
    return doc


async def builder_state(doc: dict, message: Optional[str] = None) -> BuilderOut:
    active, chats, domains = limits_for(doc)
    bot = await get_bot(doc["_id"])
    pid = bot.public_id
    return BuilderOut(active=active, suspended=bool(doc.get("suspended")), 
                      chats_limit=chats, domains_limit=domains, chats_used=await chats_used(doc["_id"]),
                      bot=bot_out(bot, doc), faqs=await faqs_for(doc["_id"]), message=message,
                      snippet=f'<script src="{PUBLIC_BASE}/api/widget/{pid}.js" async></script>', embed_origin=PUBLIC_BASE,
                      test_page_url=f"{PUBLIC_BASE}/api/widget-test/{pid}")


@router.get("", response_model=BuilderOut, response_model_by_alias=False)
async def get_builder(user: User = Depends(require_client)):
    from billing import sync_user
    return await builder_state(await sync_user(await db.users.find_one({"_id": user.id})))


@router.put("/settings", response_model=BuilderOut, response_model_by_alias=False)
async def save_settings(body: SettingsIn, doc: dict = Depends(active_client)):
    await get_bot(doc["_id"])
    await db.bots.update_one({"client_id": doc["_id"]}, {"$set": {"name": body.name.strip(), "greeting": body.greeting.strip(),
                                                                  "accent": body.accent.upper(), "tone": body.tone, "updated_at": now_iso()}})
    await db.users.update_one({"_id": doc["_id"]}, {"$set": {"tools_model": body.model}})
    return await builder_state(await db.users.find_one({"_id": doc["_id"]}))


class CrawlIn(BaseModel):
    url: str = Field(min_length=3, max_length=500)


@router.post("/crawl", response_model=BuilderOut, response_model_by_alias=False)
async def crawl_site(body: CrawlIn, doc: dict = Depends(active_client)):
    await get_bot(doc["_id"])
    pages = await crawl(body.url)
    if not pages:
        raise HTTPException(422, CRAWL_FAIL)
    await db.bots.update_one({"client_id": doc["_id"]}, {"$set": {"site_url": normalize_url(body.url), "pages": [p.model_dump() for p in pages], "updated_at": now_iso()}})
    return await builder_state(doc, f"Read {len(pages)} page{'s' if len(pages) != 1 else ''}.")


@router.post("/faqs", response_model=Faq, response_model_by_alias=False, status_code=201)
async def add_faq(body: FaqIn, doc: dict = Depends(active_client)):
    faq = Faq(client_id=doc["_id"], question=body.question.strip(), answer=body.answer.strip(), created_at=now_iso())
    faq.id = str((await db.faqs.insert_one(faq.to_mongo())).inserted_id)
    return faq


@router.patch("/faqs/{fid}", response_model=Faq, response_model_by_alias=False)
async def edit_faq(fid: str, body: FaqPatch, doc: dict = Depends(active_client)):
    q = {"_id": oid_or_404(fid), "client_id": doc["_id"]}
    upd = {k: v.strip() for k, v in body.model_dump(exclude_none=True).items()}
    res = await db.faqs.update_one(q, {"$set": {**upd, "updated_at": now_iso()}})
    if not res.matched_count:
        raise HTTPException(404, "Not found")
    return Faq.from_mongo(await db.faqs.find_one(q))


@router.delete("/faqs/{fid}")
async def delete_faq(fid: str, doc: dict = Depends(active_client)):
    if not (await db.faqs.delete_one({"_id": oid_or_404(fid), "client_id": doc["_id"]})).deleted_count:
        raise HTTPException(404, "Not found")
    return {"ok": True}


class DomainIn(BaseModel):
    domain: str = Field(min_length=3, max_length=253)


def clean_domain(raw: str) -> str:
    raw = raw.strip().lower()
    host = urlparse(raw if "://" in raw else "https://" + raw).hostname or ""
    host = bare(host)
    if not re.match(r"^[a-z0-9.-]+\.[a-z]{2,}$", host) and host != "localhost":
        raise HTTPException(422, "Enter a domain like yourbusiness.com")
    return host


@router.post("/domains", response_model=BuilderOut, response_model_by_alias=False)
async def add_domain(body: DomainIn, doc: dict = Depends(active_client)):
    host = clean_domain(body.domain)
    bot = await get_bot(doc["_id"])
    _, _, limit = limits_for(doc)
    if host in bot.domains:
        return await builder_state(doc)
    if len(bot.domains) >= limit:
        raise HTTPException(422, f"Website Chatbot covers {limit} website{'s' if limit != 1 else ''}. Remove one to add another")
    await db.bots.update_one({"client_id": doc["_id"]}, {"$push": {"domains": host}, "$set": {"updated_at": now_iso()}})
    return await builder_state(doc)


@router.delete("/domains/{domain}", response_model=BuilderOut, response_model_by_alias=False)
async def remove_domain(domain: str, user: User = Depends(require_client)):
    await db.bots.update_one({"client_id": user.id}, {"$pull": {"domains": bare(domain)}})
    return await builder_state(await db.users.find_one({"_id": user.id}))


@router.post("/preview")
async def preview(body: ChatIn, doc: dict = Depends(active_client)):
    bot = await get_bot(doc["_id"])
    system, prompt = build_prompts(bot.name, doc.get("company") or doc.get("name") or "this business", bot.tone, bot.pages,
                                   await faqs_for(doc["_id"]), body.history, body.message)
    t0 = time.monotonic()
    out = await answer(doc.get("tools_model") or "Claude Sonnet 5.5", system, prompt, body.message, (doc.get("brand_voice") or {}).get("avoid"))
    return {"reply": out["reply"], "model": doc.get("tools_model") or "Claude Sonnet 5.5", "seconds": round(time.monotonic() - t0, 2)}


# ---------- stats ----------
class ConvoRow(BaseModel):
    id: str
    started_at: str
    origin: str
    messages: int
    first_message: str
    lead_captured: bool


class BotLead(BaseDocument):
    client_id: str
    conversation_id: str
    name: str
    email: str
    origin: str = ""
    created_at: str


class StatsOut(BaseModel):
    chats_used: int
    chats_limit: Optional[int]
    month: str
    conversations: List[ConvoRow]
    leads: List[BotLead]


@router.get("/stats", response_model=StatsOut, response_model_by_alias=False)
async def stats(user: User = Depends(require_client)):
    doc = await db.users.find_one({"_id": user.id})
    _, chats, _ = limits_for(doc)
    convos = await db.conversations.find({"client_id": user.id}).sort("created_at", -1).to_list(200)
    leads = await db.bot_leads.find({"client_id": user.id}).sort("created_at", -1).to_list(500)
    return StatsOut(chats_used=await chats_used(user.id), chats_limit=chats, month=current_month(),
                    conversations=[ConvoRow(id=str(c["_id"]), started_at=c["created_at"], origin=c.get("origin", ""), messages=len(c.get("messages", [])),
                                            first_message=undash(next((m["text"] for m in c.get("messages", []) if m["role"] == "visitor"), ""))[:140],
                                            lead_captured=bool(c.get("lead_captured"))) for c in convos],
                    leads=[BotLead.from_mongo(d) for d in leads])


@router.get("/conversations/{cid}")
async def conversation(cid: str, user: User = Depends(require_client)):
    c = await db.conversations.find_one({"_id": oid_or_404(cid), "client_id": user.id})
    if not c:
        raise HTTPException(404, "Not found")
    return {"id": str(c["_id"]), "started_at": c["created_at"], "origin": c.get("origin", ""), "messages": deep_undash(c.get("messages", []))}


# ---------- widget (public, embedded on client sites) ----------
def request_host(request: Request) -> str:
    for h in ("origin", "referer"):
        v = request.headers.get(h)
        if v and v != "null":
            return bare(urlparse(v).hostname or "")
    return ""


async def gate(public_id: str, request: Request):
    bot_doc = await db.bots.find_one({"public_id": public_id})
    if not bot_doc:
        raise HTTPException(404, "Unknown widget")
    user = await db.users.find_one({"_id": bot_doc["client_id"]})
    bot = Bot.from_mongo(bot_doc if bot_doc.get("tone") else {**bot_doc, "tone": bot_tone_from_voice(user)})
    active, chats, dom_limit = limits_for(user or {})
    host = request_host(request)
    allowed = bot.domains[:dom_limit] if active else bot.domains
    if not host or host not in allowed:
        raise HTTPException(403, "This site isn't allowed to use this chat")
    if user.get("suspended"):
        raise HTTPException(423, "Chat is switched off for this site")
    if not active:
        raise HTTPException(402, "Chat is unavailable on this site right now")
    resting = chats is not None and await chats_used(bot.client_id) >= chats
    return bot, user, host, resting


def _no_store(resp: Response) -> Response:
    resp.headers["Cache-Control"] = "no-store"
    return resp


@widget.get("/widget/{public_id}.js", response_class=Response)
async def widget_script(public_id: str):
    if not re.match(r"^bot_[A-Za-z0-9]+$", public_id):
        raise HTTPException(404, "Unknown widget")
    return _no_store(Response(WIDGET_JS.replace("__BOT__", public_id).replace("__BASE__", PUBLIC_BASE), media_type="application/javascript"))


@widget.get("/widget/{public_id}/config")
async def widget_config(public_id: str, request: Request):
    bot, _, _, resting = await gate(public_id, request)
    return {"name": bot.name, "greeting": bot.greeting, "accent": bot.accent, "resting": resting, "resting_message": RESTING}


@widget.post("/widget/{public_id}/chat")
async def widget_chat(public_id: str, request: Request):
    bot, user, host, resting = await gate(public_id, request)
    try:
        body = json.loads((await request.body()).decode() or "{}")
        message = str(body.get("message", "")).strip()[:1000]
        visitor = str(body.get("visitor_id", ""))[:64] or "anon"
        conv_id = str(body.get("conversation_id") or "")
    except (ValueError, UnicodeDecodeError):
        raise HTTPException(400, "Bad request")
    if not message:
        raise HTTPException(422, "Type a message first")
    convo = None
    if conv_id:
        try:
            convo = await db.conversations.find_one({"_id": oid_or_404(conv_id), "bot_id": bot.id, "visitor_id": visitor})
        except HTTPException:
            convo = None
    if not convo:
        if resting:
            raise HTTPException(429, RESTING)
        now = now_iso()
        res = await db.conversations.insert_one({"client_id": bot.client_id, "bot_id": bot.id, "visitor_id": visitor, "origin": host,
                                                 "month": current_month(), "messages": [], "lead_captured": False, "created_at": now, "updated_at": now})
        convo = await db.conversations.find_one({"_id": res.inserted_id})
    if len(convo["messages"]) >= CONVO_MAX_MESSAGES:
        raise HTTPException(429, RESTING)
    history = [Turn(role=m["role"], text=m["text"]) for m in convo["messages"]]
    company = user.get("company") or user.get("name") or "this business"
    system, prompt = build_prompts(bot.name, company, bot.tone, bot.pages, await faqs_for(bot.client_id), history, message)
    visitor_text = " ".join([t.text for t in history if t.role == "visitor"] + [message])
    out = await answer(user.get("tools_model") or "Claude Sonnet 5.5", system, prompt, visitor_text, (user.get("brand_voice") or {}).get("avoid"))
    now = now_iso()
    upd = {"$push": {"messages": {"$each": [{"role": "visitor", "text": message, "at": now}, {"role": "bot", "text": out["reply"], "at": now}]}},
           "$set": {"updated_at": now}}
    if out["lead"] and not convo.get("lead_captured"):
        await db.bot_leads.insert_one({"client_id": bot.client_id, "conversation_id": str(convo["_id"]), "name": out["lead"]["name"],
                                       "email": out["lead"]["email"], "origin": host, "created_at": now})
        upd["$set"]["lead_captured"] = True
        from connect import capture_lead, lead_access
        if lead_access(user):
            try:
                await capture_lead(user, {"name": out["lead"]["name"], "email": out["lead"]["email"], "phone": "", "company": "",
                                          "message": message[:2000]}, "Chatbot", conversation_id=str(convo["_id"]), chatbot=True)
            except Exception:
                logger.exception("Chatbot lead not stored in lead connector")
    await db.conversations.update_one({"_id": convo["_id"]}, upd)
    return _no_store(Response(json.dumps({"reply": out["reply"], "conversation_id": str(convo["_id"])}), media_type="application/json"))


@widget.get("/widget-test/{public_id}", response_class=HTMLResponse)
async def widget_test_page(public_id: str):
    if not re.match(r"^bot_[A-Za-z0-9]+$", public_id):
        raise HTTPException(404, "Unknown widget")
    return _no_store(HTMLResponse(TEST_PAGE.replace("__BOT__", public_id).replace("__BASE__", PUBLIC_BASE)))


# ---------- public demo ----------
class DemoIn(BaseModel):
    url: str = Field(min_length=3, max_length=500)


class DemoChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=1000)


def client_ip(request: Request) -> str:
    return core_client_ip(request)


@demo.post("")
async def create_demo(body: DemoIn, request: Request):
    ip = client_ip(request)
    now = datetime.now(timezone.utc)
    if await db.demo_runs.count_documents({"ip": ip, "at": {"$gte": now - timedelta(hours=1)}}) >= DEMO_PER_HOUR:
        raise HTTPException(429, DEMO_LIMIT)
    run = await db.demo_runs.insert_one({"ip": ip, "at": now, "url": body.url[:500]})
    from leads import record
    await record("demo", request=request, key=f"demo:{run.inserted_id}", url=body.url)
    pages = await crawl(body.url, max_pages=6, deadline=20)
    if not pages:
        raise HTTPException(422, "We couldn't read that site. Try another address")
    host = bare(urlparse(normalize_url(body.url)).hostname or "")
    company = (pages[0].title.split("|")[0].split(" - ")[0].split(" \u2013 ")[0].strip() or host)[:80]
    did = "demo_" + secrets.token_urlsafe(12)
    await db.demo_bots.insert_one({"_id": did, "url": normalize_url(body.url), "company": company, "pages": [p.model_dump() for p in pages],
                                   "messages_used": 0, "history": [], "created_at": now, "expires_at": now + timedelta(hours=24)})
    return {"demo_id": did, "company": company, "name": "Robin", "pages_read": len(pages), "messages_left": DEMO_MAX_MESSAGES,
            "greeting": f"Hi, I'm Robin, the assistant for {company}. Ask me anything about them."}


@demo.post("/{demo_id}/chat")
async def demo_chat(demo_id: str, body: DemoChatIn):
    d = await db.demo_bots.find_one({"_id": demo_id})
    exp = d and d["expires_at"]
    if exp and exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if not d or exp < datetime.now(timezone.utc):
        raise HTTPException(410, "This demo has expired. Start a new one")
    d = await db.demo_bots.find_one_and_update({"_id": demo_id, "messages_used": {"$lt": DEMO_MAX_MESSAGES}}, {"$inc": {"messages_used": 1}})
    if not d:
        raise HTTPException(429, DEMO_SPENT)
    pages = [Page(**p) for p in d["pages"]]
    history = [Turn(**t) for t in d.get("history", [])]
    system, prompt = build_prompts("Robin", d["company"], "Friendly", pages, [], history, body.message.strip(), capture_leads=False)
    try:
        out = await answer("Claude Sonnet 5.5", system, prompt, "")
    except HTTPException:
        await db.demo_bots.update_one({"_id": demo_id}, {"$inc": {"messages_used": -1}})
        raise
    await db.demo_bots.update_one({"_id": demo_id}, {"$push": {"history": {"$each": [{"role": "visitor", "text": body.message.strip()}, {"role": "bot", "text": out["reply"]}]}}})
    return {"reply": out["reply"], "messages_left": DEMO_MAX_MESSAGES - d["messages_used"] - 1}


async def ensure_chatbot_indexes():
    await db.bots.create_index("public_id", unique=True)
    await db.bots.create_index("client_id", unique=True)
    await db.faqs.create_index("client_id")
    await db.conversations.create_index([("client_id", 1), ("month", 1)])
    await db.bot_leads.create_index("client_id")
    await db.demo_runs.create_index("at", expireAfterSeconds=7200)
    await db.demo_runs.create_index("ip")
    await db.demo_bots.create_index("expires_at", expireAfterSeconds=0)
