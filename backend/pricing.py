"""Admin pricing. Stored prices are the source of truth: seeded from tool_catalog.py only where missing, loaded into the
in-memory catalog on start and every minute, and changed only through /api/admin/pricing/apply (Stripe first, all or nothing)."""
import asyncio
import logging
import re
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Literal, Optional

import stripe
from dateutil.relativedelta import relativedelta
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from auth import require_admin
from core import db, now_iso
from tool_catalog import BUNDLE, BY_SLUG, BUILT, TOOLS, monthly_lookup, setup_lookup

logger = logging.getLogger("fieldwork.pricing")
router = APIRouter(prefix="/api/admin/pricing", tags=["admin"])
DEFAULTS = {t["slug"]: {"setup": t["setup"], "monthly": t["monthly"]} for t in TOOLS}
BUNDLE_DEFAULT = dict(BUNDLE)
PAYING = ("active", "canceling", "payment_issue")
_baseline: dict = {}


async def load_pricing() -> dict:
    """Additive: only fields with no stored value are written. Then the in-memory catalog takes the stored values."""
    doc = await db.pricing.find_one({"_id": "current"}) or {}
    sets = {}
    for slug, d in DEFAULTS.items():
        for k in ("setup", "monthly"):
            if ((doc.get("tools") or {}).get(slug) or {}).get(k) is None:
                sets[f"tools.{slug}.{k}"] = d[k]
    for k, v in BUNDLE_DEFAULT.items():
        if (doc.get("bundle") or {}).get(k) is None:
            sets[f"bundle.{k}"] = v
    if sets:
        await db.pricing.update_one({"_id": "current"}, {"$set": sets, "$setOnInsert": {"created_at": now_iso()}}, upsert=True)
        doc = await db.pricing.find_one({"_id": "current"})
    for t in TOOLS:
        v = doc["tools"].get(t["slug"]) or {}
        t["setup"], t["monthly"] = int(v.get("setup", t["setup"])), int(v.get("monthly", t["monthly"]))
    BUNDLE.update({k: doc["bundle"][k] for k in ("coupon", "percent", "min")})
    base = {}
    async for h in db.pricing_history.find({}, {"changes": 1}).sort("at", 1):
        for c in h.get("changes") or []:
            key = c["slug"] if c["kind"] == "monthly" else ("percent" if c["kind"] == "percent" else None)
            if key and key not in base:
                base[key] = c["old"]
    _baseline.clear()
    _baseline.update(base)
    return doc


async def pricing_loop():
    while True:
        await asyncio.sleep(60)
        try:
            await load_pricing()
        except Exception:  # noqa: BLE001
            logger.exception("Pricing reload failed")


def legacy_monthly(slug: str) -> int:
    """For subscriptions saved before we stored their own amount: the price in effect before the first admin change."""
    return int(_baseline.get(slug, BY_SLUG[slug]["monthly"]))


def coupon_pct(e: dict) -> int:
    m = re.match(r"fw_bundle_(\d+)", e.get("coupon") or "")
    return int(m.group(1)) if m else int(_baseline.get("percent", BUNDLE["percent"]))


def own_monthly_cents(e: dict, slug: str) -> int:
    return int(e.get("monthly_amount") or legacy_monthly(slug) * 100)


def own_effective_cents(e: dict, slug: str) -> int:
    amt = own_monthly_cents(e, slug)
    return round(amt * (100 - coupon_pct(e)) / 100) if e.get("discounted") else amt


# ---------- admin API ----------
class ToolIn(BaseModel):
    setup: Optional[int] = Field(default=None, ge=0, le=1_000_000)
    monthly: Optional[int] = Field(default=None, ge=1, le=100_000)


class ChangeIn(BaseModel):
    tools: Dict[str, ToolIn] = Field(default_factory=dict)
    bundle_percent: Optional[int] = Field(default=None, ge=0, le=50)
    bundle_min: Optional[int] = Field(default=None, ge=2, le=11)
    choice: Literal["keep", "move"] = "keep"
    notice_days: int = Field(default=30, ge=30, le=90)
    confirm: str = Field(default="", max_length=40)


