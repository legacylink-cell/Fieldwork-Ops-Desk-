import os
import asyncio
import logging
from typing import Literal, Optional, List

import stripe
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from core import db, now_iso, current_month
from auth import require_client, require_admin
from models import User
from stripe_bootstrap import STATUS as STRIPE_STATUS, active_key, bootstrap, webhook_secrets

logger = logging.getLogger("fieldwork.billing")
stripe.api_key = active_key()[0] or None

PLANS = {
    "starter": {"name": "Starter", "price": 49.0, "chats": 500, "domains": 1, "emails": 0, "lookup_key": "fw_starter_monthly",
                "features": ["Website chatbot", "500 chats a month", "1 domain"]},
    "growth": {"name": "Growth", "price": 149.0, "chats": 3000, "domains": 3, "emails": 1000, "lookup_key": "fw_growth_monthly",
               "features": ["All self-serve tools", "3,000 chats a month", "3 domains", "1,000 follow-up emails a month"]},
    "pro": {"name": "Pro", "price": 399.0, "chats": None, "domains": 10, "emails": 10000, "lookup_key": "fw_pro_monthly",
            "features": ["All self-serve tools", "Unlimited chats", "10 domains", "10,000 follow-up emails a month"]},
}
BY_LOOKUP = {v["lookup_key"]: k for k, v in PLANS.items()}
ACTIVE_STRIPE = {"active", "trialing"}
PlanKey = Literal["starter", "growth", "pro"]

router = APIRouter(prefix="/api/billing", tags=["billing"])
public = APIRouter(prefix="/api", tags=["billing"])
admin = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(require_admin)])


def limits_for(doc: dict):
    """(active, chat_limit or None for unlimited, domain_limit)."""
    plan = doc.get("plan")
    if doc.get("plan_status") != "Active" or plan not in PLANS:
        return False, 0, 0
    p = PLANS[plan]
    chats = doc["chat_limit_override"] if doc.get("chat_limit_override") is not None else p["chats"]
    return True, chats, p["domains"]


async def chats_used(client_id: str) -> int:
    return await db.conversations.count_documents({"client_id": client_id, "month": current_month()})


def email_limit_for(doc: dict) -> int:
    if doc.get("email_limit_override") is not None:
        return doc["email_limit_override"]
    active = doc.get("plan_status") == "Active" and doc.get("plan") in PLANS
    return PLANS[doc["plan"]]["emails"] if active else 0


async def emails_used(client_id: str) -> int:
    return await db.email_log.count_documents({"client_id": client_id, "month": current_month()})


async def _s(fn, *a, **kw):
    return await asyncio.to_thread(fn, *a, **kw)


async def price_for(plan: str):
    prices = (await _s(stripe.Price.list, lookup_keys=[PLANS[plan]["lookup_key"]], active=True, limit=1)).data
    if not prices:
        raise HTTPException(500, "Plan price is not set up yet")
    return prices[0]


async def apply_subscription(uid: str, sub) -> dict:
    item = sub["items"]["data"][0]
    plan = BY_LOOKUP.get(item["price"].get("lookup_key")) or sub.get("metadata", {}).get("plan")
    status = "Active" if sub["status"] in ACTIVE_STRIPE else "Inactive"
    upd = {"plan_status": status, "stripe_status": sub["status"], "stripe_subscription_id": sub["id"],
           "stripe_customer_id": sub["customer"], "billing_source": "stripe", "plan_updated_at": now_iso()}
    if plan in PLANS:
        upd["plan"] = plan
    await db.users.update_one({"_id": uid}, {"$set": upd})
    return await db.users.find_one({"_id": uid})


async def sync_user(doc: dict) -> dict:
    sid = doc.get("stripe_subscription_id")
    if not sid:
        return doc
    try:
        sub = await _s(stripe.Subscription.retrieve, sid)
        return await apply_subscription(doc["_id"], sub)
    except stripe.error.StripeError as e:
        logger.warning("Stripe sync failed for %s: %s", doc["_id"], e)
        return doc


class PlanOut(BaseModel):
    key: str
    name: str
    price: float
    chats: Optional[int]
    domains: int
    features: List[str]


