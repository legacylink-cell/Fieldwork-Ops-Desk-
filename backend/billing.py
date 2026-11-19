import os
import asyncio
import logging
from datetime import date, datetime, timezone
from typing import Literal, Optional, List

import stripe
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from core import db, now_iso, current_month, IS_PROD
from auth import require_client, require_admin
from models import User
from stripe_bootstrap import STATUS as STRIPE_STATUS, active_key, bootstrap, webhook_secrets, permission_message, key_mode
from tool_catalog import (free_access, paid_by_client, BY_SLUG, BUILT, BUNDLE, entitlement, tool_active, active_count, in_trial, tool_limit, TRIAL_CAPS, TRIAL_UNITS,
                          monthly_lookup, setup_lookup)

logger = logging.getLogger("fieldwork.billing")
stripe.api_key = active_key()[0] or None

MSG_CANCELLED = "Checkout canceled, you haven't been charged."
MSG_PAYMENT = "Payment issue, update your billing to keep this tool running."

router = APIRouter(prefix="/api/billing", tags=["billing"])
public = APIRouter(prefix="/api", tags=["billing"])
admin = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(require_admin)])


# ---------- entitlement helpers (used by every tool for gating and limits) ----------
def limits_for(doc: dict):
    """Website Chatbot: (active, chat limit, website limit)."""
    if not tool_active(doc, "website-chatbot"):
        return False, 0, 0
    chats = doc["chat_limit_override"] if doc.get("chat_limit_override") is not None else tool_limit(doc, "website-chatbot", "chats")
    return True, chats, tool_limit(doc, "website-chatbot", "domains")


async def _period_q(client_id: str, slug: str, field: str) -> dict:
    """Trial usage counts from the trial start; paid usage counts this calendar month."""
    doc = await db.users.find_one({"_id": client_id}, {"trial": 1, "tools": 1})
    if doc and in_trial(doc, slug):
        return {"client_id": client_id, field: {"$gte": doc["trial"].get("started_at") or ""}}
    return {"client_id": client_id, "month": current_month()}


async def chats_used(client_id: str) -> int:
    return await db.conversations.count_documents({**await _period_q(client_id, "website-chatbot", "created_at"), "counted": {"$ne": False}})


COUNTED = {"email-reply-drafter": ("tool_history", {"tool": "email"}), "review-replies": ("tool_history", {"tool": "review"}),
           "quote-generator": ("quotes", {}), "invoice-chaser": ("chase_invoices", {}), "client-onboarding-docs": ("onboarding_templates", {}),
           "crm-data-entry": ("crm_records", {}), "weekly-ops-report": ("ops_reports", {"preview": False}), "support-triage": ("triage_msgs", {"processed": True})}
LEDGER = ("quote-generator", "invoice-chaser", "client-onboarding-docs", "crm-data-entry", "weekly-ops-report", "support-triage")


async def record_usage(doc: dict, slug: str):
    """Append-only trial ledger, so deleting a quote/invoice/template never frees trial allowance."""
    if in_trial(doc, slug):
        await db.trial_usage.insert_one({"client_id": doc["_id"], "slug": slug, "at": now_iso()})


async def tool_usage(doc: dict, slug: str) -> int:
    if slug == "website-chatbot":
        return await chats_used(doc["_id"])
    if slug == "lead-follow-up":
        return await emails_used(doc["_id"])
    if slug == "appointment-reminders":
        q = {"client_id": doc["_id"], "status": "Sent"}
        if in_trial(doc, slug):
            from datetime import datetime
            q["sent_at"] = {"$gte": datetime.fromisoformat(doc["trial"]["started_at"])}
        else:
            q["month"] = current_month()
        return await db.appt_sends.count_documents(q)
    if slug not in COUNTED:
        return 0
    if in_trial(doc, slug) and slug in LEDGER:
        return await db.trial_usage.count_documents({"client_id": doc["_id"], "slug": slug, "at": {"$gte": doc["trial"]["started_at"]}})
    coll, extra = COUNTED[slug]
    q = {"client_id": doc["_id"], **extra}
    if in_trial(doc, slug):
        q["created_at"] = {"$gte": doc["trial"]["started_at"]}
    return await db[coll].count_documents(q)


def cap_msg(slug: str) -> str:
    return f"You've used your trial allowance for {BY_SLUG[slug]['name']}. Get started to keep going."


async def enforce_trial_cap(doc: dict, slug: str):
    if in_trial(doc, slug):
        key = TRIAL_UNITS[slug][0]
        if await tool_usage(doc, slug) >= TRIAL_CAPS[slug][key]:
            from events import note
            await note("cap_hit", slug=slug, client_id=doc["_id"])
            raise HTTPException(402, cap_msg(slug))


