# Phase 18: Admin KPI dashboard (REQ-800..813, JRN-260..268) - API, seeded correctness, caching, CSV, visit counter
import csv
import io
import os
import sys
import time
import uuid
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
import requests
from pymongo import MongoClient

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL")
if not BASE_URL:
    with open("/app/frontend/.env") as f:
        for line in f:
            if line.startswith("REACT_APP_BACKEND_URL="):
                BASE_URL = line.split("=", 1)[1].strip()
BASE_URL = BASE_URL.rstrip("/")
API = f"{BASE_URL}/api"
TZ = ZoneInfo("America/Chicago")
ADMIN = ("admin@fieldwork.co", "Fieldwork-Admin-2026")
CLIENT = ("tom@haldenandsons.co", "Halden-Demo-2026")
BROWSER_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"

mdb = MongoClient("mongodb://localhost:27017")["test_database"]
TAG = "tscheck-p18-" + uuid.uuid4().hex[:6]


def today():
    return datetime.now(timezone.utc).astimezone(TZ).strftime("%Y-%m-%d")


def login(email, pw):
    s = requests.Session()
    r = s.post(f"{API}/auth/login", json={"email": email, "password": pw})
    if r.status_code != 200:
        pytest.skip(f"login failed for {email}: {r.status_code} {r.text[:200]}")
    return s


@pytest.fixture(scope="module")
def admin():
    return login(*ADMIN)


@pytest.fixture(scope="module")
def client():
    return login(*CLIENT)


def kpis(s, period="30d", refresh=True):
    r = s.get(f"{API}/admin/kpis", params={"period": period, "refresh": str(refresh).lower()})
    assert r.status_code == 200, r.text[:300]
    return r.json()


def flat(d):
    out = {}
    for sec in ("growth", "lead_sources", "sales", "health"):
        for m in d["sections"][sec]:
            out[m["key"]] = m
    return out


# ---------- auth ----------
class TestAuth:
    def test_anonymous_401(self):
        assert requests.get(f"{API}/admin/kpis").status_code == 401
        assert requests.get(f"{API}/admin/kpis.csv").status_code == 401

    def test_client_403(self, client):
        assert client.get(f"{API}/admin/kpis").status_code == 403
        assert client.get(f"{API}/admin/kpis.csv").status_code == 403

    def test_invalid_period_422(self, admin):
        assert admin.get(f"{API}/admin/kpis", params={"period": "1y"}).status_code == 422


# ---------- shape ----------
class TestShape:
    @pytest.mark.parametrize("period", ["7d", "30d", "90d", "month", "all"])
    def test_sections_and_metric_shape(self, admin, period):
        t0 = time.time()
        d = kpis(admin, period)
        elapsed = time.time() - t0
        print(f"{period} refresh build took {elapsed:.2f}s")
        assert d["period"] == period
        assert d["preview"] is True
        for sec in ("growth", "lead_sources", "funnel", "sales", "tools", "health"):
            assert sec in d["sections"], sec
        assert len(d["sections"]["tools"]) == 11
        for m in flat(d).values():
            for k in ("key", "label", "help", "display", "change", "trend", "alert"):
                assert k in m, (m.get("key"), k)
            assert m["help"]
        assert len(d["sections"]["funnel"]) == 5
        if period == "all":
            assert d["compare"] is None
        # no em/en dashes in any copy
        txt = str(d)
        assert "\u2014" not in txt and "\u2013" not in txt


