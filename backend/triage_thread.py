"""Support Triage threads: sent copies, customer answers that come back to support+<tag>@, and bounces of triage replies."""
import logging
import re
import uuid
from typing import Optional

from business import PUBLIC_BASE, profile_of, deliver
from core import db, now_iso
from mailer import MailError

logger = logging.getLogger("fieldwork.triage")
OOO_SUBJ = re.compile(r"^\s*(?:automatic reply|auto(?:matic)?[- ]?reply|out of (?:the )?office|away from (?:the )?office|on vacation)\b", re.I)
SENT, NOT_DELIVERED = "Sent", "Not delivered"


OOO_PREFIX = r"(?:automatic reply|auto(?:matic)?[- ]?reply|out of (?:the )?office(?: reply)?|autoreply)"


def base_subject(s: str) -> str:
    return re.sub(rf"^\s*(?:(?:re|aw|sv|fwd?|fw|{OOO_PREFIX})\s*:\s*)+", "", s or "", flags=re.I).strip().lower()


def real_id(mid: Optional[str]) -> bool:
    return bool(mid) and not mid.startswith(("nomid-", "seed-", "uid-"))


def thread_of(r: dict) -> list:
    """Entries in time order. A reply sent before thread view shows its stored draft as a labeled copy."""
    entries = list(r.get("thread") or [])
    if r.get("replied_at") and not any(e.get("legacy") for e in entries) and (r.get("reply_count") or 1) > sum(e["kind"] == "sent" for e in entries):
        entries.insert(0, legacy_entry(r))
    return entries


def legacy_entry(r: dict) -> dict:
    return {"id": "legacy", "kind": "sent", "legacy": True, "to": r.get("from_email"), "subject": r.get("reply_subject") or "",
            "text": r.get("legacy_text") if r.get("legacy_text") is not None else r.get("draft") or "", "message_id": r.get("reply_message_id"),
            "sent_at": r.get("replied_at"), "status": NOT_DELIVERED if r.get("legacy_bounce") else SENT, "reason": r.get("legacy_bounce")}


def marker_of(r: dict) -> Optional[str]:
    if r.get("new_reply"):
        return "New reply"
    sent = [e for e in thread_of(r) if e["kind"] == "sent"]
    if not sent:
        return None
    return NOT_DELIVERED if sent[-1].get("status") == NOT_DELIVERED else SENT


def reply_headers(r: dict) -> tuple:
    """(In-Reply-To id, headers) pointing at the customer's latest message so the customer sees one email thread."""
    entries = r.get("thread") or []
    theirs = [e["message_id"] for e in entries if e["kind"] == "answer" and real_id(e.get("message_id"))]
    latest = theirs[-1] if theirs else (r["message_id"] if real_id(r.get("message_id")) else None)
    if not latest:
        return None, {}
    chain = [r["message_id"]] if real_id(r.get("message_id")) else []
    chain += [e["message_id"] for e in entries if real_id(e.get("message_id"))]
    refs = " ".join([(r.get("references") or "").strip()] + [f"<{i}>" for i in dict.fromkeys(chain)]).strip()
    return latest, {"In-Reply-To": f"<{latest}>", "References": refs[-3900:]}


# ---------- customer answers ----------
def _ids(s: str) -> list:
    return re.findall(r"<([^>]+)>", s or "")


async def match_thread(doc: dict, m: dict) -> Optional[dict]:
    cid = doc["_id"]
    for ids in (_ids(m.get("in_reply_to")), list(reversed(_ids(m.get("references"))))):
        if not ids:
            continue
        r = await db.triage_msgs.find_one({"client_id": cid, "$or": [{"thread.message_id": {"$in": ids}}, {"reply_message_id": {"$in": ids}}]},
                                          sort=[("received_at", -1)])
        if r:
            return r
    if not re.match(rf"^\s*(?:{OOO_PREFIX}\s*:\s*)?(?:re|aw|sv)\s*:", m.get("subject") or "", re.I):
        return None
    want = base_subject(m["subject"])
    async for r in db.triage_msgs.find({"client_id": cid, "from_email": m["from_email"], "$or": [{"thread.kind": "sent"}, {"replied_at": {"$ne": None}}]},
                                       sort=[("received_at", -1)]).limit(50):
        if base_subject(r.get("subject")) == want:
            return r
    return None


