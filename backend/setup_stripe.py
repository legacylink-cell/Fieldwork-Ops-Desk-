import os
import logging

import stripe

logger = logging.getLogger("fieldwork.stripe")

CATALOG = [
    {"emergent_product_id": "fieldwork_starter", "name": "Fieldwork Starter", "tax_code": "txcd_10103001",
     "prices": [{"lookup_key": "fw_starter_monthly", "amount": 4900, "currency": "usd", "interval": "month"}]},
    {"emergent_product_id": "fieldwork_growth", "name": "Fieldwork Growth", "tax_code": "txcd_10103001",
     "prices": [{"lookup_key": "fw_growth_monthly", "amount": 14900, "currency": "usd", "interval": "month"}]},
    {"emergent_product_id": "fieldwork_pro", "name": "Fieldwork Pro", "tax_code": "txcd_10103001",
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
    for p in stripe.Product.list(active=True).auto_paging_iter():
        if p.to_dict().get("metadata", {}).get("emergent_product_id") == entry["emergent_product_id"]:
            return p
    return stripe.Product.create(name=entry["name"], tax_code=entry.get("tax_code"),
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
    if stripe.billing_portal.Configuration.list(is_default=True, active=True, limit=1).data:
        return
    stripe.billing_portal.Configuration.create(
        business_profile={"headline": "Fieldwork billing"},
        features={
            "invoice_history": {"enabled": True},
            "payment_method_update": {"enabled": True},
            "subscription_cancel": {"enabled": True, "mode": "immediately"},
            "subscription_update": {"enabled": True, "default_allowed_updates": ["price"], "proration_behavior": "create_prorations",
                                    "products": [{"product": prod.id, "prices": [price.id]} for prod, price in products_prices]},
        },
    )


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
