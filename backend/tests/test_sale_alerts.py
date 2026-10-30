import asyncio
import os
import uuid
from unittest import mock

import pytest

import core  # noqa: F401  (loads .env)
import sale_alerts


@pytest.fixture()
def scratch():
    from motor.motor_asyncio import AsyncIOMotorClient
    name = f"sale_scratch_{uuid.uuid4().hex[:8]}"
    cli = AsyncIOMotorClient(os.environ["MONGO_URL"])
    with mock.patch.object(sale_alerts, "db", cli[name]):
        yield cli[name]
    from pymongo import MongoClient
    MongoClient(os.environ["MONGO_URL"]).drop_database(name)


def _session(sid, live=False, tool="quote-generator"):
    return {"id": sid, "livemode": live, "metadata": {"user_id": "u1", "tool": tool}, "amount_total": 32100,
            "total_details": {"amount_discount": 1485}}


DOC = {"_id": "u1", "email": "maya@example.com", "name": "Maya Okafor", "company": "Northside Dental",
       "tools": {"quote-generator": {"status": "active", "source": "stripe"}, "review-replies": {"status": "active", "source": "comp"}}}


def test_alert_once_per_session_and_never_for_comps(scratch):
    sent = []

    async def fake_send(sid, subject, html, text):
        sent.append(subject)

    async def go():
        with mock.patch.object(sale_alerts, "_send", fake_send):
            r1 = await sale_alerts.sale_alert(_session("cs_test_1"), DOC)
            r2 = await sale_alerts.sale_alert(_session("cs_test_1"), DOC)  # webhook re-delivery
            r3 = await sale_alerts.sale_alert(_session("cs_test_2", tool="review-replies"), DOC)  # comped tool
            await asyncio.sleep(0.05)
        return r1, r2, r3
    r1, r2, r3 = asyncio.run(go())
    assert (r1, r2, r3) == (True, False, False)
    assert sent == ["[TEST] New sale: Quote Generator for Northside Dental"]


def test_first_live_sale_subject_then_regular(scratch):
    sent = []

    async def fake_send(sid, subject, html, text):
        sent.append(subject)

    async def go():
        with mock.patch.object(sale_alerts, "_send", fake_send):
            await sale_alerts.sale_alert(_session("cs_test_a"), DOC)
            await sale_alerts.sale_alert(_session("cs_live_1", live=True), DOC)
            await sale_alerts.sale_alert(_session("cs_live_2", live=True), DOC)
            await asyncio.sleep(0.05)
    asyncio.run(go())
    assert sent == ["[TEST] New sale: Quote Generator for Northside Dental",
                    "Your first Fieldwork sale: Quote Generator for Northside Dental",
                    "New sale: Quote Generator for Northside Dental"]


def test_alert_body_details():
    subject, html, text = sale_alerts.build_alert(_session("cs_test_9"), DOC, False)
    for s in ("Maya Okafor", "maya@example.com", "Northside Dental", "Quote Generator", "$321", "$14.85", "/admin/clients/u1", "test-mode"):
        assert s in text, s
    assert "\u2014" not in text and "\u2013" not in text