class BillingOut(BaseModel):
    plan: Optional[str]
    plan_name: Optional[str]
    plan_status: Optional[str]
    active: bool
    suspended: bool
    chats_limit: Optional[int]
    domains_limit: int
    chats_used: int
    can_manage: bool
    emails_used: int = 0
    emails_limit: int = 0
    email_limit_override: Optional[int] = None
    plans: List[PlanOut]


async def billing_state(doc: dict) -> BillingOut:
    active, chats, domains = limits_for(doc)
    plan = doc.get("plan")
    return BillingOut(plan=plan, plan_name=PLANS[plan]["name"] if plan in PLANS else None, plan_status=doc.get("plan_status"),
                      active=active, suspended=bool(doc.get("suspended")), chats_limit=chats, domains_limit=domains,
                      chats_used=await chats_used(doc["_id"]), can_manage=bool(doc.get("stripe_customer_id")),
                      emails_used=await emails_used(doc["_id"]), emails_limit=email_limit_for(doc), email_limit_override=doc.get("email_limit_override"),
                      plans=[PlanOut(key=k, name=v["name"], price=v["price"], chats=v["chats"], domains=v["domains"], features=v["features"])
                             for k, v in PLANS.items()])


@router.get("", response_model=BillingOut)
async def get_billing(user: User = Depends(require_client)):
    doc = await sync_user(await db.users.find_one({"_id": user.id}))
    return await billing_state(doc)


class CheckoutIn(BaseModel):
    plan: PlanKey
    origin_url: Optional[str] = Field(default=None, max_length=300)


async def change_plan(doc: dict, plan: str) -> dict:
    sub = await _s(stripe.Subscription.retrieve, doc["stripe_subscription_id"])
    price = await price_for(plan)
    sub = await _s(stripe.Subscription.modify, sub["id"], items=[{"id": sub["items"]["data"][0]["id"], "price": price.id}],
                   proration_behavior="create_prorations", metadata={"user_id": doc["_id"], "plan": plan})
    return await apply_subscription(doc["_id"], sub)


async def _create_session(kwargs: dict, legal: dict):
    # DIY tax mode: Stripe only processes the payment (no managed payments, no automatic tax).
    try:
        return await _s(stripe.checkout.Session.create, **kwargs, **legal)
    except stripe.error.InvalidRequestError as e:
        logger.info("Terms consent unavailable (%s); plain checkout", e.user_message)
    return await _s(stripe.checkout.Session.create, **kwargs)


@router.post("/checkout")
async def checkout(body: CheckoutIn, user: User = Depends(require_client)):
    doc = await sync_user(await db.users.find_one({"_id": user.id}))
    if doc.get("plan_status") == "Active" and doc.get("stripe_subscription_id"):
        if doc.get("plan") == body.plan:
            raise HTTPException(409, f"You're already on {PLANS[body.plan]['name']}")
        doc = await change_plan(doc, body.plan)
        return {"changed": True, "billing": await billing_state(doc)}
    customer = doc.get("stripe_customer_id")
    if not customer:
        customer = (await _s(stripe.Customer.create, email=doc["email"], name=doc.get("company") or doc.get("name") or None,
                             metadata={"user_id": user.id})).id
        await db.users.update_one({"_id": user.id}, {"$set": {"stripe_customer_id": customer}})
    price = await price_for(body.plan)
    origin = os.environ["PUBLIC_BASE_URL"].rstrip("/")
    meta = {"user_id": user.id, "plan": body.plan, "lookup_key": PLANS[body.plan]["lookup_key"]}
    legal = f"By subscribing you agree to the [Terms]({origin}/terms) and [Privacy Policy]({origin}/privacy)."
    base = dict(
        customer=customer, client_reference_id=user.id, mode="subscription",
        line_items=[{"price": price.id, "quantity": 1}],
        success_url=f"{origin}/portal/billing?session_id={{CHECKOUT_SESSION_ID}}",
        cancel_url=f"{origin}/portal/billing?checkout=cancelled",
        metadata=meta, subscription_data={"metadata": meta},
    )
    session = await _create_session(base, {"consent_collection": {"terms_of_service": "required"},
                                           "custom_text": {"terms_of_service_acceptance": {"message": legal}}})
    await db.payment_transactions.insert_one({
        "session_id": session.id, "user_id": user.id, "lookup_key": meta["lookup_key"], "plan": body.plan,
        "amount": float(PLANS[body.plan]["price"]), "currency": "usd", "status": "initiated", "payment_status": "pending",
        "created_at": now_iso(), "updated_at": now_iso()})
    return {"checkout_url": session.url, "session_id": session.id}