# ---------- seeded correctness (JRN-262) ----------
@pytest.fixture(scope="class")
def seeded(admin):
    before = kpis(admin, "30d")
    before_tools = {t["slug"]: t for t in before["sections"]["tools"]}
    now = datetime.now(timezone.utc)
    iso = now.isoformat()
    u = lambda n: f"user_{TAG}_{n}"  # noqa: E731
    em = lambda n: f"{TAG}-{n}@example.com"  # noqa: E731
    users = [
        {"_id": u("a"), "email": em("a"), "role": "client", "email_verified": True, "created_at": iso, "name": "T"},
        {"_id": u("b"), "email": em("b"), "role": "client", "email_verified": True, "created_at": iso, "name": "T"},
        {"_id": u("c"), "email": em("c"), "role": "client", "email_verified": False, "created_at": iso, "name": "T",
         "trial": {"started_at": iso, "ends_at": (now - timedelta(minutes=30)).isoformat()}},
        # excluded
        {"_id": u("adm"), "email": em("adm"), "role": "admin", "email_verified": True, "created_at": iso, "name": "T"},
        {"_id": u("dis"), "email": em("dis"), "role": "client", "email_verified": True, "created_at": iso, "name": "T", "disabled_at": iso},
    ]
    mdb.users.insert_many(users)
    tps = [{"_id": f"{TAG}-tp{i}", "source": s, "email": em(f"lead{i}"), "at": iso, "key": f"{TAG}-{i}"}
           for i, s in enumerate(["audit_started", "audit_started", "booking", "demo", "contact"])]
    tps.append({"_id": f"{TAG}-tpx", "source": "audit_started", "email": em("adm"), "at": iso, "key": f"{TAG}-x"})
    tps.append({"_id": f"{TAG}-tpy", "source": "booking", "email": em("dis"), "at": iso, "key": f"{TAG}-y"})
    mdb.touchpoints.insert_many(tps)
    mdb.reports.insert_many([{"_id": f"{TAG}-r1", "sample": False, "created_at": iso},
                             {"_id": f"{TAG}-r2", "sample": False, "created_at": iso},
                             {"_id": f"{TAG}-r3", "sample": True, "created_at": iso}])
    P = lambda i, kind, cid, amt: {"_id": f"{TAG}-p{i}", "kind": kind, "livemode": False, "currency": "usd",  # noqa: E731
                                   "client_id": cid, "amount": amt, "created": iso}
    mdb.payments.insert_many([
        P(1, "sale", u("a"), 5000), P(2, "sale", u("c"), 3000),
        P(3, "payment", u("a"), 5000), P(4, "payment", u("c"), 3000),
        P(5, "refund", u("a"), 1000), P(6, "failed", u("b"), 4000), P(7, "cancel", u("b"), 2000),
        # excluded accounts
        P(8, "sale", u("dis"), 9900), P(9, "payment", u("dis"), 9900), P(10, "payment", u("adm"), 9900),
        P(11, "failed", u("adm"), 100), P(12, "cancel", u("dis"), 100),
        # live payment must not count in preview
        {**P(13, "payment", u("a"), 77700), "livemode": True},
    ])
    mdb.kpi_events.insert_many([
        {"_id": f"{TAG}-k1", "kind": "checkout_error", "at": iso, "client_id": u("a")},
        {"_id": f"{TAG}-k2", "kind": "cap_hit", "slug": "review-replies", "at": iso, "client_id": u("b")},
        {"_id": f"{TAG}-k3", "kind": "ai_fail", "at": iso},
        {"_id": f"{TAG}-k4", "kind": "bounce", "at": iso},
        {"_id": f"{TAG}-k5", "kind": "cap_hit", "slug": "review-replies", "at": iso, "client_id": u("adm")},
    ])
    day = today()
    existed = mdb.visits_daily.find_one({"_id": day})
    mdb.visits_daily.update_one({"_id": day}, {"$inc": {"n": 7}}, upsert=True)
    after = kpis(admin, "30d")
    yield before, after, before_tools
    # cleanup
    mdb.users.delete_many({"_id": {"$regex": f"^user_{TAG}"}})
    for c in ("touchpoints", "reports", "payments", "kpi_events"):
        mdb[c].delete_many({"_id": {"$regex": f"^{TAG}"}})
    if existed:
        mdb.visits_daily.update_one({"_id": day}, {"$inc": {"n": -7}})
    else:
        mdb.visits_daily.delete_one({"_id": day})