def email_limit_for(doc: dict) -> int:
    if doc.get("email_limit_override") is not None:
        return doc["email_limit_override"]
    return tool_limit(doc, "lead-follow-up", "emails") if tool_active(doc, "lead-follow-up") else 0


async def emails_used(client_id: str) -> int:
    return await db.email_log.count_documents(await _period_q(client_id, "lead-follow-up", "at"))


async def _s(fn, *a, **kw):
    return await asyncio.to_thread(fn, *a, **kw)


async def _price(lookup: str):
    prices = (await _s(stripe.Price.list, lookup_keys=[lookup], active=True, limit=1)).data
    if not prices:
        raise HTTPException(503, "Billing is still being set up. Try again in a minute")
    return prices[0]


def _period_end(sub) -> Optional[int]:
    items = (sub.get("items") or {}).get("data") or []
    return (items[0].get("current_period_end") if items else None) or sub.get("current_period_end")


async def _coupon_of(sub) -> Optional[str]:
    """Which bundle coupon this subscription carries, so grandfathered percentages are counted right."""
    d = sub.get("discount")
    if isinstance(d, dict) and d.get("coupon"):
        return d["coupon"]["id"] if isinstance(d["coupon"], dict) else d["coupon"]
    ds = sub.get("discounts") or []
    if ds and isinstance(ds[0], str):
        try:
            ds = (await _s(stripe.Subscription.retrieve, sub["id"], expand=["discounts"])).get("discounts") or []
        except Exception:  # noqa: BLE001
            return None
    for x in ds:
        c = x.get("coupon") if isinstance(x, dict) else None
        c = c or ((x.get("source") or {}).get("coupon") if isinstance(x, dict) else None)
        if c:
            return c["id"] if isinstance(c, dict) else c
    return None


async def apply_sub(uid: str, sub) -> dict:
    slug = (sub.get("metadata") or {}).get("tool")
    if slug not in BY_SLUG:
        return await db.users.find_one({"_id": uid})
    st = sub["status"]
    if st in ("active", "trialing"):
        status = "canceling" if sub.get("cancel_at_period_end") else "active"
    elif st in ("past_due", "unpaid", "incomplete"):
        status = "payment_issue"
    else:
        status = "inactive"
    doc = await db.users.find_one({"_id": uid})
    if entitlement(doc, slug).get("source") == "comp" and status == "inactive":
        return doc
    if status == "inactive" and ((doc.get("tools") or {}).get(slug) or {}).get("status") in ("active", "canceling", "payment_issue"):
        from sales import record_cancel
        await record_cancel(uid, slug, sub)
    items = (sub.get("items") or {}).get("data") or []
    amount = ((items[0].get("price") or {}).get("unit_amount") if items and isinstance(items[0].get("price"), dict) else None)
    await db.users.update_one({"_id": uid}, {"$set": {
        f"tools.{slug}": {"status": status, "source": "stripe", "sub_id": sub["id"], "stripe_status": st,
                          "period_end": _period_end(sub), "discounted": bool(sub.get("discounts") or sub.get("discount")),
                          "monthly_amount": amount, "coupon": await _coupon_of(sub),
                          "livemode": bool(sub.get("livemode")), "updated_at": now_iso()},
        "stripe_customer_id": sub["customer"]}})
    return await rebalance_discount(uid)


async def rebalance_discount(uid: str) -> dict:
    """15% off every monthly price while 3+ tools are active; removed from the next cycle when it drops below 3."""
    doc = await db.users.find_one({"_id": uid})
    want = active_count(doc) >= BUNDLE["min"]
    for slug, e in (doc.get("tools") or {}).items():
        if e.get("source") != "stripe" or e.get("status") not in ("active", "canceling", "payment_issue") or not e.get("sub_id"):
            continue
        if want != bool(e.get("discounted")):
            try:
                await _s(stripe.Subscription.modify, e["sub_id"], discounts=[{"coupon": BUNDLE["coupon"]}] if want else "")
                await db.users.update_one({"_id": uid}, {"$set": {f"tools.{slug}.discounted": want, f"tools.{slug}.coupon": BUNDLE["coupon"] if want else None}})
            except stripe.error.StripeError as ex:
                logger.warning("Discount update failed for %s/%s: %s", uid, slug, ex)
    return await db.users.find_one({"_id": uid})


async def sync_user(doc: dict) -> dict:
    for slug, e in list((doc.get("tools") or {}).items()):
        if e.get("source") == "stripe" and e.get("sub_id") and e.get("status") != "inactive":
            try:
                doc = await apply_sub(doc["_id"], await _s(stripe.Subscription.retrieve, e["sub_id"]))
            except stripe.error.StripeError as ex:
                logger.warning("Stripe sync failed for %s/%s: %s", doc["_id"], slug, ex)
    return doc


