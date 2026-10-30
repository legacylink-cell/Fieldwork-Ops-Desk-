import os
import asyncio
import logging
from typing import Optional, List

import stripe
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from core import db, now_iso, current_month, IS_PROD
from auth import require_client, require_admin
from models import User
from stripe_bootstrap import STATUS as STRIPE_STATUS, active_key, bootstrap, webhook_secrets
from tool_catalog import (BY_SLUG, BUILT, BUNDLE_COUPON, BUNDLE_MIN, BUNDLE_PERCENT, entitlement, tool_active, active_count, in_trial, tool_limit, TRIAL_CAPS, TRIAL_UNITS,
                          monthly_lookup, setup_lookup)

logger = logging.getLogger("fieldwork.billing")
stripe.api_key = active_key()[0] or None

MSG_CANCELLED = "Checkout cancelled, you haven't been charged."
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
        return {"client_id": client_id, field: {"$gte": doc["trial"]["started_at"]}}
    return {"client_id": client_id, "month": current_month()}


async def chats_used(client_id: str) -> int:
    return await db.conversations.count_documents(await _period_q(client_id, "website-chatbot", "created_at"))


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
    await db.users.update_one({"_id": uid}, {"$set": {
        f"tools.{slug}": {"status": status, "source": "stripe", "sub_id": sub["id"], "stripe_status": st,
                          "period_end": _period_end(sub), "discounted": bool(sub.get("discounts") or sub.get("discount")),
                          "livemode": bool(sub.get("livemode")), "updated_at": now_iso()},
        "stripe_customer_id": sub["customer"]}})
    return await rebalance_discount(uid)


async def rebalance_discount(uid: str) -> dict:
    """15% off every monthly price while 3+ tools are active; removed from the next cycle when it drops below 3."""
    doc = await db.users.find_one({"_id": uid})
    want = active_count(doc) >= BUNDLE_MIN
    for slug, e in (doc.get("tools") or {}).items():
        if e.get("source") != "stripe" or e.get("status") not in ("active", "canceling", "payment_issue") or not e.get("sub_id"):
            continue
        if want != bool(e.get("discounted")):
            try:
                await _s(stripe.Subscription.modify, e["sub_id"], discounts=[{"coupon": BUNDLE_COUPON}] if want else "")
                await db.users.update_one({"_id": uid}, {"$set": {f"tools.{slug}.discounted": want}})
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


