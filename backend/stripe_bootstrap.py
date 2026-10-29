import os
import base64
import asyncio
import hashlib
import logging

import stripe
from cryptography.fernet import Fernet

from core import db, now_iso

logger = logging.getLogger("fieldwork.stripe")
PLACEHOLDER = "sk_test_emergent"
DESCRIPTOR = "FIELDWORK"
PLANS = [
    ("starter", "Fieldwork Starter", 4900, "Website chat assistant trained on your site. 500 chats a month, 1 domain."),
    ("growth", "Fieldwork Growth", 14900, "All self-serve tools: chat assistant, reply drafting, review replies and lead follow-ups. 3,000 chats and 1,000 follow-up emails a month, 3 domains."),
    ("pro", "Fieldwork Pro", 39900, "All self-serve tools with unlimited chats, 10,000 follow-up emails a month and 10 domains."),
]
EVENTS = ["checkout.session.completed", "checkout.session.expired", "checkout.session.async_payment_failed",
          "customer.subscription.created", "customer.subscription.updated", "customer.subscription.deleted",
          "invoice.paid", "invoice.payment_failed"]
STATUS: dict = {}
_stored_secret: dict = {}


def active_key() -> tuple:
    byok = os.environ.get("STRIPE_API_KEY", "")
    if byok and byok != PLACEHOLDER:
        return byok, "STRIPE_API_KEY"
    return os.environ.get("STRIPE_SECRET_KEY", ""), "STRIPE_SECRET_KEY"


def mask(v: str) -> str:
    return f"…{v[-4:]}" if v else "none"


def _fernet() -> Fernet:
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(os.environ["JWT_SECRET"].encode()).digest()))


def webhook_secrets() -> list:
    out = [_stored_secret[k] for k in ("value",) if _stored_secret.get(k)]
    if active_key()[1] == "STRIPE_SECRET_KEY" and os.environ.get("STRIPE_WEBHOOK_SECRET"):
        out.append(os.environ["STRIPE_WEBHOOK_SECRET"])
    return out


async def _s(fn, *a, **kw):
    return await asyncio.to_thread(fn, *a, **kw)


async def _ensure_product(plan, name, desc):
    want = {"name": name, "description": desc, "statement_descriptor": DESCRIPTOR}
    found = None
    for p in (await _s(stripe.Product.list, active=True, limit=100)).auto_paging_iter():
        meta = p.to_dict().get("metadata", {})
        if meta.get("fieldwork_plan") == plan:
            found = p
            break
        if not found and meta.get("emergent_product_id") == f"fieldwork_{plan}":
            found = p
    if not found:
        return await _s(stripe.Product.create, **want, metadata={"fieldwork_plan": plan}), "created"
    if any(found.get(k) != v for k, v in want.items()) or found.to_dict().get("metadata", {}).get("fieldwork_plan") != plan:
        return await _s(stripe.Product.modify, found.id, **want, metadata={"fieldwork_plan": plan}), "updated"
    return found, "ok"


async def _ensure_price(plan, product, amount):
    lk = f"fw_{plan}_monthly"
    existing = (await _s(stripe.Price.list, lookup_keys=[lk], active=True, limit=1)).data
    if existing:
        p = existing[0]
        if p.unit_amount == amount and p.currency == "usd" and p.recurring and p.recurring.interval == "month" and p.product == product.id:
            return p, "ok"
        await _s(stripe.Price.modify, p.id, active=False)
    p = await _s(stripe.Price.create, product=product.id, unit_amount=amount, currency="usd", lookup_key=lk,
                 transfer_lookup_key=True, recurring={"interval": "month"}, metadata={"fieldwork_plan": plan})
    return p, "created"