# ---------- billing state ----------
class ToolBill(BaseModel):
    slug: str
    name: str
    summary: str
    points: List[str]
    setup: int
    monthly: int
    monthly_effective: float
    status: str
    source: Optional[str] = None
    period_end: Optional[int] = None
    message: Optional[str] = None
    trial_note: Optional[str] = None
    free_until: Optional[str] = None
    your_monthly: Optional[float] = None
    your_effective: Optional[float] = None
    price_change: Optional[dict] = None


class BillingOut(BaseModel):
    tools: List[ToolBill]
    active_count: int
    discount_active: bool
    discount_percent: int = 15
    discount_min: int = 3
    suspended: bool
    chats_limit: Optional[int]
    domains_limit: int
    chats_used: int
    can_manage: bool
    emails_used: int = 0
    emails_limit: int = 0
    email_limit_override: Optional[int] = None


def trial_note(slug: str) -> str:
    key, unit = TRIAL_UNITS[slug]
    extra = " on 1 website" if slug == "website-chatbot" else ""
    return f"Free trial allowance: {TRIAL_CAPS[slug][key]} {unit}{extra}. Paid limits apply once you get started."


async def billing_state(doc: dict) -> BillingOut:
    from pricing import own_monthly_cents, own_effective_cents, scheduled_for
    _, chats, domains = limits_for(doc)
    discount = active_count(doc) >= BUNDLE["min"]
    changes = await scheduled_for(doc["_id"])
    rows = []
    for t in BUILT:
        e = entitlement(doc, t["slug"])
        st = "trial" if in_trial(doc, t["slug"]) else (e.get("status") or "inactive")
        fa = free_access(doc, t["slug"])
        if fa and not paid_by_client(doc, t["slug"]):
            st = "included"
        rows.append(ToolBill(slug=t["slug"], name=t["name"], summary=t["summary"], points=t["points"], setup=t["setup"], monthly=t["monthly"],
                             monthly_effective=round(t["monthly"] * (1 - BUNDLE["percent"] / 100), 2) if discount and st in ("active", "canceling") and e.get("source") == "stripe" else t["monthly"],
                             your_monthly=own_monthly_cents(e, t["slug"]) / 100 if e.get("source") == "stripe" and st in ("active", "canceling", "payment_issue") else None,
                             your_effective=own_effective_cents(e, t["slug"]) / 100 if e.get("source") == "stripe" and st in ("active", "canceling", "payment_issue") else None,
                             price_change=changes.get(t["slug"]),
                             status=st, source=e.get("source"), period_end=e.get("period_end"),
                             message=MSG_PAYMENT if st == "payment_issue" else None, trial_note=trial_note(t["slug"]) if st == "trial" else None,
                             free_until=(fa or {}).get("until") if st == "included" else None))
    return BillingOut(tools=rows, active_count=active_count(doc), discount_active=discount, discount_percent=BUNDLE["percent"], discount_min=BUNDLE["min"], suspended=bool(doc.get("suspended")),
                      chats_limit=chats, domains_limit=domains, chats_used=await chats_used(doc["_id"]),
                      can_manage=bool(doc.get("stripe_customer_id")), emails_used=await emails_used(doc["_id"]),
                      emails_limit=email_limit_for(doc), email_limit_override=doc.get("email_limit_override"))


@router.get("", response_model=BillingOut)
async def get_billing(user: User = Depends(require_client)):
    return await billing_state(await sync_user(await db.users.find_one({"_id": user.id})))


@public.get("/tools/catalog")
async def tools_catalog():
    return [{"slug": t["slug"], "name": t["name"], "setup": t["setup"], "monthly": t["monthly"], "summary": t["summary"], "points": t["points"]}
            for t in BUILT]


@public.get("/tools/pricing-rules")
async def pricing_rules():
    """Live numbers for the FAQ: bundle discount, trial length, per-tool trial allowances and monthly limits."""
    from tool_catalog import TRIAL_DAYS, TRIAL_CAPS, TRIAL_UNITS
    from connect import TRIAL_LEADS
    caps = {}
    for t in BUILT:
        main, label = TRIAL_UNITS.get(t["slug"], ("", ""))
        caps[t["slug"]] = [{"n": n, "unit": label if k == main else k} for k, n in TRIAL_CAPS.get(t["slug"], {}).items()]
    caps.get("lead-follow-up", []).append({"n": TRIAL_LEADS, "unit": "leads"})
    return {"bundle_percent": BUNDLE["percent"], "bundle_min": BUNDLE["min"], "trial_days": TRIAL_DAYS, "trial_caps": caps,
            "limits": {t["slug"]: t.get("limits") or {} for t in BUILT}}


# ---------- checkout ----------
class CheckoutIn(BaseModel):
    tool: str = Field(max_length=60)
    setup: Literal["self", "dfy"] = "self"