def diff(body: ChangeIn) -> list:
    out = []
    for slug, v in body.tools.items():
        if slug not in BY_SLUG:
            raise HTTPException(422, f"Unknown tool: {slug}")
        for k in ("setup", "monthly"):
            new = getattr(v, k)
            if new is not None and new != BY_SLUG[slug][k]:
                out.append({"kind": k, "slug": slug, "name": BY_SLUG[slug]["name"], "old": BY_SLUG[slug][k], "new": new})
    for k, f in (("percent", "bundle_percent"), ("min", "bundle_min")):
        new = getattr(body, f)
        if new is not None and new != BUNDLE[k]:
            out.append({"kind": k, "slug": "", "name": "Multi-tool discount" if k == "percent" else "Discount threshold", "old": BUNDLE[k], "new": new})
    return out


def stripe_mode() -> str:
    from stripe_bootstrap import STATUS
    return STATUS.get("mode") or "test"


async def subscribers(slug: Optional[str] = None, discounted: bool = False) -> list:
    """(client doc, slug, entitlement) for renewing Stripe subscriptions in the current Stripe mode."""
    live = stripe_mode() == "live"
    out = []
    async for u in db.users.find({"role": "client"}, {"tools": 1, "email": 1, "name": 1, "company": 1}):
        for s, e in (u.get("tools") or {}).items():
            if not isinstance(e, dict) or e.get("source") != "stripe" or e.get("status") not in PAYING or bool(e.get("livemode")) != live:
                continue
            if (slug and s != slug) or (discounted and not e.get("discounted")) or s not in BY_SLUG:
                continue
            out.append((u, s, e))
    return out


async def affected_of(c: dict) -> list:
    if c["kind"] == "monthly":
        return [x for x in await subscribers(c["slug"]) if x[2].get("status") == "active"]
    if c["kind"] == "percent":
        return [x for x in await subscribers(discounted=True) if x[2].get("status") == "active"]
    return []


def new_cents(c: dict, e: dict, slug: str) -> int:
    if c["kind"] == "monthly":
        amt = c["new"] * 100
        return round(amt * (100 - coupon_pct(e)) / 100) if e.get("discounted") else amt
    return round(own_monthly_cents(e, slug) * (100 - c["new"]) / 100)


class PreviewRow(BaseModel):
    kind: str
    slug: str
    name: str
    old: int
    new: int
    stripe_create: List[str]
    stripe_retire: List[str]
    paying_clients: int
    affected_if_moved: int
    revenue_keep_cents: int
    revenue_move_cents: int
    note: str


class PreviewOut(BaseModel):
    rows: List[PreviewRow]
    mode: str
    needs_typed_confirm: bool


async def build_preview(changes: list) -> list:
    rows = []
    for c in changes:
        lk = {"monthly": monthly_lookup, "setup": setup_lookup}.get(c["kind"])
        create, retire, note = [], [], ""
        if lk:
            create, retire = [f"{lk(c['slug'])} at ${c['new']}"], [f"{lk(c['slug'])} at ${c['old']}"]
        if c["kind"] == "percent":
            create = [f"coupon fw_bundle_{c['new']} ({c['new']}% off monthly)"]
            note = "Existing discounts keep their current coupon unless you move them."
        if c["kind"] == "setup":
            note = "Setup fees apply to new purchases only. Nobody existing is affected."
        if c["kind"] == "min":
            note = "Applies to new checkouts, and to an existing client the next time their tool count changes."
        pend = await db.price_changes.count_documents({"status": "scheduled", "effective_at": {"$gt": now_iso()},
                                                       **({"slug": c["slug"]} if c["slug"] else {"kind": "percent"})})
        if pend:
            note = (note + " " if note else "") + f"{pend} scheduled change{'s are' if pend != 1 else ' is'} still pending here. If you're undoing a change, cancel those under Scheduled changes."
        paying = len(await subscribers(c["slug"])) if c["kind"] in ("monthly", "setup") else len(await subscribers(discounted=c["kind"] == "percent"))
        aff = await affected_of(c)
        move = sum(new_cents(c, e, s) - own_effective_cents(e, s) for _, s, e in aff)
        rows.append(PreviewRow(kind=c["kind"], slug=c["slug"], name=c["name"], old=c["old"], new=c["new"], stripe_create=create, stripe_retire=retire,
                               paying_clients=paying, affected_if_moved=len(aff), revenue_keep_cents=0, revenue_move_cents=move, note=note))
    return rows


class StateOut(BaseModel):
    tools: list
    bundle_percent: int
    bundle_min: int
    mode: str
    history: list
    scheduled: int


