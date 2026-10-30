"""Phase 13 lead connector, Drafter inbox and Review inbox. Creates its own tscheck clients and removes everything afterwards."""
import asyncio
import os
import secrets
import time
from unittest import mock

import pytest
import requests
from pymongo import MongoClient

import core  # noqa: F401  (loads .env)
from auth import hash_password

API = open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].split()[0].strip('"') + "/api"
PW = "Tscheck-P13-" + secrets.token_hex(4)
COMP = {"status": "active", "source": "comp"}


@pytest.fixture(scope="module")
def env13():
    db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
    ids = {k: "user_p13" + k + secrets.token_hex(4) for k in ("a", "b", "n")}
    for k, uid in ids.items():
        tools = {} if k == "n" else {"lead-follow-up": COMP, "email-reply-drafter": COMP, "review-replies": COMP}
        db.users.insert_one({"_id": uid, "email": f"tscheck-p13-{k}-{uid[-6:]}@example.com", "name": f"Tess {k.upper()}", "company": f"P13 {k} Co",
                             "role": "client", "providers": ["password"], "email_verified": True, "password_hash": hash_password(PW),
                             "tools": tools, "created_at": "2026-10-30T00:00:00+00:00"})
    sess = {}
    for k, uid in ids.items():
        s = requests.Session()
        assert s.post(f"{API}/auth/login", json={"email": db.users.find_one({"_id": uid})["email"], "password": PW}, timeout=20).ok
        sess[k] = s
    adm = requests.Session()
    assert adm.post(f"{API}/auth/login", json={"email": os.environ["ADMIN_EMAIL"], "password": os.environ["ADMIN_PASSWORD"]}, timeout=20).ok
    sess["adm"] = adm
    yield db, ids, sess
    cids = list(ids.values())
    db.crm_conn.delete_many({"_id": {"$in": cids}})
    for c in ("connect_settings", "sequences"):
        db[c].delete_many({"_id": {"$in": cids}} if c == "connect_settings" else {"client_id": {"$in": cids}})
    for c in ("inbound_leads", "connect_inbox", "seq_leads", "seq_sends", "tool_history", "crm_records", "trial_usage", "email_log"):
        db[c].delete_many({"client_id": {"$in": cids}})
    db.users.delete_many({"_id": {"$in": cids}})
    db.triage_unmatched.delete_many({"tag": {"$regex": "^(leads|drafts|reviews)\\+"}, "source": "test"})


def conn(sess, k):
    return sess[k].get(f"{API}/portal/connect", timeout=20).json()


def leads(sess, k):
    return sess[k].get(f"{API}/portal/connect/leads", timeout=20).json()


def inject(sess, to, subject, body, frm="Tess Owner <tess.owner@gmail.com>", mid=None):
    raw = (f"From: {frm}\r\nTo: {to}\r\nSubject: {subject}\r\nMessage-ID: <{mid or secrets.token_hex(8)}@p13.test>\r\n"
           f"Date: Fri, 30 Oct 2026 10:00:00 -0500\r\nContent-Type: text/plain; charset=utf-8\r\n\r\n{body}\r\n")
    r = sess["adm"].post(f"{API}/admin/triage/inject", json={"raw": raw}, timeout=90)
    assert r.ok, r.text
    return r.json()


def test_web_address_json_form_honeypot_and_validation(env13):
    db, ids, sess = env13
    c = conn(sess, "a")
    assert c["access"] and c["web_url"].split("/api/")[1].startswith("leads/in/") and c["lead_email"].startswith("leads+")
    url = API + "/leads/in/" + c["web_url"].rsplit("/", 1)[1]
    r = requests.post(url, json={"full_name": "Jane Roe", "e-mail": "Jane.Roe@Gmail.com", "tel": "+1 214 555 0100", "company": "Roe LLC", "message": "Quote please"}, timeout=20)
    assert r.json() == {"ok": True}
    r = requests.post(url, data={"first_name": "Sam", "last_name": "Lee", "email": "sam.lee@gmail.com", "redirect": "https://example.org/thanks"}, allow_redirects=False, timeout=20)
    assert r.status_code == 303 and r.headers["location"] == "https://example.org/thanks"
    r = requests.post(url, json={"name": "No Contact", "message": "hi"}, timeout=20)
    assert r.status_code == 422 and r.json()["detail"] == "A lead needs an email or a phone number."
    assert requests.post(url, json={"name": "Bot", "email": "bot@gmail.com", "website_url": "http://spam"}, timeout=20).json() == {"ok": True}
    got = {x["email"]: x for x in leads(sess, "a")}
    assert set(got) == {"jane.roe@gmail.com", "sam.lee@gmail.com"}
    j = got["jane.roe@gmail.com"]
    assert (j["name"], j["phone"], j["company"], j["source"], j["message"]) == ("Jane Roe", "+1 214 555 0100", "Roe LLC", "Web", "Quote please")