MANAGED = {"managed_payments": {"enabled": False}}
_managed_ok = {"value": True}


def _unknown_managed(e: Exception) -> bool:
    m = str(getattr(e, "user_message", None) or e).lower()
    return "managed_payments" in m and ("unknown" in m or "unrecognized" in m or "not supported" in m)


async def session_create(**kw):
    """Every Checkout Session: DIY tax mode, so Managed Payments is always off. Older API versions without the param get it dropped."""
    if _managed_ok["value"]:
        try:
            return await _s(stripe.checkout.Session.create, **kw, **MANAGED)
        except stripe.error.InvalidRequestError as e:
            if not _unknown_managed(e):
                raise
            logger.info("Stripe doesn't know managed_payments here (%s); sending without it", e.user_message)
            _managed_ok["value"] = False
    return await _s(stripe.checkout.Session.create, **kw)


async def _create_session(kwargs: dict, legal: dict):
    try:
        return await session_create(**kwargs, **legal)
    except stripe.error.InvalidRequestError as e:
        logger.info("Terms consent unavailable (%s); plain checkout", e.user_message)
    return await session_create(**kwargs)


CHECKOUT_PERM = ("Checkout isn't available right now because of a payment setup problem on our side. Nothing was charged. "
                 "Your trial tools still work. Try again later or email hello@fieldworkopsdesk.com.")
CHECKOUT_FAIL = "We couldn't open checkout with our payment provider just now. Nothing was charged. Try again in a minute."


def stripe_reason(e: Exception) -> str:
    """Stripe's own explanation, for admins and logs."""
    msg = permission_message(e) or str(getattr(e, "user_message", None) or e)
    rid = getattr(e, "request_id", None)
    return f"{msg[:300]}{f' (request {rid})' if rid else ''}"


async def _note_checkout_error(uid: str, tool: str, e: Exception):
    reason = stripe_reason(e)
    logger.error("Checkout failed for %s/%s: %s", uid, tool, reason)
    await db.stripe_config.update_one({"_id": "last_checkout_error"}, {"$set": {
        "at": now_iso(), "tool": tool, "user_id": uid, "reason": reason, "type": type(e).__name__}}, upsert=True)
    from events import note
    await note("checkout_error", tool=tool, client_id=uid, reason=reason[:200] if isinstance(reason, str) else None)


@router.post("/checkout")
async def checkout(body: CheckoutIn, user: User = Depends(require_client)):
    try:
        return await _checkout(body, user)
    except stripe.error.StripeError as e:
        await _note_checkout_error(user.id, body.tool, e)
        raise HTTPException(503 if permission_message(e) else 502, CHECKOUT_PERM if permission_message(e) else CHECKOUT_FAIL)


async def _customer(doc: dict) -> str:
    """The user's Stripe customer; replaced if it doesn't exist in this Stripe mode (e.g. made with a test key)."""
    cid = doc.get("stripe_customer_id")
    if cid:
        try:
            c = await _s(stripe.Customer.retrieve, cid)
            if not c.get("deleted"):
                return cid
        except stripe.error.InvalidRequestError as e:
            if getattr(e, "code", None) != "resource_missing":
                raise
        logger.warning("Stripe customer %s missing for %s; creating a new one", cid, doc["_id"])
    cid = (await _s(stripe.Customer.create, email=doc["email"], name=doc.get("company") or doc.get("name") or None,
                    metadata={"user_id": doc["_id"]})).id
    await db.users.update_one({"_id": doc["_id"]}, {"$set": {"stripe_customer_id": cid}})
    return cid


def _session_args(t: dict, customer: str, uid: str, discount: bool) -> tuple:
    origin = os.environ["PUBLIC_BASE_URL"].rstrip("/")
    meta = {"user_id": uid, "tool": t["slug"]}
    legal = (f"By subscribing you agree to the [Terms of Service]({origin}/terms) and [Privacy Policy]({origin}/privacy) of "
             "Fieldwork, a DBA of Le Grand Chevalier LLC, Dallas-Fort Worth, Texas. Questions: hello@fieldworkopsdesk.com.")
    base = dict(
        customer=customer, client_reference_id=uid, mode="subscription",
        success_url=f"{origin}/portal/billing?session_id={{CHECKOUT_SESSION_ID}}",
        cancel_url=f"{origin}/portal/billing?checkout=canceled&tool={t['slug']}",
        metadata=meta, subscription_data={"metadata": meta},
    )
    if discount:
        base["discounts"] = [{"coupon": BUNDLE["coupon"]}]
    return base, {"consent_collection": {"terms_of_service": "required"}, "custom_text": {"terms_of_service_acceptance": {"message": legal}}}