@router.get("", response_model=StateOut, dependencies=[Depends(require_admin)])
async def state():
    tools = [{"slug": t["slug"], "name": t["name"], "setup": t["setup"], "monthly": t["monthly"], "paying": len(await subscribers(t["slug"]))} for t in BUILT]
    hist = [{k: v for k, v in h.items() if k != "_id"} async for h in db.pricing_history.find().sort("at", -1).limit(50)]
    sched = await db.price_changes.count_documents({"status": "scheduled", "effective_at": {"$gt": now_iso()}})
    return StateOut(tools=tools, bundle_percent=BUNDLE["percent"], bundle_min=BUNDLE["min"], mode=stripe_mode(), history=hist, scheduled=sched)


@router.post("/preview", response_model=PreviewOut, dependencies=[Depends(require_admin)])
async def preview(body: ChangeIn):
    changes = diff(body)
    if not changes:
        raise HTTPException(422, "Nothing changed. Edit a price first.")
    return PreviewOut(rows=await build_preview(changes), mode=stripe_mode(), needs_typed_confirm=stripe_mode() == "live")


# ---------- Stripe ----------
async def _s(fn, *a, **kw):
    return await asyncio.to_thread(fn, *a, **kw)


def switch_date(period_end: int, notice_days: int) -> datetime:
    """First renewal on or after the notice period ends."""
    d, target = datetime.fromtimestamp(period_end, timezone.utc), datetime.now(timezone.utc) + timedelta(days=notice_days)
    n = 0
    while d + relativedelta(months=n) < target:
        n += 1
    return d + relativedelta(months=n)


async def _schedule(sub_id: str, new_price: Optional[str], new_coupon: Optional[str], notice_days: int) -> tuple:
    from billing import _period_end
    sub = await _s(stripe.Subscription.retrieve, sub_id)
    if sub.get("schedule"):
        raise RuntimeError(f"Subscription {sub_id} already has a scheduled change. Wait until it takes effect.")
    when = switch_date(_period_end(sub), notice_days)
    sched = await _s(stripe.SubscriptionSchedule.create, from_subscription=sub_id)
    ph = sched["phases"][0]
    item = ph["items"][0]
    price = item["price"] if isinstance(item["price"], str) else item["price"]["id"]
    disc = [{"coupon": d["coupon"] if isinstance(d["coupon"], str) else d["coupon"]["id"]} for d in (ph.get("discounts") or []) if d.get("coupon")]
    p1 = {"items": [{"price": price, "quantity": item.get("quantity") or 1}], "start_date": ph["start_date"], "end_date": int(when.timestamp())}
    p2 = {"items": [{"price": new_price or price, "quantity": item.get("quantity") or 1}], "duration": {"interval": "month", "interval_count": 1}}
    if disc:
        p1["discounts"] = disc
    if new_coupon or disc:
        p2["discounts"] = [{"coupon": new_coupon}] if new_coupon else disc
    await _s(stripe.SubscriptionSchedule.modify, sched["id"], end_behavior="release", proration_behavior="none", phases=[p1, p2])
    return sched["id"], when