def test_regenerate_rate_limit_and_no_access(env13):
    db, ids, sess = env13
    old = conn(sess, "a")["web_url"].rsplit("/", 1)[1]
    new = sess["a"].post(f"{API}/portal/connect/regenerate", timeout=20).json()["web_url"].rsplit("/", 1)[1]
    assert new != old
    assert requests.post(f"{API}/leads/in/{old}", json={"email": "x1@gmail.com"}, timeout=20).status_code == 410
    assert requests.post(f"{API}/leads/in/{new}", json={"email": "x1@gmail.com"}, timeout=20).ok
    import connect
    from motor.motor_asyncio import AsyncIOMotorClient
    mdb = AsyncIOMotorClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]

    async def hits():
        with mock.patch.object(connect, "db", mdb):
            return [await connect._rate_ok(new, "198.51.100.7") for _ in range(61)]
    res = asyncio.run(hits())
    db.lead_hits.delete_many({"token": new})
    assert res[:60] == [True] * 60 and res[60] is False
    n = conn(sess, "n")["web_url"].rsplit("/", 1)[1]
    assert requests.post(f"{API}/leads/in/{n}", json={"email": "z@gmail.com"}, timeout=20).status_code == 410
    assert db.inbound_leads.count_documents({"client_id": ids["n"]}) == 0


def test_auto_enroll_once_and_never_reenroll(env13):
    db, ids, sess = env13
    seqs = sess["b"].get(f"{API}/portal/sequences", timeout=20).json()
    db.sequences.update_one({"client_id": ids["b"]}, {"$set": {"on": True}})
    assert sess["b"].put(f"{API}/portal/connect", json={"auto_enroll": True}, timeout=20).json()["auto_enroll"]
    url = API + "/leads/in/" + conn(sess, "b")["web_url"].rsplit("/", 1)[1]
    for msg in ("first", "second"):
        assert requests.post(url, json={"name": "Rae Kim", "email": "rae.kim@gmail.com", "message": msg}, timeout=20).ok
    [lead] = [x for x in leads(sess, "b") if x["email"] == "rae.kim@gmail.com"]
    assert lead["status"] == "Enrolled" and lead["sequence_name"] == seqs[0]["name"] and len(lead["history"]) == 2
    assert db.seq_leads.count_documents({"client_id": ids["b"], "email": "rae.kim@gmail.com"}) == 1
    db.seq_leads.update_one({"client_id": ids["b"], "email": "rae.kim@gmail.com"}, {"$set": {"status": "Unsubscribed"}})
    db.inbound_leads.delete_one({"_id": lead["id"]})
    assert requests.post(url, json={"name": "Rae Kim", "email": "rae.kim@gmail.com"}, timeout=20).ok
    [again] = [x for x in leads(sess, "b") if x["email"] == "rae.kim@gmail.com"]
    assert again["status"] == "Not enrolled" and "not enrolled again" in again["enroll_error"]
    assert db.seq_leads.find_one({"client_id": ids["b"], "email": "rae.kim@gmail.com"})["status"] == "Unsubscribed"


def test_crm_push_success_and_failure(env13):
    db, ids, sess = env13
    import connect
    from motor.motor_asyncio import AsyncIOMotorClient
    mdb = AsyncIOMotorClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]

    async def go():
        with mock.patch.object(connect, "db", mdb):
            doc = await mdb.users.find_one({"_id": ids["a"]})
            await mdb.connect_settings.update_one({"_id": ids["a"]}, {"$set": {"crm_push": True}})
            f = {"name": "Cy Ong", "email": "cy.ong@gmail.com", "phone": "", "company": "", "message": ""}
            no_conn = await connect.capture_lead(doc, f, "Web")
            await mdb.crm_conn.insert_one({"_id": ids["a"], "provider": "hubspot", "tscheck": True})
            with mock.patch("crm.push", mock.AsyncMock(return_value={"sync": {"status": "Synced", "url": "https://app.hubspot.com/x"}})):
                ok = await connect.capture_lead(doc, {**f, "email": "dee.ong@gmail.com"}, "Web")
            with mock.patch("crm.push", mock.AsyncMock(return_value={"sync": {"status": "Failed", "error": "HubSpot rejected the token."}})):
                bad = await connect.capture_lead(doc, {**f, "email": "eve.ong@gmail.com"}, "Web")
            await mdb.connect_settings.update_one({"_id": ids["a"]}, {"$set": {"crm_push": False}})
            await mdb.crm_conn.delete_one({"_id": ids["a"]})
            return no_conn, ok, bad
    no_conn, ok, bad = asyncio.run(go())
    assert (no_conn["crm_status"], no_conn["crm_error"]) == ("Not sent to CRM", "No CRM connected.")
    assert ok["crm_status"] == "Sent to CRM"
    assert (bad["crm_status"], bad["crm_error"]) == ("Not sent to CRM", "HubSpot rejected the token.")
    assert db.inbound_leads.count_documents({"client_id": ids["a"], "email": {"$in": ["cy.ong@gmail.com", "dee.ong@gmail.com", "eve.ong@gmail.com"]}}) == 3


