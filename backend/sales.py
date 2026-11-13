"""Sales ledger fed by Stripe webhooks, and the admin sales summary. Never calls Stripe."""
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from auth import require_admin
from core import db, IS_PROD, now_iso
from tool_catalog import BY_SLUG, BUNDLE, in_trial

router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(require_admin)])
TZ = ZoneInfo("America/Chicago")


def _iso(ts) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).isoformat() if ts else now_iso()


async def _upsert(_id: str, doc: dict):
    await db.payments.update_one({"_id": _id}, {"$set": doc | {"updated_at": now_iso()}, "$setOnInsert": {"recorded_at": now_iso()}}, upsert=True)


async def record_checkout(s: dict, uid: str):
    """One sale per completed checkout session. Its first invoice is the money (first month, plus done-for-you setup if chosen)."""
    live, cur = bool(s.get("livemode")), (s.get("currency") or "usd").lower()
    tool = (s.get("metadata") or {}).get("tool")
    await _upsert(f"sale:{s['id']}", {"kind": "sale", "client_id": uid, "tool": tool, "livemode": live, "currency": cur,
                                      "amount": s.get("amount_total") or 0, "created": _iso(s.get("created"))})
    if s.get("invoice"):
        await _upsert(f"inv:{s['invoice']}", {"kind": "payment", "client_id": uid, "tool": tool, "livemode": live, "currency": cur,
                                              "amount": s.get("amount_total") or 0, "created": _iso(s.get("created"))})


async def record_invoice_paid(inv: dict, uid):
    if not inv.get("id") or not (inv.get("amount_paid") or 0):
        return
    paid_at = (inv.get("status_transitions") or {}).get("paid_at") or inv.get("created")
    await _upsert(f"inv:{inv['id']}", {"kind": "payment", "client_id": uid, "livemode": bool(inv.get("livemode")),
                                       "currency": (inv.get("currency") or "usd").lower(), "amount": inv["amount_paid"], "created": _iso(paid_at)})


async def record_refunds(ch: dict, event_created=None):
    """Store each refund by its Stripe id; falls back to the charge's cumulative refunded amount."""
    base = {"kind": "refund", "charge": ch.get("id"), "livemode": bool(ch.get("livemode")), "currency": (ch.get("currency") or "usd").lower()}
    refunds = ((ch.get("refunds") or {}).get("data")) or []
    if refunds:
        for r in refunds:
            if r.get("status") in (None, "succeeded", "pending"):
                await _upsert(f"ref:{r['id']}", base | {"amount": r.get("amount") or 0, "created": _iso(r.get("created"))})
    elif ch.get("amount_refunded"):
        await _upsert(f"ref:charge:{ch['id']}", base | {"amount": ch["amount_refunded"], "created": _iso(event_created)})


async def record_failed_payment(inv: dict, uid):
    if not inv.get("id"):
        return
    await _upsert(f"fail:{inv['id']}", {"kind": "failed", "client_id": uid, "livemode": bool(inv.get("livemode")),
                                        "currency": (inv.get("currency") or "usd").lower(), "amount": inv.get("amount_due") or 0,
                                        "created": _iso(inv.get("created"))})


def _sub_amount(sub: dict):
    items = (sub.get("items") or {}).get("data") or []
    return (items[0].get("price") or {}).get("unit_amount") if items and isinstance(items[0].get("price"), dict) else None


async def record_cancel(uid: str, slug: str, sub: dict):
    """One cancellation per subscription, valued at the tool's monthly price (MRR lost)."""
    await _upsert(f"cancel:{sub['id']}", {"kind": "cancel", "client_id": uid, "tool": slug, "livemode": bool(sub.get("livemode")),
                                          "currency": "usd", "amount": _sub_amount(sub) or round(BY_SLUG[slug]["monthly"] * 100),
                                          "created": _iso(sub.get("ended_at") or sub.get("canceled_at"))})


def _month_start_utc(now: datetime) -> str:
    local = now.astimezone(TZ)
    return local.replace(day=1, hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc).isoformat()


async def _sum(q: dict) -> int:
    r = await db.payments.aggregate([{"$match": q}, {"$group": {"_id": None, "t": {"$sum": "$amount"}}}]).to_list(1)
    return r[0]["t"] if r else 0


def mrr_for(doc: dict, live: bool) -> int:
    """Cents per month from renewing paid tools, after the 3+ tool discount. Trial, comp, past due and cancelling excluded."""
    tools = (doc.get("tools") or {})
    paying = [s for s, e in tools.items() if s in BY_SLUG and e.get("status") == "active" and e.get("source") == "stripe"
              and bool(e.get("livemode")) == live and not in_trial(doc, s)]
    from pricing import own_effective_cents
    old_rule = len(paying) >= BUNDLE["min"]
    return sum(own_effective_cents(tools[s] if "discounted" in tools[s] else {**tools[s], "discounted": old_rule}, s) for s in paying)


class SalesSummary(BaseModel):
    total_sales: int
    revenue_cents: int
    month_cents: int
    mrr_cents: int
    currency: str = "usd"
    live_only: bool
    empty: bool
    month_start: str


async def sales_summary(now: datetime = None) -> SalesSummary:
    live = IS_PROD
    base = {"livemode": live, "currency": "usd"}
    start = _month_start_utc(now or datetime.now(timezone.utc))
    sales = await db.payments.count_documents(base | {"kind": "sale"})
    paid, refunded = await _sum(base | {"kind": "payment"}), await _sum(base | {"kind": "refund"})
    paid_m = await _sum(base | {"kind": "payment", "created": {"$gte": start}})
    ref_m = await _sum(base | {"kind": "refund", "created": {"$gte": start}})
    mrr = 0
    async for d in db.users.find({"role": "client", "disabled_at": {"$exists": False}, "tools": {"$exists": True}}, {"tools": 1, "trial": 1}):
        mrr += mrr_for(d, live)
    return SalesSummary(total_sales=sales, revenue_cents=paid - refunded, month_cents=paid_m - ref_m, mrr_cents=mrr,
                        live_only=live, empty=sales == 0 and paid == 0 and mrr == 0, month_start=start)


@router.get("/sales-summary", response_model=SalesSummary)
async def get_sales_summary():
    return await sales_summary()