async def stripe_apply(changes: list, move: bool, notice_days: int) -> dict:
    from stripe_bootstrap import _products_by_meta, permission_message
    made, coupon, scheds, moved = [], None, [], []
    try:
        products = await _products_by_meta()
        for c in changes:
            if c["kind"] not in ("monthly", "setup"):
                continue
            lk = (monthly_lookup if c["kind"] == "monthly" else setup_lookup)(c["slug"])
            prod = products.get((c["slug"], c["kind"]))
            if not prod:
                raise RuntimeError(f"Stripe has no {c['kind']} product for {c['name']}. Run the Stripe setup check first.")
            old = (await _s(stripe.Price.list, lookup_keys=[lk], active=True, limit=1)).data
            extra = {"recurring": {"interval": "month"}} if c["kind"] == "monthly" else {}
            p = await _s(stripe.Price.create, product=prod.id, unit_amount=c["new"] * 100, currency="usd", metadata={"fieldwork_price": lk}, **extra)
            made.append({"lk": lk, "new": p.id, "old": old[0].id if old else None, "slug": c["slug"], "kind": c["kind"]})
        pc = next((c for c in changes if c["kind"] == "percent"), None)
        if pc:
            cid = f"fw_bundle_{pc['new']}_{datetime.now(timezone.utc):%Y%m%d%H%M%S}"
            monthly_ids = [p.id for (s, k), p in products.items() if k == "monthly" and s in BY_SLUG]
            await _s(stripe.Coupon.create, id=cid, name=f"Multi-tool discount: {pc['new']}% off monthly", percent_off=pc["new"],
                     duration="forever", applies_to={"products": monthly_ids})
            coupon = cid
        if move:
            for c in changes:
                if c["kind"] not in ("monthly", "percent"):
                    continue
                price = next((m["new"] for m in made if m["slug"] == c["slug"] and m["kind"] == "monthly"), None)
                for u, s, e in await affected_of(c):
                    sid, when = await _schedule(e["sub_id"], price if c["kind"] == "monthly" else None, coupon if c["kind"] == "percent" else None, notice_days)
                    scheds.append(sid)
                    moved.append({"client_id": u["_id"], "email": u["email"], "name": u.get("name") or "", "slug": s, "sub_id": e["sub_id"],
                                  "schedule_id": sid, "kind": c["kind"], "old_cents": own_effective_cents(e, s), "new_cents": new_cents(c, e, s),
                                  "effective_at": when.isoformat()})
        for m in made:
            await _s(stripe.Price.modify, m["new"], lookup_key=m["lk"], transfer_lookup_key=True)
            m["transferred"] = True
            if m["old"]:
                await _s(stripe.Price.modify, m["old"], active=False)
    except Exception as e:  # noqa: BLE001
        await _rollback(made, coupon, scheds)
        reason = permission_message(e) if isinstance(e, stripe.error.StripeError) else None
        raise HTTPException(409, f"Stripe refused the change, so nothing was changed: {reason or getattr(e, 'user_message', None) or str(e)}")
    return {"prices": made, "coupon": coupon, "moved": moved}


async def _rollback(made, coupon, scheds):
    for sid in scheds:
        try:
            await _s(stripe.SubscriptionSchedule.release, sid)
        except Exception:  # noqa: BLE001
            logger.exception("Rollback: release %s", sid)
    for m in made:
        try:
            if m.get("transferred") and m["old"]:
                await _s(stripe.Price.modify, m["old"], active=True, lookup_key=m["lk"], transfer_lookup_key=True)
            await _s(stripe.Price.modify, m["new"], active=False)
        except Exception:  # noqa: BLE001
            logger.exception("Rollback: price %s", m["new"])
    if coupon:
        try:
            await _s(stripe.Coupon.delete, coupon)
        except Exception:  # noqa: BLE001
            logger.exception("Rollback: coupon %s", coupon)


# ---------- apply ----------
class ApplyOut(BaseModel):
    ok: bool
    message: str
    changes: list
    moved: int
    emailed: int


async def notify(m: dict) -> bool:
    from mailer import send_email, MailError
    from trial import branded_email
    tool = BY_SLUG[m["slug"]]["name"]
    day = datetime.fromisoformat(m["effective_at"]).strftime("%B %-d, %Y")
    paras = [f"We're changing the price of {tool}. You pay ${m['old_cents'] / 100:,.2f} a month today.",
             f"From your renewal on {day}, it will be ${m['new_cents'] / 100:,.2f} a month.",
             "If you'd rather not continue, you can cancel any time before then in your portal under Tools and billing, and you won't be charged the new price."]
    html, text = branded_email("Price change", f"Your {tool} price is changing", m["name"], paras)
    try:
        await send_email(to=m["email"], subject=f"Your {tool} price changes on {day}", html=html, text=text)
        return True
    except MailError as e:
        logger.warning("Price notice to %s failed: %s", m["email"], e)
        return False