def test_trial_cap(env13):
    db, ids, sess = env13
    import connect
    from motor.motor_asyncio import AsyncIOMotorClient
    mdb = AsyncIOMotorClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
    start = "2026-10-01T00:00:00+00:00"
    db.inbound_leads.insert_many([{"_id": f"il_cap{ids['a']}{i}", "client_id": ids["a"], "key": f"e:cap{i}@x.org", "created_at": "2026-10-20T00:00:00+00:00"}
                                  for i in range(50)])

    async def go():
        with mock.patch.object(connect, "db", mdb), mock.patch.object(connect, "in_trial", lambda d, s: True):
            doc = {**(await mdb.users.find_one({"_id": ids["a"]})), "trial": {"started_at": start}}
            return await connect.capture_lead(doc, {"name": "No 51", "email": "no51@gmail.com", "phone": "", "company": "", "message": ""}, "Web")
    lead = asyncio.run(go())
    db.inbound_leads.delete_many({"_id": {"$regex": f"^il_cap{ids['a']}"}})
    assert lead["status"] == "Over trial limit" and not lead.get("seq_lead_id")


def test_lead_email_csv_and_isolation(env13):
    db, ids, sess = env13
    c = conn(sess, "a")
    res = inject(sess, c["lead_email"], "Fwd: New contact form entry",
                 "---------- Forwarded message ---------\nFrom: Website <forms@wix.com>\n\nName: Omar Diaz\nEmail: omar.diaz@gmail.com\n"
                 "Phone: (214) 555-0199\nCompany: Diaz Roofing\nMessage: Need a roof quote next week.")
    assert res["action"] == "lead"
    lead = sess["a"].get(f"{API}/portal/connect/leads/{res['lead_id']}", timeout=20).json()
    assert (lead["name"], lead["email"], lead["phone"], lead["company"], lead["source"]) == ("Omar Diaz", "omar.diaz@gmail.com", "(214) 555-0199", "Diaz Roofing", "Email")
    res2 = inject(sess, c["lead_email"], "Fwd: someone called", "They called about gutters but left no details.")
    assert res2["status"] == "Needs review"
    assert sess["b"].get(f"{API}/portal/connect/leads/{res['lead_id']}", timeout=20).status_code == 404
    assert inject(sess, "leads+nosuchtag-0000@fieldworkopsdesk.com", "x", "Email: q@gmail.com")["action"] == "unmatched"
    csv_text = "Full Name,E-mail,Phone,Notes\nAnn Bo,ann.bo@gmail.com,,Hi\nBen Cy,ben.cy@gmail.com,2145550111,\nCal Do,,2145550122,Call me\n"
    pv = sess["a"].post(f"{API}/portal/connect/leads/csv/preview", json={"csv": csv_text}, timeout=20).json()
    assert pv["rows"] == 3 and pv["mapping"] == {"Full Name": "name", "E-mail": "email", "Phone": "phone", "Notes": "message"}
    assert pv["sample"][0]["email"] == "ann.bo@gmail.com"
    assert sess["a"].post(f"{API}/portal/connect/leads/csv/import", json={"csv": csv_text, "mapping": pv["mapping"]}, timeout=30).json() == {"stored": 3, "skipped": 0}
    assert sum(1 for x in leads(sess, "a") if x["source"] == "CSV") == 3
    assert not any(x["source"] == "CSV" for x in leads(sess, "b"))


def test_drafter_inbox_and_forwarding_confirmation(env13):
    db, ids, sess = env13
    c = conn(sess, "a")
    conf = inject(sess, c["drafts_email"], "(#512345678) Gmail Forwarding Confirmation - Receive Mail from tess.owner@gmail.com",
                  "Confirmation code: 512345678\nhttps://mail-settings.google.com/mail/vf-abc123", frm="Gmail Team <forwarding-noreply@google.com>")
    assert conf["action"] == "forwarding_confirmation"
    assert conn(sess, "a")["forwarding"]["drafts"]["code"] == "512345678"
    r = inject(sess, c["drafts_email"], "Fwd: Do you service Plano?",
               "---------- Forwarded message ---------\nFrom: Lena Park <lena.park@gmail.com>\nSubject: Do you service Plano?\n\nHi, do you cover Plano and what does a visit cost? Lena")
    assert r["action"] == "drafted"
    item = sess["a"].get(f"{API}/portal/connect/inbox/item/{r['item_id']}", timeout=20).json()
    assert item["from_email"] == "lena.park@gmail.com" and item["status"] in ("Drafted", "Failed")
    print("DRAFT_STATUS", item["status"], item.get("note"), item.get("draft", "")[:80])
    if item["status"] == "Drafted":
        assert len(item["draft"]) > 20 and "\u2014" not in item["draft"]
    assert sess["b"].get(f"{API}/portal/connect/inbox/item/{r['item_id']}", timeout=20).status_code == 404
    assert len(sess["a"].get(f"{API}/portal/connect/inbox/drafts", timeout=20).json()) == 1


