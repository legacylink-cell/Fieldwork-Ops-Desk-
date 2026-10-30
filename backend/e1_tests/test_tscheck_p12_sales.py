"""Phase 12 sales summary: access, ledger math, mode separation, MRR rules. Fixture rows are tscheck-prefixed and removed."""
import httpx
from datetime import datetime, timezone, timedelta
from conftest import BASE, ADMIN, DEMO, login, register, mdb, sfx


def summ(c):
    r = c.get("/admin/sales-summary"); assert r.status_code == 200, r.text
    return r.json()


def test_access_control():
    assert httpx.get(f"{BASE}/admin/sales-summary").status_code == 401
    r = login(*DEMO).get("/admin/sales-summary")
    assert r.status_code == 403 and "mrr_cents" not in r.text
    s = summ(login(*ADMIN))
    for k in ("total_sales", "revenue_cents", "month_cents", "mrr_cents"):
        assert isinstance(s[k], int)
    assert s["live_only"] is False  # preview


def test_ledger_refund_month_mode():
    a = login(*ADMIN); db = mdb(); tag = "tscheck-p12-" + sfx()
    now = datetime.now(timezone.utc)
    last_month = (now.replace(day=1) - timedelta(days=3)).isoformat()
    b0 = summ(a)
    rows = [
        {"_id": f"sale:{tag}", "kind": "sale", "livemode": False, "currency": "usd", "amount": 97900, "created": now.isoformat()},
        {"_id": f"inv:{tag}", "kind": "payment", "livemode": False, "currency": "usd", "amount": 97900, "created": now.isoformat()},
        {"_id": f"inv:{tag}-old", "kind": "payment", "livemode": False, "currency": "usd", "amount": 7900, "created": last_month},
        {"_id": f"ref:{tag}", "kind": "refund", "livemode": False, "currency": "usd", "amount": 10000, "created": now.isoformat()},
        {"_id": f"sale:{tag}-live", "kind": "sale", "livemode": True, "currency": "usd", "amount": 50000, "created": now.isoformat()},
        {"_id": f"inv:{tag}-live", "kind": "payment", "livemode": True, "currency": "usd", "amount": 50000, "created": now.isoformat()},
        {"_id": f"inv:{tag}-eur", "kind": "payment", "livemode": False, "currency": "eur", "amount": 50000, "created": now.isoformat()},
    ]
    db.payments.insert_many(rows)
    try:
        b1 = summ(a)
        assert b1["total_sales"] - b0["total_sales"] == 1
        assert b1["revenue_cents"] - b0["revenue_cents"] == 97900 + 7900 - 10000
        assert b1["month_cents"] - b0["month_cents"] == 97900 - 10000
    finally:
        db.payments.delete_many({"_id": {"$regex": f"{tag}"}})
    assert summ(a)["total_sales"] == b0["total_sales"]


def test_mrr_rules():
    a = login(*ADMIN); db = mdb()
    _, email, _ = register("p12mrr")
    try:
        db.users.update_one({"email": email}, {"$unset": {"trial": ""}})
        b0 = summ(a)["mrr_cents"]
        t = lambda st, src="stripe", live=False: {"status": st, "source": src, "livemode": live}
        db.users.update_one({"email": email}, {"$set": {"tools": {
            "email-reply-drafter": t("active"), "review-replies": t("active")}}})
        assert summ(a)["mrr_cents"] - b0 == 2900 + 3900
        db.users.update_one({"email": email}, {"$set": {"tools.lead-follow-up": t("active")}})
        assert summ(a)["mrr_cents"] - b0 == round((2900 + 3900 + 7900) * 0.85)
        db.users.update_one({"email": email}, {"$set": {"tools.lead-follow-up": t("canceling"),
                                                      "tools.website-chatbot": t("payment_issue")}})
        assert summ(a)["mrr_cents"] - b0 == 2900 + 3900
        db.users.update_one({"email": email}, {"$set": {"tools.review-replies": t("active", src="comp"),
                                                      "tools.lead-follow-up": t("active", live=True)}})
        assert summ(a)["mrr_cents"] - b0 == 2900
    finally:
        db.users.delete_one({"email": email})