async def _checkout(body: CheckoutIn, user: User):
    t = BY_SLUG.get(body.tool)
    if not t or not t["built"]:
        raise HTTPException(404, "Tool not found")
    doc = await sync_user(await db.users.find_one({"_id": user.id}))
    if tool_active(doc, t["slug"]) and not in_trial(doc, t["slug"]):
        raise HTTPException(409, f"{t['name']} is already active")
    customer = await _customer(doc)
    dfy = body.setup == "dfy"
    monthly = await _price(monthly_lookup(t["slug"]))
    base, legal = _session_args(t, customer, user.id, active_count(doc) + 1 >= BUNDLE["min"])
    base["line_items"] = [{"price": monthly.id, "quantity": 1}]
    if dfy:
        base["line_items"].append({"price": (await _price(setup_lookup(t["slug"]))).id, "quantity": 1})
        base["metadata"] = base["subscription_data"]["metadata"] = {**base["metadata"], "setup": "dfy"}
    session = await _create_session(base, legal)
    await db.payment_transactions.insert_one({
        "session_id": session.id, "user_id": user.id, "tool": t["slug"], "amount": float((t["setup"] if dfy else 0) + t["monthly"]), "currency": "usd",
        "setup": body.setup, "status": "initiated", "payment_status": "pending", "created_at": now_iso(), "updated_at": now_iso()})
    return {"checkout_url": session.url, "session_id": session.id}


async def _complete_session(s) -> Optional[dict]:
    meta = s.get("metadata") or {}
    uid = meta.get("user_id") or s.get("client_reference_id")
    if s.get("status") == "complete" or s.get("payment_status") == "paid":
        await db.payment_transactions.update_one(
            {"session_id": s["id"], "payment_status": {"$ne": "paid"}},
            {"$set": {"status": "completed", "payment_status": "paid", "stripe_subscription_id": s.get("subscription"), "updated_at": now_iso()}})
        if uid and meta.get("setup") == "dfy" and s.get("payment_status") == "paid":
            from setup_requests import create_request
            setup_cents = None if s.get("mode") == "subscription" else s.get("amount_total")
            await create_request(uid, meta.get("tool"), s["id"], setup_cents if setup_cents is not None else BY_SLUG.get(meta.get("tool"), {}).get("setup", 0) * 100)
        if s.get("mode") == "payment":
            return None
        if uid and s.get("subscription"):
            doc = await apply_sub(uid, await _s(stripe.Subscription.retrieve, s["subscription"]))
            from sale_alerts import sale_alert
            from sales import record_checkout
            await record_checkout(s, uid)
            await sale_alert(s, doc)
            return doc
    return None


@router.post("/tools/{slug}/setup-checkout")
async def setup_checkout(slug: str, user: User = Depends(require_client)):
    """Buy done-for-you setup later, as a one-time payment, for a tool the client already has."""
    t = BY_SLUG.get(slug)
    if not t or not t["built"]:
        raise HTTPException(404, "Tool not found")
    doc = await db.users.find_one({"_id": user.id})
    if not tool_active(doc, slug):
        raise HTTPException(409, f"Turn on {t['name']} first, then add done-for-you setup")
    if await db.setup_requests.find_one({"client_id": user.id, "tool": slug, "status": {"$ne": "Done"}}):
        raise HTTPException(409, f"Done-for-you setup for {t['name']} is already booked")
    try:
        customer = await _customer(doc)
        origin = os.environ["PUBLIC_BASE_URL"].rstrip("/")
        meta = {"user_id": user.id, "tool": slug, "setup": "dfy", "kind": "dfy_setup"}
        legal = {"consent_collection": {"terms_of_service": "required"}, "custom_text": {"terms_of_service_acceptance": {"message": (
            f"By paying, you agree to our [Terms of Service]({origin}/terms) and [Privacy Policy]({origin}/privacy). "
            "This is a one-time charge for done-for-you setup of your tool by Fieldwork, a DBA of Le Grand Chevalier LLC. Questions: hello@fieldworkopsdesk.com.")}}}
        session = await _create_session({"customer": customer, "client_reference_id": user.id, "mode": "payment",
                                          "line_items": [{"price": (await _price(setup_lookup(slug))).id, "quantity": 1}], "metadata": meta,
                                          "payment_intent_data": {"metadata": meta},
                                          "success_url": f"{origin}/portal/billing?session_id={{CHECKOUT_SESSION_ID}}",
                                          "cancel_url": f"{origin}/portal/billing?checkout=canceled&tool={slug}"}, legal)
    except stripe.error.StripeError as e:
        await _note_checkout_error(user.id, slug, e)
        raise HTTPException(502, CHECKOUT_FAIL)
    await db.payment_transactions.insert_one({
        "session_id": session.id, "user_id": user.id, "tool": slug, "amount": float(t["setup"]), "currency": "usd", "setup": "dfy", "kind": "dfy_setup",
        "status": "initiated", "payment_status": "pending", "created_at": now_iso(), "updated_at": now_iso()})
    return {"checkout_url": session.url, "session_id": session.id}


