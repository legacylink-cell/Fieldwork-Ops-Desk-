# ruff: noqa: F403, F405
from conftest import *
import io
from PIL import Image
_b = io.BytesIO(); Image.new("RGB", (200, 80), "red").save(_b, "PNG"); PNG = _b.getvalue()

def test_logo_upload_and_reject():
    c, e, u = trial_user("p8blogo")
    r = c.put("/portal/business", json={"business_name": "tscheck Biz", "brand_color": "#123456", "email": e, "currency": "USD", "tax_rate": 10, "quote_validity_days": 30})
    assert r.status_code == 200, r.text
    r = c.post("/portal/business/logo", files={"file": ("l.png", PNG, "image/png")})
    assert r.status_code == 200, r.text
    b = r.json(); assert b["logo_url"] and b["logo_width"] == 200 and b["logo_height"] == 80, b
    lg = httpx.get(BASE.replace("/api", "") + b["logo_url"] if b["logo_url"].startswith("/") else b["logo_url"])
    assert lg.status_code == 200 and lg.content[:4] == PNG[:4]
    r = c.post("/portal/business/logo", files={"file": ("x.gif", b"GIF89a....", "image/gif")})
    assert r.status_code in (400, 413, 415, 422) and "Use a PNG, JPG, SVG or WebP under 5 MB." in r.text, r.text
    r = c.post("/portal/business/logo", files={"file": ("big.png", PNG + b"0" * (5 * 1024 * 1024 + 10), "image/png")})
    assert r.status_code in (400, 413, 415, 422) and "Use a PNG, JPG, SVG or WebP under 5 MB." in r.text, r.text