class BillingOut(BaseModel):
    tools: List[ToolBill]
    active_count: int
    discount_active: bool
    discount_percent: int = BUNDLE_PERCENT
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
    _, chats, domains = limits_for(doc)
    discount = active_count(doc) >= BUNDLE_MIN
    rows = []
    for t in BUILT:
        e = entitlement(doc, t["slug"])
        st = "trial" if in_trial(doc, t["slug"]) else (e.get("status") or "inactive")
        rows.append(ToolBill(slug=t["slug"], name=t["name"], summary=t["summary"], points=t["points"], setup=t["setup"], monthly=t["monthly"],
                             monthly_effective=round(t["monthly"] * (1 - BUNDLE_PERCENT / 100), 2) if discount and st in ("active", "canceling") and e.get("source") == "stripe" else t["monthly"],
                             status=st, source=e.get("source"), period_end=e.get("period_end"),
                             message=MSG_PAYMENT if st == "payment_issue" else None, trial_note=trial_note(t["slug"]) if st == "trial" else None))
    return BillingOut(tools=rows, active_count=active_count(doc), discount_active=discount, suspended=bool(doc.get("suspended")),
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
    return {"bundle_percent": BUNDLE_PERCENT, "bundle_min": BUNDLE_MIN, "trial_days": TRIAL_DAYS, "trial_caps": caps,
            "limits": {t["slug"]: t.get("limits") or {} for t in BUILT}}


# ---------- checkout ----------
class CheckoutIn(BaseModel):
    tool: str = Field(max_length=60)


async def _create_session(kwargs: dict, legal: dict):
    # DIY tax mode: Stripe only processes the payment (no managed payments, no automatic tax).
    try:
        return await _s(stripe.checkout.Session.create, **kwargs, **legal)
    except stripe.error.InvalidRequestError as e:
        logger.info("Terms consent unavailable (%s); plain checkout", e.user_message)
    return await _s(stripe.checkout.Session.create, **kwargs)


@router.post("/checkout")
async def checkout(body: CheckoutIn, user: User = Depends(require_client)):
    t = BY_SLUG.get(body.tool)
    if not t or not t["built"]:
        raise HTTPException(404, "Tool not found")
    doc = await sync_user(await db.users.find_one({"_id": user.id}))
    if tool_active(doc, t["slug"]) and not in_trial(doc, t["slug"]):
        raise HTTPException(409, f"{t['name']} is already active")
    customer = doc.get("stripe_customer_id")
    if not customer:
        customer = (await _s(stripe.Customer.create, email=doc["email"], name=doc.get("company") or doc.get("name") or None,
                             metadata={"user_id": user.id})).id
        await db.users.update_one({"_id": user.id}, {"$set": {"stripe_customer_id": customer}})
    monthly, setup = await _price(monthly_lookup(t["slug"])), await _price(setup_lookup(t["slug"]))
    origin = os.environ["PUBLIC_BASE_URL"].rstrip("/")
    meta = {"user_id": user.id, "tool": t["slug"]}
    legal = (f"By subscribing you agree to the [Terms of Service]({origin}/terms) and [Privacy Policy]({origin}/privacy) of "
             "Fieldwork, a DBA of Le Grand Chevalier LLC, Dallas-Fort Worth, Texas. Questions: hello@fieldworkopsdesk.com.")
    base = dict(
        customer=customer, client_reference_id=user.id, mode="subscription",
        line_items=[{"price": monthly.id, "quantity": 1}, {"price": setup.id, "quantity": 1}],
        success_url=f"{origin}/portal/billing?session_id={{CHECKOUT_SESSION_ID}}",
        cancel_url=f"{origin}/portal/billing?checkout=cancelled&tool={t['slug']}",
        metadata=meta, subscription_data={"metadata": meta},
    )
    if active_count(doc) + 1 >= BUNDLE_MIN:
        base["discounts"] = [{"coupon": BUNDLE_COUPON}]
    session = await _create_session(base, {"consent_collection": {"terms_of_service": "required"},
                                           "custom_text": {"terms_of_service_acceptance": {"message": legal}}})
    await db.payment_transactions.insert_one({
        "session_id": session.id, "user_id": user.id, "tool": t["slug"], "amount": float(t["setup"] + t["monthly"]), "currency": "usd",
        "status": "initiated", "payment_status": "pending", "created_at": now_iso(), "updated_at": now_iso()})
    return {"checkout_url": session.url, "session_id": session.id}


async def _complete_session(s) -> Optional[dict]:
    uid = (s.get("metadata") or {}).get("user_id") or s.get("client_reference_id")
    if s.get("status") == "complete" or s.get("payment_status") == "paid":
        await db.payment_transactions.update_one(
            {"session_id": s["id"], "payment_status": {"$ne": "paid"}},
            {"$set": {"status": "completed", "payment_status": "paid", "stripe_subscription_id": s.get("subscription"), "updated_at": now_iso()}})
        if uid and s.get("subscription"):
            doc = await apply_sub(uid, await _s(stripe.Subscription.retrieve, s["subscription"]))
            from sale_alerts import sale_alert
            from sales import record_checkout
            await record_checkout(s, uid)
            await sale_alert(s, doc)
            return doc
    return None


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
    return dict(STRIPE_STATUS) if STRIPE_STATUS else await bootstrap()


@admin.post("/stripe/resync")
async def stripe_resync():
    return await bootstrap()


@admin.post("/clients/{cid}/billing/sync", response_model=BillingOut)
async def admin_sync(cid: str):
    return await billing_state(await sync_user(await _client_doc(cid)))


class CompIn(BaseModel):
    on: bool


@admin.post("/clients/{cid}/tools/{slug}/comp", response_model=BillingOut)
async def admin_comp(cid: str, slug: str, body: CompIn):
    doc = await _client_doc(cid)
    if slug not in BY_SLUG:
        raise HTTPException(404, "Tool not found")
    e = entitlement(doc, slug)
    if body.on:
        await db.users.update_one({"_id": cid}, {"$set": {f"tools.{slug}": {"status": "active", "source": "comp", "updated_at": now_iso()}}})
    else:
        await db.users.update_one({"_id": cid}, {"$set": {f"tools.{slug}": {"status": "inactive", "source": e.get("source"), "updated_at": now_iso()}}})
        if e.get("source") == "stripe" and e.get("sub_id") and e.get("status") != "inactive":
            await _s(stripe.Subscription.cancel, e["sub_id"])
    return await billing_state(await rebalance_discount(cid))


@admin.post("/clients/{cid}/billing/cancel", response_model=BillingOut)
async def admin_cancel(cid: str):
    doc = await _client_doc(cid)
    for slug, e in (doc.get("tools") or {}).items():
        if e.get("source") == "stripe" and e.get("sub_id") and e.get("status") != "inactive":
            await apply_sub(cid, await _s(stripe.Subscription.cancel, e["sub_id"]))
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