@router.get("/session/{session_id}")
async def session_status(session_id: str, user: User = Depends(require_client)):
    rec = await db.payment_transactions.find_one({"session_id": session_id, "user_id": user.id})
    if not rec:
        raise HTTPException(404, "Checkout session not found")
    try:
        await _complete_session(await _s(stripe.checkout.Session.retrieve, session_id))
    except stripe.error.StripeError:
        pass
    rec = await db.payment_transactions.find_one({"session_id": session_id})
    return {"session_id": session_id, "status": rec["status"], "payment_status": rec["payment_status"], "tool": rec.get("tool"),
            "billing": await billing_state(await db.users.find_one({"_id": user.id}))}


@public.get("/payments/status/{session_id}")
async def payment_status(session_id: str):
    rec = await db.payment_transactions.find_one({"session_id": session_id})
    if not rec:
        raise HTTPException(404, "Transaction not found")
    return {"session_id": session_id, "status": rec["status"], "payment_status": rec["payment_status"]}


@router.post("/tools/{slug}/cancel", response_model=BillingOut)
async def cancel_tool(slug: str, user: User = Depends(require_client)):
    doc = await db.users.find_one({"_id": user.id})
    e = entitlement(doc, slug)
    if not tool_active(doc, slug):
        raise HTTPException(409, "This tool isn't active")
    if e.get("source") != "stripe":
        raise HTTPException(409, "This tool is managed by Fieldwork. Contact us to change it")
    sub = await _s(stripe.Subscription.modify, e["sub_id"], cancel_at_period_end=True)
    return await billing_state(await apply_sub(user.id, sub))


@router.post("/tools/{slug}/resume", response_model=BillingOut)
async def resume_tool(slug: str, user: User = Depends(require_client)):
    doc = await db.users.find_one({"_id": user.id})
    e = entitlement(doc, slug)
    if e.get("status") != "canceling" or e.get("source") != "stripe":
        raise HTTPException(409, "This tool isn't set to end")
    sub = await _s(stripe.Subscription.modify, e["sub_id"], cancel_at_period_end=False)
    return await billing_state(await apply_sub(user.id, sub))


class PortalIn(BaseModel):
    origin_url: Optional[str] = Field(default=None, max_length=300)


@router.post("/portal")
async def billing_portal(body: PortalIn, user: User = Depends(require_client)):
    doc = await db.users.find_one({"_id": user.id})
    if not doc.get("stripe_customer_id"):
        raise HTTPException(409, "Get started with a tool first")
    portal_cfg = STRIPE_STATUS.get("portal_config")
    s = await _s(stripe.billing_portal.Session.create, customer=doc["stripe_customer_id"],
                 return_url=f"{os.environ['PUBLIC_BASE_URL'].rstrip('/')}/portal/billing", **({"configuration": portal_cfg} if portal_cfg else {}))
    return {"url": s.url}


async def _uid_for(obj) -> Optional[str]:
    uid = (obj.get("metadata") or {}).get("user_id")
    if uid:
        return uid
    u = await db.users.find_one({"stripe_customer_id": obj.get("customer")}, {"_id": 1})
    return u and u["_id"]


@public.post("/stripe/webhook")
async def stripe_webhook(request: Request):
    payload = await request.body()
    sig = request.headers.get("stripe-signature", "")
    event = None
    for secret in webhook_secrets():
        try:
            event = stripe.Webhook.construct_event(payload, sig, secret)
            break
        except (stripe.error.SignatureVerificationError, ValueError):
            continue
    if event is None:
        raise HTTPException(400, "Invalid signature")
    obj, t = event["data"]["object"], event["type"]
    try:
        if t == "checkout.session.completed":
            await _complete_session(obj)
        elif t in ("checkout.session.expired", "checkout.session.async_payment_failed"):
            await db.payment_transactions.update_one({"session_id": obj["id"]}, {"$set": {"status": "expired" if t.endswith("expired") else "failed", "updated_at": now_iso()}})
        elif t.startswith("customer.subscription.") and (uid := await _uid_for(obj)):
            await apply_sub(uid, obj)
        elif t in ("invoice.payment_failed", "invoice.paid"):
            if t == "invoice.paid":
                from sales import record_invoice_paid
                await record_invoice_paid(obj, await _uid_for(obj))
            else:
                from sales import record_failed_payment
                await record_failed_payment(obj, await _uid_for(obj))
            sid = obj.get("subscription") or ((obj.get("parent") or {}).get("subscription_details") or {}).get("subscription")
            if sid:
                sub = await _s(stripe.Subscription.retrieve, sid)
                if uid := await _uid_for(sub):
                    await apply_sub(uid, sub)
        elif t == "charge.refunded":
            from sales import record_refunds
            await record_refunds(obj, event.get("created"))
    except stripe.error.StripeError as e:
        logger.warning("Webhook %s handling failed: %s", t, e)
    return {"status": "ok"}


