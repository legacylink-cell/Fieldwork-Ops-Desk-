import asyncio
import os
from unittest import mock

import stripe

import stripe_bootstrap as sb


def test_key_mode_prefixes():
    assert sb.key_mode("rk_live_abc") == "live"
    assert sb.key_mode("sk_live_abc") == "live"
    assert sb.key_mode("rk_test_abc") == "test"
    assert sb.key_mode("sk_test_abc") == "test"
    assert sb.key_mode("pk_live_abc") is None and sb.key_mode("") is None and sb.key_mode(None) is None


def test_permission_message():
    e = stripe.PermissionError("The provided key 'rk_live_***' does not have the required permissions for this endpoint on account "
                               "'acct_1'. Having the 'rak_product_write' permission would allow this request to continue.", http_status=403)
    assert sb.permission_message(e) == "Stripe key is missing permission: Products (Write). Add it in Stripe → Developers → API keys."
    e2 = stripe.PermissionError("... Having the 'rak_billing_portal_configuration_write' permission ...", http_status=403)
    assert "Customer portal (configurations) (Write)" in sb.permission_message(e2)
    assert sb.permission_message(stripe.InvalidRequestError("No such price", "price", http_status=400)) is None


def _obj(**kw):
    o = mock.MagicMock(**kw)
    o.get = lambda k, d=None: kw.get(k, d)
    return o


def test_bootstrap_restricted_live_key_without_account_read():
    denied = stripe.PermissionError("Having the 'rak_account_read' permission would allow this request.", http_status=403)
    prod = _obj(id="prod_1", livemode=True)

    async def fake_s(fn, *a, **kw):
        if fn == stripe.Account.retrieve:
            raise denied
        raise RuntimeError("stop after mode check")
    with mock.patch.dict(os.environ, {"STRIPE_API_KEY": "rk_live_unit", "STRIPE_ACCOUNT_ID": ""}), \
            mock.patch.object(sb, "_s", fake_s), mock.patch.object(sb, "_products_by_meta", mock.AsyncMock(return_value={})), \
            mock.patch.object(sb, "_ensure_product", mock.AsyncMock(return_value=(prod, "ok"))), \
            mock.patch.object(sb, "_ensure_price", mock.AsyncMock(return_value=(prod, "ok"))), \
            mock.patch.object(sb, "_archive_legacy", mock.AsyncMock(side_effect=RuntimeError("stop after mode check"))):
        st = asyncio.run(sb.bootstrap())
    assert st["key_var"] == "STRIPE_API_KEY" and st["mode"] == "live" and st["account"] == sb.mask("account")
    assert st["error"] == "stop after mode check"


def test_bootstrap_permission_error_is_plain():
    async def fake_s(fn, *a, **kw):
        return _obj(id="acct_1")
    denied = stripe.PermissionError("Having the 'rak_webhook_write' permission would allow this request.", http_status=403)
    with mock.patch.dict(os.environ, {"STRIPE_API_KEY": "rk_test_unit"}), mock.patch.object(sb, "_s", fake_s), \
            mock.patch.object(sb, "_products_by_meta", mock.AsyncMock(side_effect=denied)):
        st = asyncio.run(sb.bootstrap())
    assert st["mode"] == "test"
    assert st["error"] == "Stripe key is missing permission: Webhook endpoints (Write). Add it in Stripe → Developers → API keys."


def test_api_livemode_overrides_prefix():
    prod = _obj(id="prod_1", livemode=False)

    async def fake_s(fn, *a, **kw):
        return _obj(id="acct_1")
    with mock.patch.dict(os.environ, {"STRIPE_API_KEY": "rk_live_unit"}), mock.patch.object(sb, "_s", fake_s), \
            mock.patch.object(sb, "_products_by_meta", mock.AsyncMock(return_value={})), \
            mock.patch.object(sb, "_ensure_product", mock.AsyncMock(return_value=(prod, "ok"))), \
            mock.patch.object(sb, "_ensure_price", mock.AsyncMock(return_value=(prod, "ok"))), \
            mock.patch.object(sb, "_archive_legacy", mock.AsyncMock(side_effect=RuntimeError("stop"))):
        st = asyncio.run(sb.bootstrap())
    assert st["mode"] == "test" and st["account"] == sb.mask("acct_1")