async def attach_answer(doc: dict, r: dict, m: dict, ooo: bool) -> dict:
    from pymongo.errors import DuplicateKeyError
    from billing import record_usage
    from triage import SLUG, classify, over_cap
    try:
        await db.triage_answers.insert_one({"_id": f"{doc['_id']}:{m['message_id']}", "msg_id": r["_id"], "at": now_iso()})
    except DuplicateKeyError:
        return {"action": "duplicate"}
    entry = {"id": uuid.uuid4().hex, "kind": "answer", "from_email": m["from_email"], "from_name": m.get("from_name") or "", "subject": m.get("subject") or "",
             "text": m.get("body") or "", "message_id": m["message_id"], "received_at": m.get("received_at") or now_iso(), "at": now_iso(), "auto": ooo}
    if ooo:
        await db.triage_msgs.update_one({"_id": r["_id"]}, {"$push": {"thread": entry}, "$set": {"updated_at": now_iso()}})
        return {"action": "thread_reply", "id": r["_id"], "auto": True}
    upd = {"status": "Open", "new_reply": True, "updated_at": now_iso()}
    if await over_cap(doc):
        upd |= {"draft": "", "error": "This month's support email allowance is used up, so we couldn't draft an answer."}
    else:
        sent = [e for e in thread_of(r) if e["kind"] == "sent"]
        ctx = {"from_name": m.get("from_name") or "", "from_email": m["from_email"], "subject": m.get("subject") or r["subject"],
               "body": (f"{m.get('body') or '(no text)'}\n\nEarlier in this conversation, our last reply:\n{sent[-1]['text'] if sent else ''}"
                        f"\n\nTheir first email:\n{r.get('body') or ''}")[:6000]}
        c = await classify(doc, ctx, category=r.get("category") or None, force_reply=True)
        upd |= {"draft": c["draft"], "error": c.get("error"), "rule_used": c["rule_used"]}
        if not c.get("error"):
            await record_usage(doc, SLUG)
    await db.triage_msgs.update_one({"_id": r["_id"]}, {"$push": {"thread": entry}, "$set": upd})
    from replies import reply_of, tell_client
    who = m.get("from_name") or m["from_email"]
    await tell_client({**doc, "email": profile_of(doc).email or doc["email"]}, reply_of(m), kind="triage_reply", who=who, path=f"/portal/triage?open={r['_id']}", button="Open the conversation",
                      notice=f"{who} answered your reply. A new draft is ready in Support Triage.",
                      intro=f"{who} ({m['from_email']}) answered your reply about \"{r['subject'][:120]}\". It is in Support Triage with a new draft. "
                            "You can also reply to this email to answer them directly.")
    return {"action": "thread_reply", "id": r["_id"]}


# ---------- bounces ----------
def plain_reason(b: dict) -> str:
    s, t = b.get("status") or "", (b.get("reason") or "").lower()
    if s.startswith("5.1.1") or any(k in t for k in ("does not exist", "user unknown", "no such user", "address not found", "unknown user", "recipient not found")):
        return "The email address doesn't exist."
    if s.startswith(("5.1.2", "5.4.4")) or "domain not found" in t or "host not found" in t:
        return "The email domain doesn't exist or can't receive mail."
    if s.startswith("5.2.2") or "mailbox full" in t or "quota" in t:
        return "The customer's mailbox is full."
    if s.startswith("5.7") or "blocked" in t or "spam" in t or "policy" in t:
        return "The customer's email server blocked the message."
    if s.startswith("4"):
        return "The customer's email server couldn't accept it and gave up after retrying."
    return "The customer's email server refused the message."


async def bounce_reply(b: dict) -> bool:
    """Marks a bounced triage reply Not delivered, reopens the message and tells the client. A bounced BCC copy only notes the copy."""
    mid = b.get("message_id")
    if not mid:
        return False
    r = await db.triage_msgs.find_one({"$or": [{"thread.message_id": mid}, {"reply_message_id": mid}]})
    if not r:
        return False
    rcpt = (b.get("recipient") or "").lower()
    entry = next((e for e in r.get("thread") or [] if e.get("message_id") == mid and e["kind"] == "sent"), None)
    reason = plain_reason(b)
    if entry and entry.get("bcc") and rcpt == entry["bcc"].lower():
        await db.triage_msgs.update_one({"_id": r["_id"], "thread.id": entry["id"]}, {"$set": {"thread.$.copy_bounced": reason}})
        return True
    if entry:
        if entry.get("status") == NOT_DELIVERED:
            return True
        await db.triage_msgs.update_one({"_id": r["_id"], "thread.id": entry["id"]}, {"$set": {
            "thread.$.status": NOT_DELIVERED, "thread.$.reason": reason, "thread.$.bounce_detail": (b.get("reason") or "")[:300], "thread.$.bounced_at": now_iso()}})
    elif r.get("legacy_bounce"):
        return True
    else:
        await db.triage_msgs.update_one({"_id": r["_id"]}, {"$set": {"legacy_bounce": reason}})
    await db.triage_msgs.update_one({"_id": r["_id"]}, {"$set": {"status": "Open", "updated_at": now_iso()}})
    doc = await db.users.find_one({"_id": r["client_id"]})
    if doc:
        await tell_bounce(doc, r, reason, (entry or {}).get("id") or "legacy")
    return True


async def tell_bounce(doc: dict, r: dict, reason: str, key: str):
    from trial import branded_email
    who = r.get("from_name") or r["from_email"]
    what = "email" if r.get("outbound") else "reply"
    html, text = branded_email("Not delivered", f"Your {what} to {who} was not delivered", doc.get("name") or "",
                               [f"Your Support Triage {what} to {who} ({r['from_email']}) about \"{r['subject'][:120]}\" was not delivered.", f"Reason: {reason}",
                                "We moved the message back to Open. Check the address, then send it again or contact them another way."],
                               ("Open the message", f"{PUBLIC_BASE}/portal/triage?open={r['_id']}"))
    try:
        await deliver(to=profile_of(doc).email or doc["email"], subject=f"Your {what} to {who} was not delivered"[:200], html=html, text=text,
                      idempotency_key=f"triage-bounce-{r['_id']}-{key}")
    except MailError as e:
        logger.warning("Bounce notice not sent: %s", e)
