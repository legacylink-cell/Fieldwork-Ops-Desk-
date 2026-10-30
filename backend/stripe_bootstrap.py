import asyncio
import base64
import hashlib
import logging
import os
import re

import stripe
from core import db, env, now_iso
from cryptography.fernet import Fernet
from tool_catalog import (
    BUNDLE_COUPON,
    BUNDLE_MIN,
    BUNDLE_PERCENT,
    TOOLS,
    monthly_lookup,
    setup_lookup,
)

logger = logging.getLogger("fieldwork.stripe")
PLACEHOLDER = "sk_test_emergent"
DESCRIPTOR = "FIELDWORK"
EVENTS = ["checkout.session.completed", "checkout.session.expired", "checkout.session.async_payment_failed",
          "customer.subscription.created", "customer.subscription.updated", "customer.subscription.deleted",
          "invoice.paid", "invoice.payment_failed", "charge.refunded"]
STATUS: dict = {}
_stored_secret: dict = {}


def active_key() -> tuple:
    byok = env("STRIPE_API_KEY")
    if byok and byok != PLACEHOLDER:
        return byok, "STRIPE_API_KEY"
    return os.environ.get("STRIPE_SECRET_KEY", ""), "STRIPE_SECRET_KEY"


def key_mode(key: str):
    """Mode from the key prefix: sk_/rk_ live or test. None if unrecognised."""
    for p, m in (("sk_live_", "live"), ("rk_live_", "live"), ("sk_test_", "test"), ("rk_test_", "test")):
        if (key or "").startswith(p):
            return m
    return None


RESOURCE_NAMES = {"product": "Products", "plan": "Prices", "price": "Prices", "coupon": "Coupons", "customer": "Customers",
                  "checkout_session": "Checkout Sessions", "subscription": "Subscriptions", "invoice": "Invoices",
                  "invoice_item": "Invoice items", "webhook": "Webhook endpoints", "webhook_endpoint": "Webhook endpoints",
                  "billing_portal_configuration": "Customer portal (configurations)", "billing_portal_session": "Customer portal (sessions)",
                  "portal_configuration": "Customer portal (configurations)", "event": "Events", "charge": "Charges",
                  "payment_intent": "PaymentIntents", "account": "Account"}


def permission_message(e: Exception):
    """Plain message for a restricted key missing a permission, else None."""
    if getattr(e, "http_status", None) != 403 and not isinstance(e, stripe.PermissionError):
        return None
    m = re.search(r"rak_([a-z_]+?)_(read|write)", str(getattr(e, "user_message", None) or e))
    res = f"{RESOURCE_NAMES.get(m.group(1), m.group(1).replace('_', ' ').title())} ({m.group(2).title()})" if m else "unknown resource"
    return f"Stripe key is missing permission: {res}. Add it in Stripe → Developers → API keys."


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


async def _products_by_meta() -> dict:
    out = {}
    for p in (await _s(stripe.Product.list, limit=100)).auto_paging_iter():
        meta = p.to_dict().get("metadata", {})
        if meta.get("fieldwork_tool"):
            out[(meta["fieldwork_tool"], meta.get("kind", "monthly"))] = p
        elif meta.get("fieldwork_plan") or meta.get("emergent_product_id"):
            out[("legacy_plan", p.id)] = p
    return out


async def _ensure_product(existing, slug, kind, name, desc):
    want = {"name": name, "description": desc, "statement_descriptor": DESCRIPTOR, "active": True}
    meta = {"fieldwork_tool": slug, "kind": kind}
    found = existing.get((slug, kind))
    if not found:
        return await _s(stripe.Product.create, **want, metadata=meta), "created"
    if any(found.get(k) != v for k, v in want.items()):
        return await _s(stripe.Product.modify, found.id, **want, metadata=meta), "updated"
    return found, "ok"


async def _ensure_price(lk, product, amount, recurring):
    existing = (await _s(stripe.Price.list, lookup_keys=[lk], active=True, limit=1)).data
    if existing:
        p = existing[0]
        same_kind = bool(p.recurring) == recurring and (not recurring or p.recurring.interval == "month")
        if p.unit_amount == amount and p.currency == "usd" and same_kind and p.product == product.id:
            return p, "ok"
        await _s(stripe.Price.modify, p.id, active=False)
    extra = {"recurring": {"interval": "month"}} if recurring else {}
    p = await _s(stripe.Price.create, product=product.id, unit_amount=amount, currency="usd", lookup_key=lk,
                 transfer_lookup_key=True, metadata={"fieldwork_price": lk}, **extra)
    return p, "created"


async def _archive_legacy(existing) -> int:
    from tool_catalog import REMOVED
    n = 0
    for (k, _), p in existing.items():
        if (k != "legacy_plan" and k not in REMOVED) or not p.active:
            continue
        for pr in (await _s(stripe.Price.list, product=p.id, active=True, limit=100)).auto_paging_iter():
            await _s(stripe.Price.modify, pr.id, active=False)
        await _s(stripe.Product.modify, p.id, active=False)
        n += 1
    return n