GOOGLE_FULL = """Google Business Profile
Maria Lopez left a review for P13 a Co
5 star
"Fast, friendly and fixed our AC the same day. Would book again."
Reply to review: https://business.google.com/reviews/respond?r=abc
"""
YELP_PARTIAL = """New review on Yelp
Tom Hart wrote a review
2/5
"We waited two hours and nobody called to say they were running late. When the tech finally..."
Read more: https://biz.yelp.com/r2r/xyz/review/123
"""


def test_review_inbox_full_partial_and_paste(env13):
    db, ids, sess = env13
    c = conn(sess, "a")
    r = inject(sess, c["reviews_email"], "Fwd: New review for P13 a Co", GOOGLE_FULL, frm="Google <businessprofile-noreply@google.com>")
    it = sess["a"].get(f"{API}/portal/connect/inbox/item/{r['item_id']}", timeout=20).json()
    assert (it["platform"], it["reviewer"], it["stars"], it["partial"]) == ("Google", "Maria Lopez", 5, False)
    assert it["text"].startswith("Fast, friendly") and it["link"].startswith("https://business.google.com/reviews/respond")
    assert it["status"] in ("Drafted", "Failed")
    print("REVIEW_STATUS", it["status"], it.get("draft", "")[:80])
    p = inject(sess, c["reviews_email"], "Fwd: Tom Hart reviewed you", YELP_PARTIAL, frm="Yelp <no-reply@yelp.com>")
    it = sess["a"].get(f"{API}/portal/connect/inbox/item/{p['item_id']}", timeout=20).json()
    assert (it["platform"], it["reviewer"], it["stars"], it["partial"], it["status"]) == ("Yelp", "Tom Hart", 2, True, "Needs full text")
    assert it["note"] == "This notification only had part of the review. Open it, then paste the full text here."
    assert it["link"].startswith("https://biz.yelp.com/")
    done = sess["a"].post(f"{API}/portal/connect/inbox/item/{p['item_id']}/text", json={"text": "We waited two hours and nobody called. The repair was fine."}, timeout=90).json()
    assert done["partial"] is False and done["status"] in ("Drafted", "Failed")


def test_trial_limit_on_inbox_drafts(env13):
    db, ids, sess = env13
    import connect
    from fastapi import HTTPException
    from motor.motor_asyncio import AsyncIOMotorClient
    mdb = AsyncIOMotorClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]

    async def go():
        with mock.patch.object(connect, "db", mdb), mock.patch("billing.enforce_trial_cap", mock.AsyncMock(side_effect=HTTPException(402, "cap"))):
            doc = await mdb.users.find_one({"_id": ids["a"]})
            item = {"_id": "ci_cap" + secrets.token_hex(4), "client_id": ids["a"], "kind": "drafts", "message_id": "cap-" + secrets.token_hex(4),
                    "body": "Hello?", "created_at": "2026-10-30T00:00:00+00:00"}
            await mdb.connect_inbox.insert_one(item)
            await connect.draft_item(doc, item)
            return await mdb.connect_inbox.find_one({"_id": item["_id"]})
    d = asyncio.run(go())
    assert (d["status"], d["note"]) == ("Trial limit", "Trial limit reached, upgrade to draft this.") and not d.get("draft")


def test_parsers_unit():
    import connect
    assert connect.normalize({"Full_Name": "A B", "E-Mail": "A@B.co"}) == {"name": "A B", "email": "a@b.co", "phone": "", "company": "", "message": ""}
    fb = connect.parse_review("notification@facebookmail.com", "Kim Wu recommends P13", 'Kim Wu recommends P13 a Co\n"Great crew, tidy and on time every visit."\nhttps://www.facebook.com/reviews/1')
    assert (fb["platform"], fb["reviewer"], fb["stars"], fb["partial"]) == ("Facebook", "Kim Wu", 5, False)
    assert connect.confirmation("forwarding-noreply@google.com", "(#998877665) Gmail Forwarding Confirmation", "x")["code"] == "998877665"
    time.sleep(0)