class TestSeeded:
    EXPECT = {"signups": 3, "verified": 2, "audits_started": 2, "audits_completed": 2, "booked": 1, "demo_runs": 1,
              "leads": 5, "visits": 7, "new_paying": 2, "revenue": 7000, "refunds": 1000, "failed_payments": 1,
              "cancellations": 1, "checkout_failures": 1, "ai_failures": 1, "bounces": 1,
              "source_audit_started": 2, "source_booking": 1, "source_demo": 1, "source_contact": 1}

    @pytest.mark.parametrize("key", list(EXPECT))
    def test_delta(self, seeded, key):
        before, after, _ = seeded
        b, a = flat(before)[key]["value"], flat(after)[key]["value"]
        assert a - b == self.EXPECT[key], f"{key}: before={b} after={a} expected delta {self.EXPECT[key]}"

    def test_trials_started_funnel(self, seeded):
        before, after, _ = seeded
        fb = {f["label"]: f["value"] for f in before["sections"]["funnel"]}
        fa = {f["label"]: f["value"] for f in after["sections"]["funnel"]}
        assert fa["Trials started"] - fb["Trials started"] == 1
        assert fa["Paid clients"] - fb["Paid clients"] == 2
        assert fa["Sign-ups"] - fb["Sign-ups"] == 3

    def test_tool_cap_hits(self, seeded):
        _, after, bt = seeded
        at = {t["slug"]: t for t in after["sections"]["tools"]}
        assert at["review-replies"]["cap_hits"] - bt["review-replies"]["cap_hits"] == 1

    def test_checkout_alert(self, seeded):
        _, after, _ = seeded
        co = flat(after)["checkout_failures"]
        assert co["alert"] and co["alert"]["href"] == "/admin#stripe" and co["alert"]["text"]

    def test_funnel_conversion_math(self, seeded):
        _, after, _ = seeded
        steps = after["sections"]["funnel"]
        assert steps[0]["conversion"] is None
        for i in range(1, 5):
            p, v = steps[i - 1]["value"], steps[i]["value"]
            exp = f"{v / p * 100:.1f}%" if p else "n/a"
            assert steps[i]["conversion"] == exp, (i, steps[i])


# ---------- funnel divide by zero (unit) ----------
def test_funnel_na_when_previous_zero():
    sys.path.insert(0, "/app/backend")
    from kpis import funnel
    z = lambda v: {"value": v, "display": str(v), "change": None}  # noqa: E731
    out = funnel({"visits": z(0), "leads": z(3), "signups": z(0)}, z(0), z(0))
    assert [s["conversion"] for s in out] == [None, "n/a", "0.0%", "n/a", "n/a"]


# ---------- health alerts ----------
class TestHealth:
    def test_inbox_alert_preview(self, admin):
        h = flat(kpis(admin))["inbox"]
        assert h["alert"] and h["alert"]["href"] == "/admin#email"

    def test_unmatched_and_failed_send_alerts(self, admin):
        iso = datetime.now(timezone.utc).isoformat()
        mdb.inbound_seen.insert_one({"_id": f"{TAG}-in1", "status": "done", "route": "unmatched", "at": iso})
        mdb.triage_unmatched.insert_one({"_id": f"{TAG}-um1", "message_id": f"{TAG}-um1@x", "from": "a@example.com", "tag": "nobody-p18",
                                         "route": "support", "status": "open", "at": iso})
        day = today()
        existed = mdb.mail_stats.find_one({"_id": day})
        mdb.mail_stats.update_one({"_id": day}, {"$inc": {"failed": 50}}, upsert=True)
        try:
            f = flat(kpis(admin))
            assert f["inbound_unmatched"]["value"] >= 1
            assert f["inbound_unmatched"]["alert"]["href"] == "/admin#unmatched"
            assert "need" in f["inbound_unmatched"]["alert"]["text"] and "review" in f["inbound_unmatched"]["alert"]["text"]
            assert f["emails_failed"]["alert"] and f["emails_failed"]["alert"]["href"] == "/admin#email"
        finally:
            mdb.inbound_seen.delete_one({"_id": f"{TAG}-in1"})
            mdb.triage_unmatched.delete_one({"_id": f"{TAG}-um1"})
            if existed:
                mdb.mail_stats.update_one({"_id": day}, {"$inc": {"failed": -50}})
            else:
                mdb.mail_stats.delete_one({"_id": day})
            kpis(admin)