@router.post("/apply", response_model=ApplyOut)
async def apply(body: ChangeIn, admin=Depends(require_admin)):
    changes = diff(body)
    if not changes:
        raise HTTPException(422, "Nothing changed. Edit a price first.")
    if stripe_mode() == "live" and body.confirm.strip() != "UPDATE PRICES":
        raise HTTPException(422, 'Type "UPDATE PRICES" to change live prices.')
    move = body.choice == "move" and any(c["kind"] in ("monthly", "percent") for c in changes)
    res = await stripe_apply(changes, move, body.notice_days)
    sets = {}
    for c in changes:
        sets[f"tools.{c['slug']}.{c['kind']}" if c["slug"] else f"bundle.{c['kind']}"] = c["new"]
    if res["coupon"]:
        sets["bundle.coupon"] = res["coupon"]
    await db.pricing.update_one({"_id": "current"}, {"$set": {**sets, "updated_at": now_iso()}})
    await load_pricing()
    for c in changes:
        if c["kind"] in ("setup", "monthly"):
            await db.catalog.update_one({"slug": c["slug"]}, {"$set": {f"{c['kind']}_price": c["new"], "updated_at": now_iso()}})
    emailed = 0
    for m in res["moved"]:
        await db.price_changes.insert_one({**m, "status": "scheduled", "created_at": now_iso()})
        emailed += await notify(m)
    await db.pricing_history.insert_one({"at": now_iso(), "by": admin.email, "changes": changes, "choice": "move" if move else "keep",
                                         "notice_days": body.notice_days if move else None, "affected": len(res["moved"]), "emailed": emailed,
                                         "mode": stripe_mode(), "stripe": {"prices": [{k: m[k] for k in ("lk", "new", "old")} for m in res["prices"]],
                                                                          "coupon": res["coupon"]}})
    await db.safety_log.insert_one({"at": now_iso(), "event": "pricing_changed", "by": admin.email, "intentional": True,
                                    "changes": [f"{c['name']} {c['kind']}: {c['old']} to {c['new']}" for c in changes]})
    msg = "Prices updated. New checkouts use them now."
    if move:
        msg += f" {len(res['moved'])} existing subscription{'s' if len(res['moved']) != 1 else ''} will move at their renewal after notice; {emailed} emailed."
    else:
        msg += " Existing clients keep their current price."
    return ApplyOut(ok=True, message=msg, changes=changes, moved=len(res["moved"]), emailed=emailed)


async def scheduled_for(client_id: str) -> dict:
    out = {}
    async for p in db.price_changes.find({"client_id": client_id, "status": "scheduled", "effective_at": {"$gt": now_iso()}}).sort("effective_at", 1):
        out.setdefault(p["slug"], {"new": p["new_cents"] / 100, "at": p["effective_at"]})
    return out


class Scheduled(BaseModel):
    id: str
    email: str
    tool: str
    old: float
    new: float
    effective_at: str


@router.get("/scheduled", response_model=List[Scheduled], dependencies=[Depends(require_admin)])
async def scheduled_list():
    return [Scheduled(id=str(p["_id"]), email=p["email"], tool=BY_SLUG[p["slug"]]["name"] if p["slug"] in BY_SLUG else p["slug"], old=p["old_cents"] / 100,
                      new=p["new_cents"] / 100, effective_at=p["effective_at"])
            async for p in db.price_changes.find({"status": "scheduled", "effective_at": {"$gt": now_iso()}}).sort("effective_at", 1)]


class CancelIn(BaseModel):
    ids: List[str] = Field(min_length=1, max_length=500)


@router.post("/scheduled/cancel")
async def cancel_scheduled(body: CancelIn, admin=Depends(require_admin)):
    """Releases the Stripe schedule so the subscription stays on its current price, and clears the notice on the client's Billing page."""
    from bson import ObjectId
    done, failed = 0, []
    async for p in db.price_changes.find({"_id": {"$in": [ObjectId(i) for i in body.ids if ObjectId.is_valid(i)]}, "status": "scheduled"}):
        try:
            await _s(stripe.SubscriptionSchedule.release, p["schedule_id"])
        except stripe.error.InvalidRequestError as e:
            if "released" not in str(e) and "canceled" not in str(e) and getattr(e, "code", "") != "resource_missing":
                failed.append(f"{p['email']}: {e.user_message or e}")
                continue
        await db.price_changes.update_one({"_id": p["_id"]}, {"$set": {"status": "canceled", "canceled_at": now_iso(), "canceled_by": admin.email}})
        done += 1
    await db.safety_log.insert_one({"at": now_iso(), "event": "price_change_canceled", "by": admin.email, "intentional": True, "count": done})
    msg = f"Canceled {done} scheduled change{'s' if done != 1 else ''}. Those clients stay on their current price."
    if failed:
        msg += f" Stripe refused {len(failed)}: {'; '.join(failed[:3])}"
    return {"ok": not failed, "canceled": done, "message": msg}
