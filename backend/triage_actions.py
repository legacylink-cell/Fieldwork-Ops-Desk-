"""Support Triage guided replies (notes rewrite, answer filling, reply rules) and inbox actions (close, delete to 30-day trash, restore, tidy up)."""
import asyncio
import logging
import re
import uuid
from datetime import datetime, timezone
from typing import List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from billing import record_usage
from business import profile_of
from core import db, now_iso, undash
from tools import voiced_json, SELF_REF
from triage import (SLUG, CATEGORIES, NO_REPLY, POINT, MsgOut, out, owned, triage_client, settings_of, rules_of, rules_text, used_rule,
                    biz_of, ground, classify, over_cap, auto_reason)

logger = logging.getLogger("fieldwork.triage")
router = APIRouter(prefix="/api/portal/triage", tags=["triage"])
REWRITE_FAIL = "Could not rewrite the reply. Your draft is unchanged. Try again."
FILL_FAIL = "Could not fill in the answers. Your draft is unchanged. Try again."
RULE_MAX = 1000


def _plural(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


async def _voiced(doc: dict, system: str, prompt: str, fail: str) -> str:
    try:
        j = await asyncio.wait_for(voiced_json(doc, system, prompt, timeout=18, business=profile_of(doc).business_name), timeout=30)
    except Exception as e:
        logger.warning("Triage guided reply failed: %s", e)
        raise HTTPException(503, fail)
    draft = undash(str(j.get("draft") or "")).strip()[:6000]
    if not draft or SELF_REF.search(draft):
        raise HTTPException(503, fail)
    return draft


def _email(r: dict) -> str:
    return f"Email from {r.get('from_name') or r['from_email']} <{r['from_email']}>\nSubject: {r['subject']}\n\"\"\"{(r.get('body') or '')[:6000]}\"\"\""


# ---------- guided replies ----------
class RewriteIn(BaseModel):
    notes: str = Field(min_length=1, max_length=2000)


@router.post("/messages/{mid}/rewrite", response_model=MsgOut)
async def rewrite(mid: str, body: RewriteIn, doc: dict = Depends(triage_client)):
    r = await owned(mid, doc["_id"])
    notes = body.notes.strip()
    if not notes:
        raise HTTPException(422, "Tell us what you want to say first.")
    rules = await rules_of(doc)
    cat = r.get("category") or "Other"
    system = ("You write a small business's reply to a customer email, in the business's voice. The owner's notes say what the reply must say. "
              "Include every point in the notes, as natural sentences. Use only facts from the notes, the email and the business details. Add no "
              "other promises, prices, dates, policies, discounts or contact details. If the notes conflict with a saved rule, follow the notes. "
              "Do not add [To confirm] placeholders. Never mention being "
              "an AI. Never use em dashes or en dashes. Reply with one JSON object only.")
    prompt = (f"{biz_of(doc)}\n\n{_email(r)}\n\nThe owner's notes for this reply:\n\"\"\"{notes}\"\"\"{rules_text(rules, cat)}\n\n"
              'Reply as: {"draft": "the full reply email body, with greeting and sign-off"}')
    draft = await _voiced(doc, system, prompt, REWRITE_FAIL)
    draft = ground(draft, "\n".join([biz_of(doc), r["subject"], r.get("body") or "", notes, rules.get(cat) or ""]))
    await db.triage_msgs.update_one({"_id": mid}, {"$set": {"draft": draft, "notes": notes, "error": None, "rule_used": used_rule(rules, cat),
                                                            "draft_source": "rewrite", "updated_at": now_iso()}})
    return out(await owned(mid, doc["_id"]))


class Answer(BaseModel):
    n: int = Field(ge=1, le=50)
    answer: str = Field(max_length=1000)


class FillIn(BaseModel):
    draft: str = Field(min_length=1, max_length=8000)
    answers: List[Answer] = Field(min_length=1, max_length=50)


def numbered(draft: str) -> tuple:
    pts, i = [], 0

    def sub(m):
        nonlocal i
        i += 1
        pts.append((m.group(1) or "detail").strip())
        return f"[[{i}: {pts[-1]}]]"
    return POINT.sub(sub, draft), pts


@router.post("/messages/{mid}/fill", response_model=MsgOut)
async def fill(mid: str, body: FillIn, doc: dict = Depends(triage_client)):
    r = await owned(mid, doc["_id"])
    text, pts = numbered(body.draft)
    given = {a.n: a.answer.strip() for a in body.answers if a.answer.strip() and a.n <= len(pts)}
    if not given:
        raise HTTPException(422, "Type at least one answer first.")
    system = ("You finish a reply email draft. It has numbered placeholders like [[1: what is needed]]. The owner answered some of them. Write each "
              "answer into the reply in place of its placeholder as natural sentences that read well, adjusting nearby words only as needed. Keep "
              "every unanswered placeholder exactly as written. Change nothing else and add no new facts. Never use em dashes or en dashes. "
              "Reply with one JSON object only.")
    answers = "\n".join(f"[[{n}: {pts[n - 1]}]] -> {a}" for n, a in sorted(given.items()))
    prompt = f"{_email(r)}\n\nDraft:\n\"\"\"{text}\"\"\"\n\nAnswers:\n{answers}\n\n" + 'Reply as: {"draft": "the finished reply"}'
    draft = await _voiced(doc, system, prompt, FILL_FAIL)
    for n, a in given.items():
        draft = draft.replace(f"[[{n}: {pts[n - 1]}]]", a)
    draft = re.sub(r"\[\[\d+:\s*([^\]]*)\]\]", r"[To confirm: \1]", draft)
    draft = ground(draft, "\n".join([biz_of(doc), r["subject"], r.get("body") or "", body.draft, *given.values()]))
    await db.triage_msgs.update_one({"_id": mid}, {"$set": {"draft": draft, "error": None, "draft_source": "fill", "updated_at": now_iso()}})
    return out(await owned(mid, doc["_id"]))


@router.post("/messages/{mid}/needs-reply", response_model=MsgOut)
async def needs_reply(mid: str, doc: dict = Depends(triage_client)):
    r = await owned(mid, doc["_id"])
    if await over_cap(doc):
        raise HTTPException(422, "This month's support email allowance is used up, so we can't draft a reply.")
    c = await classify(doc, r, force_reply=True)
    if c.get("error"):
        raise HTTPException(503, "Could not draft a reply. The message is unchanged. Try again.")
    await db.triage_msgs.update_one({"_id": mid}, {"$set": {"status": "Open", "needs_reply": True, "auto": False, "processed": True, "category": c["category"],
                                                            "priority": c["priority"], "summary": c["summary"], "draft": c["draft"], "error": None,
                                                            "rule_used": c["rule_used"], "updated_at": now_iso()}})
    await record_usage(doc, SLUG)
    return out(await owned(mid, doc["_id"]))


# ---------- reply rules ----------
class RulesOut(BaseModel):
    categories: List[str]
    rules: dict
    max_length: int = RULE_MAX


class RuleIn(BaseModel):
    category: Literal["Urgent", "Billing", "Question", "Complaint", "Sales lead", "Other"]
    text: str = Field(max_length=RULE_MAX)


@router.get("/rules", response_model=RulesOut)
async def get_rules(doc: dict = Depends(triage_client)):
    return RulesOut(categories=CATEGORIES, rules=await rules_of(doc))


@router.put("/rules", response_model=RulesOut)
async def put_rule(body: RuleIn, doc: dict = Depends(triage_client)):
    await settings_of(doc)
    await db.triage_settings.update_one({"_id": doc["_id"]}, {"$set": {f"rules.{body.category}": undash(body.text.strip()), "rules_updated_at": now_iso()}})
    return await get_rules(doc)


# ---------- list actions ----------
class BulkIn(BaseModel):
    ids: List[str] = Field(min_length=1, max_length=500)
    action: Literal["close", "undo_close", "reopen", "delete"]


class BulkOut(BaseModel):
    done: List[str]
    failed: List[str]
    message: str


@router.post("/messages/bulk", response_model=BulkOut)
async def bulk(body: BulkIn, doc: dict = Depends(triage_client)):
    ids = list(dict.fromkeys(body.ids))
    rows = await db.triage_msgs.find({"_id": {"$in": ids}, "client_id": doc["_id"]}).to_list(None)
    if not rows:
        raise HTTPException(404, "Message not found")
    found, at = {r["_id"] for r in rows}, now_iso()
    done = []
    if body.action == "delete":
        batch, when = uuid.uuid4().hex, datetime.now(timezone.utc)
        label = f"Support Triage: {_plural(len(rows), 'message')} deleted by {doc.get('company') or doc['email']}"
        await db.trash.insert_many([{"_id": uuid.uuid4().hex, "coll": "triage_msgs", "doc": r, "batch": batch, "deleted_at": when, "mode": "client_delete",
                                     "by": doc["email"], "label": label, "client_id": doc["_id"]} for r in rows])
        res = await db.triage_msgs.delete_many({"_id": {"$in": list(found)}, "client_id": doc["_id"]})
        done = list(found) if res.deleted_count == len(found) else [i for i in found if not await db.triage_msgs.find_one({"_id": i}, {"_id": 1})]
        msg = f"Moved {_plural(len(done), 'message')} to the trash."
    else:
        for r in rows:
            if body.action == "close":
                upd = {"status": "Done", "prev_status": r.get("status") or "Open"} if r.get("status") != "Done" else {}
            elif body.action == "undo_close":
                upd = {"status": r.get("prev_status") or "Open"} if r.get("status") == "Done" else {}
            else:
                upd = {"status": "Open"}
            if upd:
                await db.triage_msgs.update_one({"_id": r["_id"], "client_id": doc["_id"]}, {"$set": {**upd, "updated_at": at}})
            done.append(r["_id"])
        msg = {"close": f"{len(done)} closed", "undo_close": f"{_plural(len(done), 'message')} back", "reopen": f"{len(done)} reopened"}[body.action]
    return BulkOut(done=done, failed=[i for i in ids if i not in done], message=msg)


class TrashRow(BaseModel):
    id: str
    subject: str
    from_name: str
    from_email: str
    status: str
    deleted_at: str


@router.get("/trash", response_model=List[TrashRow])
async def trash(doc: dict = Depends(triage_client)):
    rows = await db.trash.find({"client_id": doc["_id"], "coll": "triage_msgs"}).sort("deleted_at", -1).to_list(500)
    return [TrashRow(id=t["doc"]["_id"], subject=t["doc"].get("subject") or "", from_name=t["doc"].get("from_name") or "",
                     from_email=t["doc"].get("from_email") or "", status=t["doc"].get("status") or "Open",
                     deleted_at=t["deleted_at"].isoformat() if isinstance(t["deleted_at"], datetime) else str(t["deleted_at"])) for t in rows]


class RestoreIn(BaseModel):
    ids: List[str] = Field(min_length=1, max_length=500)


@router.post("/trash/restore", response_model=BulkOut)
async def restore(body: RestoreIn, doc: dict = Depends(triage_client)):
    """Never drops a trash entry it couldn't put back."""
    entries = await db.trash.find({"client_id": doc["_id"], "coll": "triage_msgs", "doc._id": {"$in": body.ids}}).to_list(None)
    if not entries:
        raise HTTPException(404, "Nothing in the trash for that message. It may have passed 30 days.")
    done = []
    for e in entries:
        if e["doc"].get("client_id") != doc["_id"]:
            continue
        try:
            await db.triage_msgs.insert_one(e["doc"])
        except Exception:
            if not await db.triage_msgs.find_one({"_id": e["doc"]["_id"], "client_id": doc["_id"]}, {"_id": 1}):
                continue
        await db.trash.delete_one({"_id": e["_id"]})
        done.append(e["doc"]["_id"])
    return BulkOut(done=done, failed=[i for i in body.ids if i not in done], message=f"Restored {_plural(len(done), 'message')}.")


# ---------- one-time tidy up of automated mail received before this phase ----------
async def tidy_candidates(doc: dict) -> list:
    rows = await db.triage_msgs.find({"client_id": doc["_id"], "status": "Open", "needs_reply": {"$ne": True}},
                                     {"from_email": 1, "from_name": 1, "subject": 1, "body": 1}).to_list(5000)
    return [(r["_id"], why) for r in rows if (why := auto_reason(r))]


class TidyOut(BaseModel):
    count: int
    closed: int = 0
    message: Optional[str] = None


@router.get("/tidy", response_model=TidyOut)
async def get_tidy(doc: dict = Depends(triage_client)):
    if (await settings_of(doc)).get("tidied_at"):
        return TidyOut(count=0)
    return TidyOut(count=len(await tidy_candidates(doc)))


@router.post("/tidy", response_model=TidyOut)
async def do_tidy(doc: dict = Depends(triage_client)):
    """Runs only on the client's click. Moves existing automated messages to No reply needed, keeping the earlier status."""
    if (await settings_of(doc)).get("tidied_at"):
        return TidyOut(count=0, message="Already tidied.")
    at, n = now_iso(), 0
    for mid, why in await tidy_candidates(doc):
        res = await db.triage_msgs.update_one({"_id": mid, "client_id": doc["_id"], "status": "Open"},
                                              {"$set": {"status": NO_REPLY, "prev_status": "Open", "auto_reason": why, "tidied_at": at, "updated_at": at}})
        n += res.modified_count
    await db.triage_settings.update_one({"_id": doc["_id"]}, {"$set": {"tidied_at": at, "tidied_count": n}})
    return TidyOut(count=0, closed=n, message=f"{_plural(n, 'automated message')} moved to No reply needed.")