# ---------- admin billing controls ----------
async def _client_doc(cid: str) -> dict:
    doc = await db.users.find_one({"_id": cid, "role": "client"})
    if not doc:
        raise HTTPException(404, "Client not found")
    return doc


@admin.get("/stripe/status")
async def stripe_status():
    out = dict(STRIPE_STATUS) if STRIPE_STATUS else await bootstrap()
    last = await db.stripe_config.find_one({"_id": "last_checkout_error"}, {"_id": 0})
    return out | {"last_checkout_error": last}


async def _step(steps: list, name: str, coro):
    try:
        out = await coro
        steps.append({"step": name, "ok": True, "detail": out if isinstance(out, str) else "ok"})
        return out
    except stripe.error.StripeError as e:
        steps.append({"step": name, "ok": False, "detail": stripe_reason(e)})
    except HTTPException as e:
        steps.append({"step": name, "ok": False, "detail": e.detail})
    return None


@admin.post("/stripe/checkout-check")
async def stripe_checkout_check():
    """Dry run of the client checkout in the current Stripe mode. Creates a throwaway customer and session, then deletes and expires them. Nothing is charged."""
    steps, prices = [], {}
    mode = key_mode(active_key()[0]) or "unknown"
    for t in BUILT:
        for kind, lk in (("monthly", monthly_lookup(t["slug"])), ("setup", setup_lookup(t["slug"]))):
            p = await _step(steps, f"price {t['slug']} {kind}", _price(lk))
            if p:
                prices[(t["slug"], kind)] = p.id
    probe = await _step(steps, "create customer", _s(stripe.Customer.create, email="checkout-check@fieldworkopsdesk.com",
                                                     name="Fieldwork checkout check", metadata={"checkout_check": "1"}))
    t = BY_SLUG["website-chatbot"]
    if probe and (t["slug"], "monthly") in prices and (t["slug"], "setup") in prices:
        base, legal = _session_args(t, probe.id, "checkout-check", False)
        base["line_items"] = [{"price": prices[(t["slug"], "monthly")], "quantity": 1}, {"price": prices[(t["slug"], "setup")], "quantity": 1}]
        base["metadata"] = base["subscription_data"]["metadata"] = {"checkout_check": "1"}
        sess = await _step(steps, "create checkout session (with Terms consent)", session_create(**base, **legal))
        if not sess:
            sess = await _step(steps, "create checkout session (plain)", session_create(**base))
        if sess:
            await _step(steps, "expire checkout session", _s(stripe.checkout.Session.expire, sess.id))
        disc = dict(base, discounts=[{"coupon": BUNDLE["coupon"]}])
        s2 = await _step(steps, "create checkout session with bundle discount", session_create(**disc))
        if s2:
            await _step(steps, "expire discounted session", _s(stripe.checkout.Session.expire, s2.id))
    if probe:
        await _step(steps, "delete throwaway customer", _s(stripe.Customer.delete, probe.id))
    failed = [s for s in steps if not s["ok"]]
    managed = "Managed Payments: off for Fieldwork checkouts" if _managed_ok["value"] else "Managed Payments: not supported by this Stripe API version, sent without it"
    return {"mode": mode, "ok": not failed, "checked_at": now_iso(), "failed": failed, "steps": steps, "managed_payments": managed}


@admin.post("/stripe/resync")
async def stripe_resync():
    return await bootstrap()


@admin.post("/clients/{cid}/billing/sync", response_model=BillingOut)
async def admin_sync(cid: str):
    return await billing_state(await sync_user(await _client_doc(cid)))


class CompIn(BaseModel):
    on: bool


class FreeIn(BaseModel):
    on: bool
    until: Optional[str] = Field(default=None, max_length=10)


def _until(u: Optional[str]) -> Optional[str]:
    if not u:
        return None
    try:
        d = date.fromisoformat(u)
    except ValueError:
        raise HTTPException(422, "Pick a valid end date")
    if IS_PROD and d < datetime.now(timezone.utc).date():
        raise HTTPException(422, "The end date can't be in the past")
    return d.isoformat()


