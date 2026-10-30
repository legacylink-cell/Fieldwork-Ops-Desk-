# ruff: noqa: F403, F405
from conftest import *
JOB = "Replace kitchen tap and fix leaking pipe under sink, plus a new garden hose fitting"
def make(c, e):
    c.put("/portal/business", json={"business_name": "tscheck Plumb", "brand_color": "#123456", "email": e, "currency": "USD", "tax_rate": 10, "quote_validity_days": 30})
    ids = {}
    for n, p in [("Kitchen tap replacement", 145.5), ("Leak repair under sink", 95), ("Call-out fee", 60)]:
        ids[n] = c.post("/portal/quotes/rates", json={"name": n, "unit": "each", "unit_price": p, "description": n}).json()["id"]
    r = c.post("/portal/quotes/draft", json={"customer": {"name": "Pat Tscheck", "email": "delivered+quote@resend.dev"}, "job": JOB})
    assert r.status_code == 201, r.text
    return r.json(), ids
def send(c, qid):
    for _ in range(3):
        r = c.post(f"/portal/quotes/{qid}/send")
        if r.status_code != 429 and "couldn't send" not in r.text: return r
        time.sleep(60)
    return r
def test_draft_totals_send_block_accept():
    c, e, u = trial_user("p8bquote")
    q, ids = make(c, e)
    rate_ids = set(ids.values())
    for ln in q["lines"]:
        if ln["custom"]: assert ln["unit_price"] is None and "Custom, set a price" in ln["description"]
        else: assert ln["rate_id"] in rate_ids and ln["qty"] > 0
    assert any(ln["custom"] for ln in q["lines"]), "garden hose fitting should be custom"
    r = c.post(f"/portal/quotes/{q['id']}/send"); assert r.status_code == 422 and "Set a price for every line before sending." in r.text, r.text
    lines = [dict(l, unit_price=l["unit_price"] if l["unit_price"] is not None else 33.335) for l in q["lines"]]
    r = c.put(f"/portal/quotes/{q['id']}", json={"customer": q["customer"], "job": JOB, "lines": lines, "tax_rate": 10, "valid_until": q["valid_until"], "terms": "", "reminders_on": False})
    assert r.status_code == 200, r.text; q2 = r.json()
    sub = round(sum(l["total"] for l in q2["lines"]), 2)
    assert abs(q2["subtotal"] - sub) < 0.001 and abs(q2["total"] - round(q2["subtotal"] + q2["tax"], 2)) < 0.001, q2
    r = send(c, q["id"]); assert r.status_code == 200, r.text
    s = r.json(); assert s["status"] == "Sent" and s["number"].startswith("Q-"), s
    tok = mdb().quotes.find_one({"_id": q["id"]})["token"]
    assert len(tok) >= 20
    p = httpx.get(f"{BASE}/public/quotes/{tok}"); assert p.status_code == 200 and "noindex" in p.headers.get("x-robots-tag", ""), p.headers
    assert c.get(f"/portal/quotes/{q['id']}").json()["status"] == "Viewed"
    a = httpx.post(f"{BASE}/public/quotes/{tok}/accept", json={"name": "Pat Tscheck"}); assert a.status_code == 200, a.text
    g = c.get(f"/portal/quotes/{q['id']}").json(); assert g["status"] == "Accepted" and g["accepted"]["name"] == "Pat Tscheck" and g["accepted"].get("at"), g["accepted"]
    n = c.get("/portal/notifications"); assert n.status_code == 200 and q2["number"] in n.text, n.text[:300]
    pdf = httpx.get(f"{BASE}/public/quotes/{tok}/pdf"); assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF"
def test_decline_and_expiry():
    c, e, u = trial_user("p8bqdec")
    q, _ = make(c, e)
    lines = [dict(l, unit_price=l["unit_price"] or 50) for l in q["lines"]]
    c.put(f"/portal/quotes/{q['id']}", json={"customer": q["customer"], "job": JOB, "lines": lines, "tax_rate": 10, "valid_until": q["valid_until"], "terms": "", "reminders_on": False})
    assert send(c, q["id"]).status_code == 200
    tok = mdb().quotes.find_one({"_id": q["id"]})["token"]
    d = httpx.post(f"{BASE}/public/quotes/{tok}/decline", json={"reason": "tscheck too pricey"}); assert d.status_code == 200, d.text
    g = c.get(f"/portal/quotes/{q['id']}").json(); assert g["status"] == "Declined" and "too pricey" in str(g["declined"]), g
    q, _ = make(c, e)
    lines = [dict(l, unit_price=l["unit_price"] or 50) for l in q["lines"]]
    c.put(f"/portal/quotes/{q['id']}", json={"customer": q["customer"], "job": JOB, "lines": lines, "tax_rate": 10, "valid_until": q["valid_until"], "terms": "", "reminders_on": False})
    # sending is covered above; mark our own fixture quote as Sent directly (email proxy is flaky), then expire it
    mdb().quotes.update_one({"_id": q["id"]}, {"$set": {"status": "Sent", "sent_at": "2020-01-01T00:00:00+00:00", "valid_until": "2020-01-01"}})
    tok = mdb().quotes.find_one({"_id": q["id"]})["token"]
    p = httpx.get(f"{BASE}/public/quotes/{tok}").json()
    assert p["status"] == "Expired" and p["expired_message"] == "This quote has expired. Contact tscheck Plumb for an updated quote.", p
    assert httpx.post(f"{BASE}/public/quotes/{tok}/accept", json={"name": "X"}).status_code == 409
    print("EXPIRED_TOKEN", tok)
    pdf = httpx.get(f"{BASE}/public/quotes/{tok}/pdf"); assert pdf.status_code == 200
    import re, zlib
    def dz(m):
        try: return zlib.decompress(m)
        except Exception: return b""
    txt = pdf.content + b"".join(dz(m) for m in re.findall(rb"stream\r?\n(.*?)\r?\nendstream", pdf.content, re.S))
    assert "\u2014".encode("utf-16-be") not in txt and "\u2014".encode() not in txt
