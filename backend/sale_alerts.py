import os
import asyncio
import logging

from pymongo.errors import DuplicateKeyError

from core import db, now_iso
from tool_catalog import BY_SLUG

logger = logging.getLogger("fieldwork.sales")
_tasks: set = set()


def _money(cents) -> str:
    return f"${(cents or 0) / 100:,.2f}".replace(".00", "")


def build_alert(s: dict, doc: dict, first: bool) -> tuple:
    from trial import branded_email
    slug = (s.get("metadata") or {}).get("tool")
    tool = BY_SLUG.get(slug, {}).get("name", slug or "a tool")
    company = doc.get("company") or doc.get("name") or doc.get("email")
    live = bool(s.get("livemode"))
    subject = (f"Your first Fieldwork sale: {tool} for {company}" if first else f"New sale: {tool} for {company}")
    subject = subject if live else f"[TEST] {subject}"
    discount = (s.get("total_details") or {}).get("amount_discount") or 0
    base = os.environ["PUBLIC_BASE_URL"].rstrip("/")
    paras = [f"Customer: {doc.get('name') or 'not given'}",
             f"Email: {doc.get('email')}",
             f"Company: {company}",
             f"Tool bought: {tool}",
             f"Setup: {'Done-for-you, Fieldwork sets it up (book the setup call)' if (s.get('metadata') or {}).get('setup') == 'dfy' else 'Self-setup, free'}",
             f"Amount charged: {_money(s.get('amount_total'))}",
             f"Discount applied: {_money(discount) if discount else 'none'}"]
    if not live:
        paras.append("This was a test-mode checkout. No real money moved.")
    html, text = branded_email("First sale" if first else "New sale", f"{tool} for {company}", "", paras,
                               button=("Open this client in admin", f"{base}/admin/clients/{doc['_id']}"))
    return subject, html, text


async def sale_alert(s: dict, doc: dict) -> bool:
    """Once per Stripe checkout session (also across webhook re-deliveries). Stripe-paid tools only, never comps."""
    slug = (s.get("metadata") or {}).get("tool")
    if not doc or not slug or ((doc.get("tools") or {}).get(slug) or {}).get("source") != "stripe":
        return False
    live = bool(s.get("livemode"))
    try:
        await db.sale_alerts.insert_one({"_id": s["id"], "client_id": doc["_id"], "tool": slug, "live": live, "at": now_iso()})
    except DuplicateKeyError:
        return False
    first = live and await db.sale_alerts.count_documents({"live": True}) == 1
    subject, html, text = build_alert(s, doc, first)
    task = asyncio.create_task(_send(s["id"], subject, html, text))
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)
    return True


async def _send(sid: str, subject: str, html: str, text: str):
    from mailer import send_email, MailError
    for i, delay in enumerate((0, 10, 60)):
        await asyncio.sleep(delay)
        try:
            mid = await send_email(to=os.environ["OWNER_ADMIN_EMAIL"], subject=subject, html=html, text=text,
                                   priority="auth", idempotency_key=f"sale-{sid}")
            await db.sale_alerts.update_one({"_id": sid}, {"$set": {"message_id": mid, "subject": subject}})
            return
        except MailError as e:
            if not e.transient or i == 2:
                logger.error("Sale alert not sent for %s: %s", sid, e)
                await db.sale_alerts.update_one({"_id": sid}, {"$set": {"error": str(e)[:200]}})
                return
