import sys
import asyncio
import stripe

sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv  # noqa: E402
load_dotenv("/app/backend/.env")
import billing  # noqa: E402


def test_managed_payments_always_off(monkeypatch):
    calls = []
    monkeypatch.setattr(billing, "_managed_ok", {"value": True})
    monkeypatch.setattr(stripe.checkout.Session, "create", lambda **kw: calls.append(kw) or "sess")
    assert asyncio.run(billing._create_session({"mode": "subscription"}, {"custom_text": {"x": 1}})) == "sess"
    assert calls[0]["managed_payments"] == {"enabled": False} and "custom_text" in calls[0]


def test_unknown_managed_param_is_dropped(monkeypatch):
    calls = []
    monkeypatch.setattr(billing, "_managed_ok", {"value": True})

    def create(**kw):
        calls.append(kw)
        if "managed_payments" in kw:
            raise stripe.error.InvalidRequestError("Received unknown parameter: managed_payments", "managed_payments")
        return "sess"
    monkeypatch.setattr(stripe.checkout.Session, "create", create)
    assert asyncio.run(billing.session_create(mode="subscription")) == "sess"
    assert "managed_payments" not in calls[-1] and billing._managed_ok["value"] is False


def test_other_errors_still_raise(monkeypatch):
    monkeypatch.setattr(billing, "_managed_ok", {"value": True})

    def create(**kw):
        raise stripe.error.InvalidRequestError("custom_text cannot be used with Managed Payments", "custom_text")
    monkeypatch.setattr(stripe.checkout.Session, "create", create)
    try:
        asyncio.run(billing.session_create(mode="subscription"))
        assert False
    except stripe.error.InvalidRequestError:
        pass