async def _ensure_portal(pairs, return_url):
    products = [{"product": prod.id, "prices": [price.id], "adjustable_quantity": {"enabled": False}} for prod, price in pairs]
    features = {
        "invoice_history": {"enabled": True},
        "payment_method_update": {"enabled": True},
        "subscription_cancel": {"enabled": True, "mode": "immediately"},
        "subscription_update": {"enabled": True, "default_allowed_updates": ["price"], "proration_behavior": "create_prorations", "products": products},
    }
    existing = (await _s(stripe.billing_portal.Configuration.list, is_default=True, active=True, limit=1)).data
    if not existing:
        await _s(stripe.billing_portal.Configuration.create, business_profile={"headline": "Fieldwork billing"},
                 features=features, default_return_url=return_url)
        return "created"
    cfg = (await _s(stripe.billing_portal.Configuration.retrieve, existing[0].id, expand=["features.subscription_update.products"])).to_dict()
    f = cfg["features"]

    def key(p):
        return (p["product"], tuple(p["prices"]), p["adjustable_quantity"]["enabled"])
    same = ({key(p) for p in f["subscription_update"].get("products") or []} == {key(p) for p in products}
            and f["subscription_cancel"]["enabled"] and f["subscription_update"]["enabled"] and cfg.get("default_return_url") == return_url)
    if same:
        return "ok"
    await _s(stripe.billing_portal.Configuration.modify, cfg["id"], features=features, default_return_url=return_url)
    return "updated"


async def _ensure_webhook(url, account, mode, use_env_secret):
    hooks = [w for w in (await _s(stripe.WebhookEndpoint.list, limit=100)).auto_paging_iter() if w.url == url]
    for w in hooks:
        if "*" not in w.enabled_events and not set(EVENTS) <= set(w.enabled_events):
            await _s(stripe.WebhookEndpoint.modify, w.id, enabled_events=sorted(set(w.enabled_events) | set(EVENTS)))
    doc_id = f"webhook:{account}:{mode}"
    if use_env_secret:
        if hooks:
            return "ok", "env"
        await _s(stripe.WebhookEndpoint.create, url=url, enabled_events=EVENTS, description="Fieldwork")
        logger.warning("Stripe webhook endpoint was missing and has been created; its secret will not match STRIPE_WEBHOOK_SECRET")
        return "created", "env (check secret)"
    stored = await db.stripe_config.find_one({"_id": doc_id})
    if stored and any(w.id == stored["endpoint_id"] for w in hooks):
        _stored_secret["value"] = _fernet().decrypt(stored["secret_enc"].encode()).decode()
        return "ok", "stored"
    for w in hooks:
        await _s(stripe.WebhookEndpoint.delete, w.id)
    w = await _s(stripe.WebhookEndpoint.create, url=url, enabled_events=EVENTS, description="Fieldwork")
    await db.stripe_config.update_one({"_id": doc_id}, {"$set": {
        "endpoint_id": w.id, "url": url, "secret_enc": _fernet().encrypt(w.secret.encode()).decode(), "updated_at": now_iso()}}, upsert=True)
    _stored_secret["value"] = w.secret
    return "created", "stored"


async def bootstrap() -> dict:
    key, source = active_key()
    status = {"key_var": source, "checked_at": now_iso(), "mode": None, "account": None, "items": {}, "webhook_secret": "missing", "error": None}
    try:
        if not key:
            raise RuntimeError("No Stripe secret key configured")
        stripe.api_key = key
        status["mode"] = "live" if key.startswith(("sk_live", "rk_live")) else "test"
        acct = await _s(stripe.Account.retrieve)
        status["account"] = mask(acct.id)
        base = os.environ["PUBLIC_BASE_URL"].rstrip("/")
        pairs = []
        for plan, name, amount, desc in PLANS:
            prod, ps = await _ensure_product(plan, name, desc)
            price, pr = await _ensure_price(plan, prod, amount)
            status["items"][f"{plan} product"] = ps
            status["items"][f"{plan} price"] = pr
            pairs.append((prod, price))
        status["items"]["billing portal"] = await _ensure_portal(pairs, f"{base}/portal/billing")
        status["items"]["webhook"], status["webhook_secret"] = await _ensure_webhook(
            f"{base}/api/stripe/webhook", acct.id, status["mode"], source == "STRIPE_SECRET_KEY" and bool(os.environ.get("STRIPE_WEBHOOK_SECRET")))
    except Exception as e:  # noqa: BLE001
        status["error"] = str(getattr(e, "user_message", None) or e)[:200]
    STATUS.clear()
    STATUS.update(status)
    items = " ".join(f"{k.replace(' ', '_')}={v}" for k, v in status["items"].items())
    logger.info("Stripe bootstrap: mode=%s account=%s key=%s %s webhook_secret=%s%s", status["mode"], status["account"], source,
                items, status["webhook_secret"], f" error={status['error']}" if status["error"] else "")
    return status
