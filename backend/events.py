"""Small append-only counters for the KPI dashboard. Never raise: counting must not break the real action."""
import logging
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from core import db, now_iso

logger = logging.getLogger("fieldwork.events")
TZ = ZoneInfo("America/Chicago")


def day_key(dt: datetime = None) -> str:
    return (dt or datetime.now(timezone.utc)).astimezone(TZ).strftime("%Y-%m-%d")


async def note(kind: str, **fields):
    try:
        await db.kpi_events.insert_one({"kind": kind, "at": now_iso(), **fields})
    except Exception:
        logger.exception("Couldn't record %s event", kind)


async def count_mail(ok: bool):
    try:
        await db.mail_stats.update_one({"_id": day_key()}, {"$inc": {"sent" if ok else "failed": 1}}, upsert=True)
    except Exception:
        logger.exception("Couldn't count a send")
