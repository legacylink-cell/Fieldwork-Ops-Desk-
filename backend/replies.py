"""Customer replies that come back through a tool's plus address: dedupe, then notify the client and forward the reply."""
import logging
import uuid

from pymongo.errors import DuplicateKeyError

from business import PUBLIC_BASE
from core import db, now_iso
from mailer import send_email, MailError

logger = logging.getLogger("fieldwork.replies")


def reply_of(m: dict) -> dict:
    return {"from": m["from_email"], "name": m.get("from_name") or "", "subject": (m.get("subject") or "")[:300],
            "text": (m.get("body") or "")[:5000], "at": now_iso()}


async def first_time(coll: str, message_id: str, **ref) -> bool:
    try:
        await db[coll].insert_one({"_id": message_id, **ref, "at": now_iso()})
        return True
    except DuplicateKeyError:
        return False


async def tell_client(doc: dict, reply: dict, *, kind: str, who: str, notice: str, intro: str, path: str, button: str):
    """Portal notice plus the full reply forwarded to the client, who can answer by replying to it."""
    await db.notifications.insert_one({"_id": uuid.uuid4().hex, "client_id": doc["_id"], "kind": kind, "read": False,
                                       "created_at": now_iso(), "text": notice, "link": path})
    from trial import branded_email
    paras = [intro, f"Their reply:\n\n{reply['text'] or '(no text)'}"]
    html, text = branded_email("Customer reply", f"Reply from {who}", doc.get("name") or "", paras, (button, f"{PUBLIC_BASE}{path}"))
    try:
        await send_email(to=doc["email"], subject=f"Reply from {who}: {reply['subject']}"[:300], html=html, text=text, reply_to=reply["from"])
    except MailError as e:
        logger.warning("Reply forward not sent: %s", e)
