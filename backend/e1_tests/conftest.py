import uuid, httpx, pytest
BASE = "http://localhost:8001/api"
@pytest.fixture
def client():
    with httpx.Client(base_url=BASE, timeout=120) as c:
        yield c
def audit_payload(model, url=None, slug="audit"):
    s = uuid.uuid4().hex[:8]
    return {"email": f"tscheck-{slug}-{s}@example.com", "name": "tscheck", "company_name": f"tscheck-{slug}-{s}",
            "industry": "Residential plumbing", "website_url": url, "team_size": 5, "hourly_cost": 40,
            "tools": ["Gmail"], "tasks": {"leads": {"volume": 30, "minutes": 10}, "invoices": {"volume": 20, "minutes": 6},
            "data_entry": {"volume": 50, "minutes": 4}}, "model": model}

ADMIN = ("admin@fieldwork.co", "Fieldwork-Admin-2026")
DEMO = ("tom@haldenandsons.co", "Halden-Demo-2026")
def sfx(): return uuid.uuid4().hex[:8]
def login(email, pw):
    c = httpx.Client(base_url=BASE, timeout=60)
    r = c.post("/auth/login", json={"email": email, "password": pw}); assert r.status_code == 200, r.text
    c.headers["Authorization"] = "Bearer " + r.json()["access_token"]; c.cookies.clear()
    return c
def register(slug, company=None):
    s = sfx(); email = f"tscheck-{slug}-{s}@example.com"
    c = httpx.Client(base_url=BASE, timeout=60)
    r = c.post("/auth/register", json={"name": "tscheck", "company": company or f"tscheck-{slug}-{s}", "email": email, "password": "Passw0rd!x"})
    assert r.status_code in (200, 201), r.text
    c.headers["Authorization"] = "Bearer " + r.json()["access_token"]; c.cookies.clear()
    return c, email, r.json()

# ---- phase 3 helpers ----
import pymongo
HOST = "pine-ridge-preview-1--91glv40b.preview.emergentagent.com"
def mdb():
    return pymongo.MongoClient("mongodb://localhost:27017")["test_database"]
def admin_c(): return login(*ADMIN)
def active_client_fixture(slug, plan="starter", company=None):
    """Fresh tscheck client; plan comped directly on our OWN row (like the seeded clients)."""
    c, email, body = register(slug, company)
    mdb().users.update_one({"email": email}, {"$set": {"plan": plan, "plan_status": "Active"}})
    uid = mdb().users.find_one({"email": email})["_id"]
    return c, email, str(uid)
def wchat(pid, msg, origin="https://" + HOST, conv=None, visitor=None):
    import json as _j
    return httpx.post(f"{BASE}/widget/{pid}/chat", headers={"Origin": origin, "Content-Type": "text/plain"},
                      content=_j.dumps({"message": msg, "visitor_id": visitor or "tscheck-" + sfx(), "conversation_id": conv}), timeout=120)

# ---- phase 4 helpers ----
import time
NORTHSIDE = ("maya@northsidedental.co", "Northside-Demo-2026")
JUNIPER = ("delivered+juniper@resend.dev", "Juniper-Demo-2026")
BRIGHTLINE = ("sam@brightlinebikes.co", "Brightline-Demo-2026")
def tools_fixture(slug, plan="growth", resend=False):
    """Fresh tscheck tools client (comped plan on its own row). resend=True gives it a Resend test-inbox email."""
    s = sfx(); email = f"delivered+tscheck-{slug}-{s}@resend.dev" if resend else f"tscheck-{slug}-{s}@example.com"
    c = httpx.Client(base_url=BASE, timeout=120)
    r = c.post("/auth/register", json={"name": "Tess Check", "company": f"tscheck-{slug}-{s}", "email": email, "password": "Passw0rd!x"})
    assert r.status_code in (200, 201), r.text
    c.headers["Authorization"] = "Bearer " + r.json()["access_token"]; c.cookies.clear()
    mdb().users.update_one({"email": email}, {"$set": {"plan": plan, "plan_status": "Active"}})
    return c, email, str(mdb().users.find_one({"email": email})["_id"])