# ---------- caching + CSV ----------
class TestCacheCsv:
    def test_cache_same_updated_at(self, admin):
        a = kpis(admin, "7d", refresh=True)
        b = kpis(admin, "7d", refresh=False)
        assert a["updated_at"] == b["updated_at"]
        c = kpis(admin, "7d", refresh=True)
        assert c["updated_at"] != a["updated_at"]

    def test_csv_matches_json(self, admin):
        d = kpis(admin, "30d", refresh=True)
        r = admin.get(f"{API}/admin/kpis.csv", params={"period": "30d"})
        assert r.status_code == 200 and "text/csv" in r.headers["content-type"]
        assert "attachment" in r.headers.get("content-disposition", "")
        rows = list(csv.reader(io.StringIO(r.text)))
        assert rows[0][3] == d["updated_at"]
        vals = {(row[0], row[1]): row[2] for row in rows if len(row) >= 3}
        titles = {"growth": "Growth", "lead_sources": "Lead sources", "sales": "Sales", "health": "Operations health"}
        for sec, title in titles.items():
            for m in d["sections"][sec]:
                assert vals[(title, m["label"])] == m["display"], (sec, m["label"])
        tools = {row[0]: row for row in rows if len(row) == 8}
        for t in d["sections"]["tools"]:
            assert tools[t["name"]][4] == t["actions"]["display"]
            assert int(tools[t["name"]][1]) == t["trial"]


# ---------- public visit counter ----------
class TestVisit:
    def n(self):
        d = mdb.visits_daily.find_one({"_id": today()}) or {}
        return d.get("n", 0), d.get("paths", {})

    def post(self, path, ua=BROWSER_UA, cookies=None):
        r = requests.post(f"{API}/visit", json={"path": path}, headers={"User-Agent": ua}, cookies=cookies or {})
        assert r.status_code == 204, r.text
        return r

    def test_visit_rules(self):
        n0, p0 = self.n()
        try:
            self.post("/pricing?utm=x#top")
            n1, p1 = self.n()
            assert n1 == n0 + 1
            assert p1.get("/pricing", 0) == p0.get("/pricing", 0) + 1
            assert not any("?" in k or "utm" in k for k in p1)
            for ua in ("Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)",
                       "Mozilla/5.0 HeadlessChrome/120.0", "curl/8.0", ""):
                self.post("/pricing", ua=ua)
            assert self.n()[0] == n1, "bot UA was counted"
            self.post("/pricing", cookies={"access_token": "x"})
            self.post("/pricing", cookies={"refresh_token": "x"})
            assert self.n()[0] == n1, "signed-in visit counted"
            for p in ("/admin", "/admin/kpis", "/portal", "/login", "/register", "/reset-password"):
                self.post(p)
            assert self.n()[0] == n1, "private path counted"
            doc = mdb.visits_daily.find_one({"_id": today()})
            assert set(doc) <= {"_id", "n", "paths"}
        finally:
            # revert our +1
            n_now, p_now = self.n()
            if n_now > n0:
                mdb.visits_daily.update_one({"_id": today()}, {"$inc": {"n": -(n_now - n0), "paths./pricing": -(n_now - n0)}})
            if n0 == 0:
                mdb.visits_daily.delete_one({"_id": today(), "n": {"$lte": 0}})

    def test_visit_validation(self):
        r = requests.post(f"{API}/visit", json={"path": "x" * 400}, headers={"User-Agent": BROWSER_UA})
        assert r.status_code == 422
