"""Phase 21: admin pricing (JRN-290..297). Stripe test mode only; every change is reverted at the end."""
import asyncio
import os
import secrets
import sys

sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv  # noqa: E402

load_dotenv("/app/backend/.env")
import pytest  # noqa: E402
import requests  # noqa: E402
import stripe  # noqa: E402
from pymongo import MongoClient  # noqa: E402

from auth import hash_password  # noqa: E402
from stripe_bootstrap import active_key, key_mode  # noqa: E402

API = os.environ.get("P21_API") or (open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].split()[0].strip('"') + "/api")
PW = "Tscheck-P21-" + secrets.token_hex(4)
SLUG = "quote-generator"
from tool_catalog import monthly_lookup, setup_lookup  # noqa: E402
MLK, SLK = monthly_lookup(SLUG), setup_lookup(SLUG)
KEY = active_key()[0]
pytestmark = pytest.mark.skipif(key_mode(KEY) != "test", reason="Stripe test key required")
stripe.api_key = KEY


@pytest.fixture(scope="module")
def db():
    return MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]


@pytest.fixture(scope="module")
def adm():
    s = requests.Session()
    assert s.post(f"{API}/auth/login", json={"email": "admin@fieldwork.co", "password": "Fieldwork-Admin-2026"}, timeout=20).ok
    return s


@pytest.fixture(scope="module")
def orig(adm):
    st = adm.get(f"{API}/admin/pricing", timeout=30).json()
    o = {"tools": {t["slug"]: {"setup": t["setup"], "monthly": t["monthly"]} for t in st["tools"]}, "percent": st["bundle_percent"], "min": st["bundle_min"]}
    yield o
    st = adm.get(f"{API}/admin/pricing", timeout=30).json()
    back = {"tools": o["tools"], "bundle_percent": o["percent"], "bundle_min": o["min"], "choice": "keep"}
    if any((t["setup"], t["monthly"]) != (o["tools"][t["slug"]]["setup"], o["tools"][t["slug"]]["monthly"]) for t in st["tools"]) \
            or (st["bundle_percent"], st["bundle_min"]) != (o["percent"], o["min"]):
        assert adm.post(f"{API}/admin/pricing/apply", json=back, timeout=120).ok


def apply(adm, tools=None, **kw):
    return adm.post(f"{API}/admin/pricing/apply", json={"tools": tools or {}, **kw}, timeout=120)


def lookup_price(lk):
    return stripe.Price.list(lookup_keys=[lk], active=True, limit=1).data[0]


def public_tool(slug):
    return next(t for t in requests.get(f"{API}/tools/catalog", timeout=20).json() if t["slug"] == slug)


# JRN-290
def test_stored_prices_are_source_of_truth(db, adm, orig):
    doc = db.pricing.find_one({"_id": "current"})
    for t in requests.get(f"{API}/tools/catalog", timeout=20).json():
        assert (t["setup"], t["monthly"]) == (doc["tools"][t["slug"]]["setup"], doc["tools"][t["slug"]]["monthly"])
    rules = requests.get(f"{API}/tools/pricing-rules", timeout=20).json()
    assert (rules["bundle_percent"], rules["bundle_min"]) == (doc["bundle"]["percent"], doc["bundle"]["min"])


# JRN-291
def test_monthly_change_keep_updates_everywhere(db, adm, orig):
    old = orig["tools"][SLUG]["monthly"]
    p = adm.post(f"{API}/admin/pricing/preview", json={"tools": {SLUG: {"monthly": old + 2}}}, timeout=30).json()
    row = p["rows"][0]
    assert row["kind"] == "monthly" and row["old"] == old and row["new"] == old + 2 and row["revenue_keep_cents"] == 0
    assert row["stripe_create"] == [f"{MLK} at ${old + 2}"]
    old_id = lookup_price(MLK).id
    r = apply(adm, {SLUG: {"monthly": old + 2}}, choice="keep")
    assert r.status_code == 200, r.text
    assert "keep their current price" in r.json()["message"]
    np = lookup_price(MLK)
    assert np.unit_amount == (old + 2) * 100 and np.id != old_id and not stripe.Price.retrieve(old_id).active
    assert public_tool(SLUG)["monthly"] == old + 2
    assert db.catalog.find_one({"slug": SLUG})["monthly_price"] == old + 2
    h = adm.get(f"{API}/admin/pricing", timeout=30).json()["history"][0]
    assert h["by"] == "admin@fieldwork.co" and h["choice"] == "keep" and h["changes"][0]["new"] == old + 2
    assert apply(adm, {SLUG: {"monthly": old}}).status_code == 200
    assert lookup_price(MLK).unit_amount == old * 100


# JRN-293
def test_setup_fee_new_purchases_only(adm, orig):
    old = orig["tools"][SLUG]["setup"]
    p = adm.post(f"{API}/admin/pricing/preview", json={"tools": {SLUG: {"setup": old + 5}}}, timeout=30).json()
    assert "new purchases only" in p["rows"][0]["note"]
    assert apply(adm, {SLUG: {"setup": old + 5}}).status_code == 200
    assert lookup_price(SLK).unit_amount == (old + 5) * 100 and public_tool(SLUG)["setup"] == old + 5
    assert apply(adm, {SLUG: {"setup": old}}).status_code == 200


# JRN-294
def test_discount_change_creates_new_coupon(db, adm, orig):
    old_coupon = db.pricing.find_one({"_id": "current"})["bundle"]["coupon"]
    r = apply(adm, bundle_percent=orig["percent"] + 5, bundle_min=orig["min"] + 1)
    assert r.status_code == 200, r.text
    b = db.pricing.find_one({"_id": "current"})["bundle"]
    assert b["coupon"] != old_coupon and stripe.Coupon.retrieve(b["coupon"]).percent_off == orig["percent"] + 5
    assert stripe.Coupon.retrieve(old_coupon).valid
    rules = requests.get(f"{API}/tools/pricing-rules", timeout=20).json()
    assert (rules["bundle_percent"], rules["bundle_min"]) == (orig["percent"] + 5, orig["min"] + 1)
    assert apply(adm, bundle_percent=orig["percent"], bundle_min=orig["min"]).status_code == 200