def two_step(c, d1=0, d2=1, unit="minutes", on=True):
    sid = c.get("/portal/sequences").json()[0]["id"]
    r = c.put(f"/portal/sequences/{sid}", json={"name": "tscheck seq", "steps": [
        {"subject": "Hi {first_name} step1", "body": "Hello {first_name}, step one.", "delay_value": d1, "delay_unit": unit},
        {"subject": "Hi {first_name} step2", "body": "Hello {first_name}, step two.", "delay_value": d2, "delay_unit": unit}]})
    assert r.status_code == 200, r.text
    if on: assert c.post(f"/portal/sequences/{sid}/state", json={"on": True}).json()["on"] is True
    return sid
def rlead(): return f"delivered+tscheck-{sfx()}@resend.dev"
def wait_steps(c, lid, pred, timeout=240):
    end = time.time() + timeout; last = None
    while time.time() < end:
        last = c.get(f"/portal/sequence-leads/{lid}").json()
        if pred([s["status"] for s in last["steps"]]): return last
        time.sleep(5)
    raise AssertionError(f"timeout: {last}")

# ---- phase 8 helpers ----
import subprocess, os  # noqa: F401
from datetime import datetime, timezone, timedelta  # noqa: F401
def trial_user(slug, verify=True):
    """Fresh resend.dev signup; clears trial_claims (all resend inboxes normalise to one email)."""
    s = sfx(); email = f"delivered+tscheck-{slug}-{s}@resend.dev"
    mdb().trial_claims.delete_many({})
    c = httpx.Client(base_url=BASE, timeout=120)
    r = c.post("/auth/register", json={"name": "Tess", "company": f"tscheck-{slug}-{s}", "email": email, "password": "Passw0rd!x"})
    assert r.status_code in (200, 201), r.text
    c.headers["Authorization"] = "Bearer " + r.json()["access_token"]; c.cookies.clear()
    uid = r.json()["user"]["id"]
    if verify:
        v = c.post("/auth/verify", json={"token": vtoken(email)}); assert v.status_code == 200, v.text
    return c, email, uid
def vtoken(email, expired=False):
    a = ["python", "/app/scripts/verify_token.py", email] + (["--expired"] if expired else [])
    return subprocess.check_output(a).decode().strip()
def stripe_mod():
    import stripe
    from dotenv import dotenv_values
    v = dotenv_values("/app/backend/.env"); stripe.api_key = v.get("STRIPE_API_KEY") or v["STRIPE_SECRET_KEY"]
    return stripe
def fake_paid(uid, slug, pm="pm_card_visa"):
    """Create a real test-mode Stripe subscription for a tool on OUR fixture user, then admin-sync it."""
    st = stripe_mod(); u = mdb().users.find_one({"_id": uid})
    cus = u.get("stripe_customer_id") or st.Customer.create(email=u["email"], metadata={"user_id": uid}).id
    mdb().users.update_one({"_id": uid}, {"$set": {"stripe_customer_id": cus}})
    p = st.PaymentMethod.attach(pm, customer=cus) if pm == "pm_card_visa" else st.PaymentMethod.attach(pm, customer=cus)
    st.Customer.modify(cus, invoice_settings={"default_payment_method": p.id})
    price = st.Price.list(lookup_keys=[f"fw_tool_{slug.replace('-', '_')}_monthly"], active=True).data[0]
    kw = dict(customer=cus, items=[{"price": price.id}], metadata={"user_id": uid, "tool": slug})
    if pm != "pm_card_visa": kw["payment_behavior"] = "allow_incomplete"
    sub = st.Subscription.create(**kw)
    mdb().users.update_one({"_id": uid}, {"$set": {f"tools.{slug}": {"status": "active", "source": "stripe", "sub_id": sub.id}}})
    r = admin_c().post(f"/admin/clients/{uid}/billing/sync"); assert r.status_code == 200, r.text
    return sub.id
