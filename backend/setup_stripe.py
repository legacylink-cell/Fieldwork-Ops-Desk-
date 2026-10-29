import os
import logging

import stripe

logger = logging.getLogger("fieldwork.stripe")

DESCRIPTOR = "FIELDWORK"
CATALOG = [
    {"emergent_product_id": "fieldwork_starter", "name": "Fieldwork Starter", "tax_code": "txcd_10103001",
     "description": "Website chat assistant trained on your site. 500 chats a month, 1 domain.",
     "prices": [{"lookup_key": "fw_starter_monthly", "amount": 4900, "currency": "usd", "interval": "month"}]},
    {"emergent_product_id": "fieldwork_growth", "name": "Fieldwork Growth", "tax_code": "txcd_10103001",
     "description": "All self-serve tools: chat assistant, reply drafting, review replies and lead follow-ups. 3,000 chats and 1,000 follow-up emails a month, 3 domains.",
     "prices": [{"lookup_key": "fw_growth_monthly", "amount": 14900, "currency": "usd", "interval": "month"}]},
    {"emergent_product_id": "fieldwork_pro", "name": "Fieldwork Pro", "tax_code": "txcd_10103001",
     "description": "All self-serve tools with unlimited chats, 10,000 follow-up emails a month and 10 domains.",
     "prices": [{"lookup_key": "fw_pro_monthly", "amount": 39900, "currency": "usd", "interval": "month"}]},
]


def ensure_tax_settings():
    s = stripe.tax.Settings.retrieve()
    if s.head_office and getattr(s.head_office, "address", None):
        return
    stripe.tax.Settings.modify(
        head_office={"address": {"country": "US", "line1": "548 Market St", "city": "San Francisco", "state": "CA", "postal_code": "94104"}},
        defaults={"tax_behavior": "exclusive"},
    )


def get_or_create_product(entry):
    want = {"name": entry["name"], "description": entry["description"], "statement_descriptor": DESCRIPTOR}
    for p in stripe.Product.list(active=True).auto_paging_iter():
        if p.to_dict().get("metadata", {}).get("emergent_product_id") == entry["emergent_product_id"]:
            if any(p.get(k) != v for k, v in want.items()):
                p = stripe.Product.modify(p.id, **want)
            return p
    return stripe.Product.create(**want, tax_code=entry.get("tax_code"),
                                 metadata={"managed_by": "emergent", "emergent_product_id": entry["emergent_product_id"]})


def ensure_price(product, p):
    existing = stripe.Price.list(lookup_keys=[p["lookup_key"]], active=True, limit=1).data
    if existing and (existing[0].unit_amount != p["amount"] or existing[0].currency != p["currency"]):
        stripe.Price.modify(existing[0].id, active=False)
        existing = []
    if existing:
        return existing[0]
    return stripe.Price.create(product=product.id, unit_amount=p["amount"], currency=p["currency"], lookup_key=p["lookup_key"],
                               transfer_lookup_key=True, recurring={"interval": p["interval"]})


def ensure_portal_config(products_prices):
    products = [{"product": prod.id, "prices": [price.id], "adjustable_quantity": {"enabled": False}} for prod, price in products_prices]
    features = {
        "invoice_history": {"enabled": True},
        "payment_method_update": {"enabled": True},
        "subscription_cancel": {"enabled": True, "mode": "immediately"},
        "subscription_update": {"enabled": True, "default_allowed_updates": ["price"], "proration_behavior": "create_prorations", "products": products},
    }
    existing = stripe.billing_portal.Configuration.list(is_default=True, active=True, limit=1).data
    if not existing:
        stripe.billing_portal.Configuration.create(business_profile={"headline": "Fieldwork billing"}, features=features)
        return
    cfg = stripe.billing_portal.Configuration.retrieve(existing[0].id, expand=["features.subscription_update.products"])
    key = lambda p: (p["product"], tuple(p["prices"]), p["adjustable_quantity"]["enabled"])  # noqa: E731
    if {key(p) for p in (cfg.to_dict()["features"]["subscription_update"].get("products") or [])} != {key(p) for p in products}:
        stripe.billing_portal.Configuration.modify(cfg.id, features=features)


def setup_stripe():
    stripe.api_key = os.environ["STRIPE_SECRET_KEY"]
    ensure_tax_settings()
    pairs = []
    for entry in CATALOG:
        prod = get_or_create_product(entry)
        for p in entry["prices"]:
            pairs.append((prod, ensure_price(prod, p)))
    ensure_portal_config(pairs)
    logger.info("Stripe catalog ready")


if __name__ == "__main__":
    from dotenv import load_dotenv
    from pathlib import Path
    load_dotenv(Path(__file__).parent / ".env")
    setup_stripe()
    print("ok")