async def _complete_session(s) -> Optional[dict]:
    uid = (s.get("metadata") or {}).get("user_id") or s.get("client_reference_id")
    if s.get("status") == "complete" or s.get("payment_status") == "paid":
        await db.payment_transactions.update_one(
            {"session_id": s["id"], "payment_status": {"$ne": "paid"}},
            {"$set": {"status": "completed", "payment_status": "paid", "stripe_subscription_id": s.get("subscription"), "updated_at": now_iso()}})
        if uid and s.get("subscription"):
            sub = await _s(stripe.Subscription.retrieve, s["subscription"])
            return await apply_subscription(uid, sub)
    return None


@router.get("/session/{session_id}")
async def session_status(session_id: str, user: User = Depends(require_client)):
    rec = await db.payment_transactions.find_one({"session_id": session_id, "user_id": user.id})
    if not rec:
        raise HTTPException(404, "Checkout session not found")
    try:
        s = await _s(stripe.checkout.Session.retrieve, session_id)
        await _complete_session(s)
    except stripe.error.StripeError:
        s = None
    rec = await db.payment_transactions.find_one({"session_id": session_id})
    doc = await db.users.find_one({"_id": user.id})
    return {"session_id": session_id, "status": rec["status"], "payment_status": rec["payment_status"],
            "billing": await billing_state(doc)}


@public.get("/payments/status/{session_id}")
async def payment_status(session_id: str):
    rec = await db.payment_transactions.find_one({"session_id": session_id})
    if not rec:
        raise HTTPException(404, "Transaction not found")
    return {"session_id": session_id, "status": rec["status"], "payment_status": rec["payment_status"]}


class PortalIn(BaseModel):
    origin_url: Optional[str] = Field(default=None, max_length=300)


@router.post("/portal")
async def billing_portal(body: PortalIn, user: User = Depends(require_client)):
    doc = await db.users.find_one({"_id": user.id})
    if not doc.get("stripe_customer_id"):
        raise HTTPException(409, "Subscribe to a plan first")
    s = await _s(stripe.billing_portal.Session.create, customer=doc["stripe_customer_id"],
                 return_url=f"{os.environ['PUBLIC_BASE_URL'].rstrip('/')}/portal/billing")
    return {"url": s.url}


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
        elif t.startswith("customer.subscription."):
            uid = (obj.get("metadata") or {}).get("user_id")
            if not uid:
                u = await db.users.find_one({"stripe_customer_id": obj.get("customer")}, {"_id": 1})
                uid = u and u["_id"]
            if uid:
                await apply_subscription(uid, obj)
        elif t in ("invoice.payment_failed", "invoice.paid") and obj.get("subscription"):
            u = await db.users.find_one({"stripe_subscription_id": obj["subscription"]})
            if u:
                await sync_user(u)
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


@admin.post("/clients/{cid}/billing/cancel", response_model=BillingOut)
async def admin_cancel(cid: str):
    doc = await _client_doc(cid)
    if doc.get("stripe_subscription_id"):
        sub = await _s(stripe.Subscription.cancel, doc["stripe_subscription_id"])
        doc = await apply_subscription(cid, sub)
    else:
        await db.users.update_one({"_id": cid}, {"$set": {"plan_status": "Inactive", "stripe_status": "canceled", "plan_updated_at": now_iso()}})
        doc = await db.users.find_one({"_id": cid})
    return await billing_state(doc)


class ToolsIn(BaseModel):
    suspended: Optional[bool] = None
    chat_limit_override: Optional[int] = Field(default=None, ge=0, le=1000000)
    email_limit_override: Optional[int] = Field(default=None, ge=0, le=1000000)


@admin.patch("/clients/{cid}/tools", response_model=BillingOut)
async def admin_tools(cid: str, body: ToolsIn):
    await _client_doc(cid)
    upd = body.model_dump(exclude_unset=True)
    if upd:
        await db.users.update_one({"_id": cid}, {"$set": upd})
    return await billing_state(await db.users.find_one({"_id": cid}))
