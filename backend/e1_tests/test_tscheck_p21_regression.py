"""Phase 19-21 pre-publish regression: price consistency, keep-current flow, checkout session, trial, delete/restore, CRM CSV."""
import subprocess, uuid, re
import httpx, pytest, pymongo

BASE = "http://localhost:8001/api"
ADMIN = ("admin@fieldwork.co", "Fieldwork-Admin-2026")
MDB = pymongo.MongoClient("mongodb://localhost:27017")["test_database"]
TOOL = "weekly-ops-report"


def login(email, pw):
    c = httpx.Client(base_url=BASE, timeout=120)
    r = c.post("/auth/login", json={"email": email, "password": pw}); assert r.status_code == 200, r.text
    c.headers["Authorization"] = "Bearer " + r.json()["access_token"]; c.cookies.clear()
    return c


def new_trial(slug):
    email = f"tscheck-{slug}-{uuid.uuid4().hex[:8]}@resend.dev"
    c = httpx.Client(base_url=BASE, timeout=120)
    r = c.post("/auth/register", json={"name": "tscheck", "company": f"tscheck-{slug}", "email": email, "password": "Trial-Test-2026!"})
    assert r.status_code in (200, 201), r.text
    c.headers["Authorization"] = "Bearer " + r.json()["access_token"]; c.cookies.clear()
    uid = r.json()["user"]["id"]
    tok = subprocess.check_output(["python", "/app/scripts/verify_token.py", email]).decode().strip()
    v = c.post("/auth/verify", json={"token": tok}); assert v.status_code == 200, v.text
    return c, email, uid


def cleanup(uid):
    for coll in ("crm_records", "trial_usage", "tool_usage", "usage"):
        MDB[coll].delete_many({"client_id": uid})
    MDB.users.delete_one({"_id": uid}); MDB.trial_claims.delete_many({"user_id": uid})


@pytest.fixture(scope="module")
def adm():
    return login(*ADMIN)


@pytest.fixture(scope="module")
def trial():
    c, email, uid = new_trial("p21")
    yield c, email, uid
    cleanup(uid)


def test_prices_consistent(adm, trial):
    st = adm.get("/admin/pricing").json()
    cat = {t["slug"]: (t["setup"], t["monthly"]) for t in httpx.get(BASE + "/tools/catalog").json()}
    adm_p = {t["slug"]: (t["setup"], t["monthly"]) for t in st["tools"]}
    bill = trial[0].get("/billing"); assert bill.status_code == 200, bill.text
    b = {t["slug"]: (t["setup"], t["monthly"]) for t in bill.json()["tools"]}
    assert cat == adm_p, (cat, adm_p)
    assert all(b[k] == v for k, v in cat.items() if k in b), b
    rules = httpx.get(BASE + "/tools/pricing-rules").json()
    assert (rules["bundle_percent"], rules["bundle_min"]) == (15, 3) == (st["bundle_percent"], st["bundle_min"])
    assert bill.json()["discount_percent"] == 15 and bill.json()["discount_min"] == 3


def test_trial_and_checkout_session(trial):
    c = trial[0]
    me = c.get("/auth/me").json()
    b = c.get("/billing").json()
    assert len(b["tools"]) >= 11
    r = c.post("/billing/checkout", json={"tool": "quote-generator"})
    assert r.status_code == 200, r.text
    assert "checkout.stripe.com" in r.text, r.text[:300]


def test_keep_current_flow(adm, trial):
    st = adm.get("/admin/pricing").json()
    orig = next(t for t in st["tools"] if t["slug"] == TOOL)["monthly"]
    new = orig + 4
    p = adm.post("/admin/pricing/preview", json={"tools": {TOOL: {"monthly": new}}, "choice": "keep"})
    assert p.status_code == 200, p.text
    assert p.json()["rows"][0]["old"] == orig and p.json()["rows"][0]["new"] == new
    try:
        a = adm.post("/admin/pricing/apply", json={"tools": {TOOL: {"monthly": new}}, "choice": "keep"})
        assert a.status_code == 200, a.text
        cat = {t["slug"]: t["monthly"] for t in httpx.get(BASE + "/tools/catalog").json()}
        assert cat[TOOL] == new
        b = {t["slug"]: t["monthly"] for t in trial[0].get("/billing").json()["tools"]}
        assert b[TOOL] == new
    finally:
        r = adm.post("/admin/pricing/apply", json={"tools": {TOOL: {"monthly": orig}}, "choice": "keep"})
        assert r.status_code == 200, r.text
    cat = {t["slug"]: t["monthly"] for t in httpx.get(BASE + "/tools/catalog").json()}
    assert cat[TOOL] == orig


def test_client_403_on_pricing(trial):
    assert trial[0].post("/admin/pricing/apply", json={"bundle_percent": 20}).status_code == 403


def test_delete_restore(adm):
    c, email, uid = new_trial("del")
    try:
        prev = adm.get(f"/admin/clients/{uid}/delete-preview"); assert prev.status_code == 200, prev.text
        bad = adm.post(f"/admin/clients/{uid}/delete", json={"confirm": "wrong@x.com"}); assert bad.status_code in (400, 422), bad.text
        d = adm.post(f"/admin/clients/{uid}/delete", json={"confirm": email}); assert d.status_code == 200, d.text
        batch = d.json()["batch"]
        lg = httpx.post(BASE + "/auth/login", json={"email": email, "password": "Trial-Test-2026!"}); assert lg.status_code in (401, 403, 404), lg.text
        rr = adm.post(f"/admin/trash/{batch}/restore"); assert rr.status_code == 200, rr.text
        lg = httpx.post(BASE + "/auth/login", json={"email": email, "password": "Trial-Test-2026!"}); assert lg.status_code == 200, lg.text
        d = adm.post(f"/admin/clients/{uid}/delete", json={"confirm": email}); assert d.status_code == 200
        pg = adm.post(f"/admin/trash/{d.json()['batch']}/purge", json={"confirm": "PERMANENTLY DELETE"}); assert pg.status_code == 200, pg.text
    finally:
        cleanup(uid)


def test_crm_csv_import(trial):
    c = trial[0]
    t = c.get("/portal/crm/import/template.csv"); assert t.status_code == 200 and "text/csv" in t.headers["content-type"]
    s = uuid.uuid4().hex[:6]
    csv = t.content.decode("utf-8-sig").rstrip("\r\n") + "\r\n" + \
        f"Ann,One,tscheck-a{s}@x.test,,,Co1,,,,,,,\r\nBob,Two,tscheck-b{s}@x.test,,,Co2,,,,,,,\r\nBad,Row,,,,Co3,,,,,,,\r\n"
    p = c.post("/portal/crm/import/preview", json={"csv": csv}); assert p.status_code == 200, p.text
    inv = [r for r in p.json()["rows"] if r["status"] == "Invalid"]
    assert len(inv) == 1 and inv[0]["reason"], p.json()["rows"]
    r = c.post("/portal/crm/import", json={"csv": csv}); assert r.status_code == 200, r.text
    assert r.json()["summary"]["imported"] == 2, r.json()