async def _ensure_coupon(monthly_ids) -> str:
    try:
        c = (await _s(stripe.Coupon.retrieve, BUNDLE_COUPON, expand=["applies_to"])).to_dict()
        if c.get("percent_off") == BUNDLE_PERCENT and set((c.get("applies_to") or {}).get("products") or []) == set(monthly_ids):
            return "ok"
        await _s(stripe.Coupon.delete, BUNDLE_COUPON)
    except stripe.error.InvalidRequestError:
        pass
    await _s(stripe.Coupon.create, id=BUNDLE_COUPON, name=f"{BUNDLE_MIN}+ tools: {BUNDLE_PERCENT}% off monthly", percent_off=BUNDLE_PERCENT,
             duration="forever", applies_to={"products": monthly_ids})
    return "created"


async def _ensure_portal(return_url):
    """Own portal configuration (the default one may still reference archived plan prices)."""
    features = {
        "invoice_history": {"enabled": True},
        "payment_method_update": {"enabled": True},
        "subscription_cancel": {"enabled": True, "mode": "at_period_end"},
        "subscription_update": {"enabled": False},
    }
    mine = [c for c in (await _s(stripe.billing_portal.Configuration.list, active=True, limit=50)).auto_paging_iter()
            if (c.get("metadata") or {}).get("fieldwork") == "tools"]
    if not mine:
        c = await _s(stripe.billing_portal.Configuration.create, business_profile={"headline": "Fieldwork billing"},
                     features=features, default_return_url=return_url, metadata={"fieldwork": "tools"})
        STATUS["portal_config"] = c.id
        return "created"
    c = mine[0]
    STATUS["portal_config"] = c.id
    f = c.to_dict()["features"]
    if (f["subscription_cancel"]["enabled"] and f["subscription_cancel"].get("mode") == "at_period_end"
            and not f["subscription_update"]["enabled"] and c.get("default_return_url") == return_url):
        return "ok"
    await _s(stripe.billing_portal.Configuration.modify, c.id, features=features, default_return_url=return_url)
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
        status["mode"] = key_mode(key) or "test"
        try:
            acct_id = (await _s(stripe.Account.retrieve)).id
        except stripe.StripeError as e:  # restricted keys may not read the account: optional
            if not permission_message(e):
                raise
            acct_id = os.environ.get("STRIPE_ACCOUNT_ID") or "account"
        status["account"] = mask(acct_id)
        base = os.environ["PUBLIC_BASE_URL"].rstrip("/")
        existing = await _products_by_meta()
        counts = {"created": 0, "updated": 0, "ok": 0}
        monthly_ids = []
        for t in TOOLS:
            mp, r1 = await _ensure_product(existing, t["slug"], "monthly", f"Fieldwork {t['name']}", t["summary"] or t["name"])
            sp, r2 = await _ensure_product(existing, t["slug"], "setup", f"Fieldwork {t['name']} setup", f"One-time setup for {t['name']}")
            _, r3 = await _ensure_price(monthly_lookup(t["slug"]), mp, t["monthly"] * 100, True)
            _, r4 = await _ensure_price(setup_lookup(t["slug"]), sp, t["setup"] * 100, False)
            monthly_ids.append(mp.id)
            for r in (r1, r2, r3, r4):
                counts[r] += 1
        if monthly_ids:
            # Confirm the mode from Stripe itself (livemode on a real object), not only the key prefix.
            api_mode = "live" if mp.get("livemode") else "test"
            if api_mode != status["mode"]:
                logger.warning("Stripe key prefix says %s but the API says %s; using %s", status["mode"], api_mode, api_mode)
            status["mode"] = api_mode
        status["items"]["tool products + prices"] = "ok" if counts["ok"] == 4 * len(TOOLS) else f"{counts['created']} created, {counts['updated']} updated"
        status["items"]["legacy plans archived"] = str(await _archive_legacy(existing))
        status["items"]["bundle discount"] = await _ensure_coupon(monthly_ids)
        status["items"]["billing portal"] = await _ensure_portal(f"{base}/portal/billing")
        status["items"]["webhook"], status["webhook_secret"] = await _ensure_webhook(
            f"{base}/api/stripe/webhook", acct_id, status["mode"], source == "STRIPE_SECRET_KEY" and bool(os.environ.get("STRIPE_WEBHOOK_SECRET")))
    except Exception as e:  # noqa: BLE001
        status["error"] = permission_message(e) or str(getattr(e, "user_message", None) or e)[:200]
    STATUS.clear()
    STATUS.update(status)
    items = " ".join(f"{k.replace(' ', '_')}={v}" for k, v in status["items"].items())
    logger.info("Stripe bootstrap: mode=%s account=%s key=%s %s webhook_secret=%s%s", status["mode"], status["account"], source,
                items, status["webhook_secret"], f" error={status['error']}" if status["error"] else "")
    return status
