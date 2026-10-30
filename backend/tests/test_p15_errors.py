import os
import sys
import asyncio
import pytest
import stripe
from fastapi import HTTPException

sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv  # noqa: E402
load_dotenv("/app/backend/.env")
import billing  # noqa: E402
import server  # noqa: E402
from models import User  # noqa: E402

U = User(_id="user_p15", email="p15@example.com", name="P", role="client", providers=["password"], created_at="2026-01-01")


@pytest.mark.parametrize("err,code,msg", [
    (stripe.error.PermissionError("The provided key does not have the required permissions"), 503, billing.CHECKOUT_PERM),
    (stripe.error.APIConnectionError("boom"), 502, billing.CHECKOUT_FAIL),
])
def test_checkout_stripe_errors_are_specific(monkeypatch, err, code, msg):
    async def bad(*a, **k):
        raise err
    monkeypatch.setattr(billing, "_checkout", bad)
    noted = []

    async def note(uid, tool, e):
        noted.append(billing.stripe_reason(e))
    monkeypatch.setattr(billing, "_note_checkout_error", note)
    with pytest.raises(HTTPException) as e:
        asyncio.run(billing.checkout(billing.CheckoutIn(tool="website-chatbot"), U))
    assert e.value.status_code == code and e.value.detail == msg
    assert noted and noted[0]


def test_cors_accepts_www_twin(monkeypatch):
    monkeypatch.setenv("PUBLIC_BASE_URL", "https://fieldworkopsdesk.com")
    monkeypatch.setenv("CORS_ORIGINS", "https://abc.preview.emergentagent.com")
    o = server.cors_origins()
    assert "https://www.fieldworkopsdesk.com" in o and "https://fieldworkopsdesk.com" in o
    assert "https://www.abc.preview.emergentagent.com" not in o


def test_unhandled_error_returns_json_detail():
    from starlette.requests import Request
    req = Request({"type": "http", "method": "GET", "path": "/api/x", "headers": [], "query_string": b""})
    r = asyncio.run(server.unhandled_error(req, RuntimeError("x")))
    assert r.status_code == 500 and b"ref " in r.body and b"hello@fieldworkopsdesk.com" in r.body
    assert os.environ.get("MONGO_URL")