async def set_free_access(cid: str, slugs: list, on: bool, until: Optional[str], admin: User) -> dict:
    """Turn admin free access on or off. Never touches Stripe and never deletes tool data."""
    doc = await _client_doc(cid)
    now, upd, unset = now_iso(), {}, {}
    for s in slugs:
        if on:
            upd[f"free_access.{s}"] = {"until": until, "by": admin.email, "at": now}
        else:
            unset[f"free_access.{s}"] = ""
            if entitlement(doc, s).get("source") == "comp":
                upd[f"tools.{s}"] = {"status": "inactive", "source": "comp", "updated_at": now}
    ops = {k: v for k, v in (("$set", upd), ("$unset", unset)) if v}
    await db.users.update_one({"_id": cid}, ops)
    await db.free_access_log.insert_many([{"client_id": cid, "tool": s, "on": on, "until": until if on else None, "all": len(slugs) > 1,
                                           "admin_id": admin.id, "admin_email": admin.email, "at": now} for s in slugs])
    return await free_access_view(cid)


async def free_access_view(cid: str) -> dict:
    doc = await _client_doc(cid)
    rows = []
    for t in BUILT:
        raw = (doc.get("free_access") or {}).get(t["slug"]) or {}
        fa = free_access(doc, t["slug"])
        rows.append({"slug": t["slug"], "name": t["name"], "on": bool(fa), "until": (fa or {}).get("until"),
                     "ended": raw.get("until") if raw and not fa else None, "paid": paid_by_client(doc, t["slug"])})
    log = await db.free_access_log.find({"client_id": cid}, {"_id": 0}).sort("at", -1).to_list(30)
    return {"tools": rows, "log": log}


@admin.get("/clients/{cid}/free-access")
async def admin_free_access(cid: str):
    return await free_access_view(cid)


@admin.put("/clients/{cid}/free-access/{slug}")
async def admin_free_access_set(cid: str, slug: str, body: FreeIn, user: User = Depends(require_admin)):
    if slug not in BY_SLUG or not BY_SLUG[slug]["built"]:
        raise HTTPException(404, "Tool not found")
    return await set_free_access(cid, [slug], body.on, _until(body.until) if body.on else None, user)


@admin.post("/clients/{cid}/free-access/all")
async def admin_free_access_all(cid: str, body: FreeIn, user: User = Depends(require_admin)):
    return await set_free_access(cid, [t["slug"] for t in BUILT], body.on, _until(body.until) if body.on else None, user)


@admin.post("/clients/{cid}/tools/{slug}/comp", response_model=BillingOut)
async def admin_comp(cid: str, slug: str, body: CompIn, user: User = Depends(require_admin)):
    """Legacy comp: on = lifetime free access; off also cancels a paid subscription (the client list's Cancel subscription)."""
    doc = await _client_doc(cid)
    if slug not in BY_SLUG:
        raise HTTPException(404, "Tool not found")
    e = entitlement(doc, slug)
    await set_free_access(cid, [slug], body.on, None, user)
    if not body.on and e.get("source") == "stripe" and e.get("sub_id") and e.get("status") != "inactive":
        await db.users.update_one({"_id": cid}, {"$set": {f"tools.{slug}.status": "inactive", f"tools.{slug}.updated_at": now_iso()}})
        await _s(stripe.Subscription.cancel, e["sub_id"])
    return await billing_state(await rebalance_discount(cid))


@admin.post("/clients/{cid}/billing/cancel", response_model=BillingOut)
async def admin_cancel(cid: str):
    doc = await _client_doc(cid)
    for slug, e in (doc.get("tools") or {}).items():
        if e.get("source") == "stripe" and e.get("sub_id") and e.get("status") != "inactive":
            try:
                await apply_sub(cid, await _s(stripe.Subscription.cancel, e["sub_id"]))
            except stripe.error.InvalidRequestError as ex:
                if getattr(ex, "code", "") != "resource_missing":
                    raise HTTPException(409, f"Stripe refused to cancel {slug}: {ex.user_message or 'try again'}")
                # Stripe no longer has this subscription (e.g. sandbox reset), so nothing is billing.
                await db.users.update_one({"_id": cid}, {"$set": {f"tools.{slug}.status": "inactive", f"tools.{slug}.canceled_note": "missing in Stripe"}})
    return await billing_state(await db.users.find_one({"_id": cid}))


class ToolsIn(BaseModel):
    suspended: Optional[bool] = None
    test_timing: Optional[bool] = None
    chat_limit_override: Optional[int] = Field(default=None, ge=0, le=1000000)
    email_limit_override: Optional[int] = Field(default=None, ge=0, le=1000000)


@admin.patch("/clients/{cid}/tools", response_model=BillingOut)
async def admin_tools(cid: str, body: ToolsIn):
    await _client_doc(cid)
    upd = body.model_dump(exclude_unset=True)
    if IS_PROD:
        upd.pop("test_timing", None)
    if upd:
        await db.users.update_one({"_id": cid}, {"$set": upd})
    return await billing_state(await db.users.find_one({"_id": cid}))
