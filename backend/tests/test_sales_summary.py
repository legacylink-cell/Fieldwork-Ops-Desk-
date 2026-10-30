import asyncio
import os
import uuid
from datetime import datetime, timezone
from unittest import mock

import pytest
import requests

import core  # noqa: F401  (loads .env)
import sales
from tool_catalog import BY_SLUG

NOW = datetime(2026, 10, 30, 18, 0, tzinfo=timezone.utc)
THIS_MONTH, LAST_MONTH = 1792022400, 1790000000  # 2026-10-15, 2026-09-21
M = {s: BY_SLUG[s]["monthly"] * 100 for s in ("quote-generator", "invoice-chaser", "support-triage", "crm-data-entry", "review-replies")}


@pytest.fixture()
def scratch():
    from motor.motor_asyncio import AsyncIOMotorClient
    from pymongo import MongoClient
    name = f"sales_scratch_{uuid.uuid4().hex[:8]}"
    with mock.patch.object(sales, "db", AsyncIOMotorClient(os.environ["MONGO_URL"])[name]):
        yield
    MongoClient(os.environ["MONGO_URL"]).drop_database(name)


def paid(live=True):
    return {"status": "active", "source": "stripe", "livemode": live}


async def seed(live: bool):
    db = sales.db
    a = {"_id": "ua", "role": "client", "tools": {
        "quote-generator": paid(live), "invoice-chaser": paid(live), "support-triage": paid(live),  # 3 renewing: 15% off
        "review-replies": {"status": "active", "source": "comp"},                                     # comped
        "crm-data-entry": {"status": "canceling", "source": "stripe", "livemode": live},             # cancellation pending
        "weekly-ops-report": {"status": "payment_issue", "source": "stripe", "livemode": live}}}     # past due
    b = {"_id": "ub", "role": "client", "tools": {"crm-data-entry": paid(live)}}                     # 1 tool: full price
    c = {"_id": "uc", "role": "client", "trial": {"status": "running", "started_at": "2026-10-25T00:00:00+00:00", "ends_at": "2099-01-01T00:00:00+00:00"},
         "tools": {"lead-follow-up": {"status": "inactive"}}}  # on trial
    t = {"_id": "ut", "role": "client", "tools": {"quote-generator": paid(not live)}}                 # other mode
    await db.users.insert_many([a, b, c, t])
    for mode in (live, not live):
        k = "" if mode == live else "x"
        await sales.record_checkout({"id": f"cs_{k}1", "livemode": mode, "currency": "usd", "amount_total": 482100, "created": THIS_MONTH,
                                     "invoice": f"in_{k}1", "metadata": {"tool": "quote-generator"}}, "ua")
        await sales.record_checkout({"id": f"cs_{k}2", "livemode": mode, "currency": "usd", "amount_total": 300000, "created": LAST_MONTH,
                                     "invoice": f"in_{k}2", "metadata": {"tool": "crm-data-entry"}}, "ub")
        await sales.record_invoice_paid({"id": f"in_{k}3", "livemode": mode, "currency": "usd", "amount_paid": 12665,
                                         "status_transitions": {"paid_at": THIS_MONTH}}, "ua")  # renewal, discounted
        await sales.record_refunds({"id": f"ch_{k}1", "livemode": mode, "currency": "usd",
                                    "refunds": {"data": [{"id": f"re_{k}1", "amount": 50000, "status": "succeeded", "created": THIS_MONTH}]}})


def run(live: bool):
    async def go():
        await seed(live)
        # Webhook re-deliveries change nothing.
        await sales.record_checkout({"id": "cs_1", "livemode": live, "currency": "usd", "amount_total": 482100, "created": THIS_MONTH,
                                     "invoice": "in_1", "metadata": {"tool": "quote-generator"}}, "ua")
        await sales.record_invoice_paid({"id": "in_1", "livemode": live, "currency": "usd", "amount_paid": 482100,
                                         "status_transitions": {"paid_at": THIS_MONTH}}, "ua")
        with mock.patch.object(sales, "IS_PROD", live):
            return await sales.sales_summary(NOW)
    return asyncio.run(go())


EXPECTED_MRR = round(M["quote-generator"] * 0.85) + round(M["invoice-chaser"] * 0.85) + round(M["support-triage"] * 0.85) + M["crm-data-entry"]


def test_production_counts_live_only_to_the_cent(scratch):
    s = run(live=True)
    assert s.total_sales == 2
    assert s.revenue_cents == 482100 + 300000 + 12665 - 50000
    assert s.month_cents == 482100 + 12665 - 50000           # last month's payment excluded, refund this month deducted
    assert s.mrr_cents == EXPECTED_MRR                         # comp, canceling, past due, trial and test-mode excluded
    assert s.live_only and not s.empty


def test_preview_counts_test_mode_only(scratch):
    s = run(live=False)
    assert (s.total_sales, s.revenue_cents, s.mrr_cents) == (2, 482100 + 300000 + 12665 - 50000, EXPECTED_MRR)
    assert not s.live_only


def test_empty_state(scratch):
    with mock.patch.object(sales, "IS_PROD", True):
        s = asyncio.run(sales.sales_summary(NOW))
    assert (s.total_sales, s.revenue_cents, s.month_cents, s.mrr_cents, s.empty) == (0, 0, 0, 0, True)


def test_month_start_is_chicago():
    assert sales._month_start_utc(NOW) == "2026-10-01T05:00:00+00:00"
    assert sales._month_start_utc(datetime(2026, 12, 1, 3, 0, tzinfo=timezone.utc)) == "2026-11-01T05:00:00+00:00"


def test_endpoint_is_admin_only():
    api = open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].split()[0].strip('"') + "/api"
    assert requests.get(f"{api}/admin/sales-summary", timeout=20).status_code == 401
    c = requests.Session()
    assert c.post(f"{api}/auth/login", json={"email": os.environ["NORTHSIDE_EMAIL"], "password": os.environ["NORTHSIDE_PASSWORD"]}, timeout=20).ok
    r = c.get(f"{api}/admin/sales-summary", timeout=20)
    assert r.status_code == 403 and "revenue_cents" not in r.text
    a = requests.Session()
    assert a.post(f"{api}/auth/login", json={"email": os.environ["ADMIN_EMAIL"], "password": os.environ["ADMIN_PASSWORD"]}, timeout=20).ok
    body = a.get(f"{api}/admin/sales-summary", timeout=20).json()
    assert set(body) >= {"total_sales", "revenue_cents", "month_cents", "mrr_cents", "live_only", "empty"}