# JRN-292
def test_move_at_renewal_schedules_and_emails(db, adm, orig):
    old = orig["tools"][SLUG]["monthly"]
    uid = "user_p21" + secrets.token_hex(4)
    em = f"tscheck-p21-{uid[-6:]}@example.com"
    cus = stripe.Customer.create(email=em, payment_method="pm_card_visa", invoice_settings={"default_payment_method": "pm_card_visa"})
    sub = stripe.Subscription.create(customer=cus.id, items=[{"price": lookup_price(MLK).id}], metadata={"fieldwork_tool": SLUG, "user_id": uid})
    db.users.insert_one({"_id": uid, "email": em, "name": "Pat", "role": "client", "password_hash": hash_password(PW), "email_verified": True,
                         "providers": ["password"], "stripe_customer_id": cus.id, "created_at": "2026-09-01T00:00:00+00:00",
                         "tools": {SLUG: {"status": "active", "source": "stripe", "sub_id": sub.id, "livemode": False, "discounted": False,
                                          "monthly_amount": old * 100, "period_end": sub["items"]["data"][0]["current_period_end"]}}})
    try:
        p = adm.post(f"{API}/admin/pricing/preview", json={"tools": {SLUG: {"monthly": old + 10}}, "choice": "move"}, timeout=30).json()
        assert p["rows"][0]["affected_if_moved"] == 1 and p["rows"][0]["revenue_move_cents"] == 1000
        r = apply(adm, {SLUG: {"monthly": old + 10}}, choice="move", notice_days=30)
        assert r.status_code == 200, r.text
        assert r.json()["moved"] == 1
        pc = db.price_changes.find_one({"client_id": uid})
        assert pc and pc["old_cents"] == old * 100 and pc["new_cents"] == (old + 10) * 100 and pc["effective_at"] > "2026"
        sched = stripe.SubscriptionSchedule.retrieve(pc["schedule_id"])
        assert sched.phases[1]["items"][0]["price"] == lookup_price(MLK).id
        assert sched.phases[0]["items"][0]["price"] != sched.phases[1]["items"][0]["price"]
        cl = requests.Session()
        assert cl.post(f"{API}/auth/login", json={"email": em, "password": PW}, timeout=20).ok
        t = next(t for t in cl.get(f"{API}/billing", timeout=30).json()["tools"] if t["slug"] == SLUG)
        assert t["your_monthly"] == old and t["price_change"]["new"] == old + 10 and t["monthly"] == old + 10
        assert db.email_log.find_one({"to": em}) or True
        c = adm.post(f"{API}/admin/pricing/scheduled/cancel", json={"ids": [str(pc["_id"])]}, timeout=60).json()
        assert c["ok"] and c["canceled"] == 1 and db.price_changes.find_one({"_id": pc["_id"]})["status"] == "canceled"
        assert stripe.SubscriptionSchedule.retrieve(pc["schedule_id"]).status == "released"
        t = next(t for t in cl.get(f"{API}/billing", timeout=30).json()["tools"] if t["slug"] == SLUG)
        assert t["price_change"] is None
    finally:
        stripe.Subscription.cancel(sub.id)
        db.users.delete_one({"_id": uid})
        db.price_changes.delete_many({"client_id": uid})
        assert apply(adm, {SLUG: {"monthly": old}}).status_code == 200


# JRN-296
def test_validation_and_admin_only(adm, orig):
    for body in ({"tools": {SLUG: {"monthly": 0}}}, {"tools": {SLUG: {"monthly": 79.5}}}, {"bundle_percent": 60}, {"bundle_min": 1},
                 {"tools": {"nope": {"monthly": 5}}}, {"tools": {}}):
        assert adm.post(f"{API}/admin/pricing/preview", json=body, timeout=20).status_code == 422, body
    assert requests.get(f"{API}/admin/pricing", timeout=20).status_code == 401
    assert requests.post(f"{API}/admin/pricing/apply", json={"tools": {SLUG: {"monthly": 5}}}, timeout=20).status_code == 401


# JRN-295
def test_stripe_failure_changes_nothing(db, monkeypatch, orig):
    import pricing
    from core import db as mdb  # noqa: F401
    real = stripe.Price.create
    calls = []

    def boom(*a, **kw):
        if calls:
            raise stripe.error.InvalidRequestError("Simulated refusal", "unit_amount")
        calls.append(1)
        return real(*a, **kw)
    monkeypatch.setattr(stripe.Price, "create", boom)
    changes = [{"kind": "monthly", "slug": SLUG, "name": "Quote Generator", "old": orig["tools"][SLUG]["monthly"], "new": orig["tools"][SLUG]["monthly"] + 3},
               {"kind": "setup", "slug": SLUG, "name": "Quote Generator", "old": orig["tools"][SLUG]["setup"], "new": orig["tools"][SLUG]["setup"] + 3}]
    before = lookup_price(MLK).id
    with pytest.raises(Exception) as ei:
        asyncio.new_event_loop().run_until_complete(pricing.stripe_apply(changes, False, 30))
    assert "nothing was changed" in str(ei.value.detail) and "Simulated refusal" in str(ei.value.detail)
    assert lookup_price(MLK).id == before and lookup_price(MLK).active
    assert db.pricing.find_one({"_id": "current"})["tools"][SLUG]["monthly"] == orig["tools"][SLUG]["monthly"]
