# ruff: noqa: F811
"""Phase 13 edge cases (iteration 20): source spoofing, lead-email sender fallback, hand-forwarded reviews, redirects, dedupe by message id."""
import secrets

import requests

from tests.test_phase13_connect import API, env13, conn, leads, inject  # noqa: F401


def _url(sess, k):
    return API + "/leads/in/" + conn(sess, k)["web_url"].rsplit("/", 1)[1]


# Public web address: unsafe redirect ignored, thank_you_url validation, form 422
def test_redirect_and_thank_you_validation(env13):
    db, ids, sess = env13
    url = _url(sess, "a")
    r = requests.post(url, data={"email": "rd1@gmail.com", "redirect": "javascript:alert(1)"}, allow_redirects=False, timeout=20)
    assert r.status_code == 200 and r.json() == {"ok": True}
    r = sess["a"].put(f"{API}/portal/connect", json={"thank_you_url": "ftp://x"}, timeout=20)
    assert r.status_code == 422
    r = sess["a"].put(f"{API}/portal/connect", json={"thank_you_url": "https://example.org/ty"}, timeout=20)
    assert r.ok and r.json()["thank_you_url"] == "https://example.org/ty"
    r = requests.post(url, data={"email": "rd2@gmail.com"}, allow_redirects=False, timeout=20)
    assert r.status_code == 303 and r.headers["location"] == "https://example.org/ty"
    r = requests.post(url, data={"name": "x"}, allow_redirects=False, timeout=20)
    print("FORM_NO_CONTACT", r.status_code, r.headers.get("content-type"), r.text[:120])
    sess["a"].put(f"{API}/portal/connect", json={"thank_you_url": ""}, timeout=20)


# Public submitter sets source=Chatbot: should NOT force enrollment when auto_enroll is off
def test_source_spoof_does_not_force_enroll(env13):
    db, ids, sess = env13
    sess["b"].get(f"{API}/portal/sequences", timeout=20)
    db.sequences.update_one({"client_id": ids["b"]}, {"$set": {"on": True}})
    sess["b"].put(f"{API}/portal/connect", json={"auto_enroll": False}, timeout=20)
    url = _url(sess, "b")
    assert requests.post(url, json={"email": "spoof.src@gmail.com", "source": "Chatbot"}, timeout=20).ok
    [lead] = [x for x in leads(sess, "b") if x["email"] == "spoof.src@gmail.com"]
    print("SPOOF", lead["source"], lead["status"])
    assert lead["status"] != "Enrolled", "public 'source: Chatbot' bypasses the auto-enroll toggle"


# Lead email without a labelled Email: forwarded From is a form tool noreply address
def test_lead_email_tool_sender_not_used_as_lead(env13):
    db, ids, sess = env13
    c = conn(sess, "a")
    body = "---------- Forwarded message ---------\nFrom: Squarespace <no-reply@squarespace.info>\n\nForm Submission\nJane wants a quote, call 214-555-0177"
    r1 = inject(sess, c["lead_email"], "Fwd: Form Submission", body)
    body2 = body.replace("Jane", "Bob").replace("0177", "0188")
    r2 = inject(sess, c["lead_email"], "Fwd: Form Submission 2", body2)
    l1 = sess["a"].get(f"{API}/portal/connect/leads/{r1['lead_id']}", timeout=20).json()
    print("TOOL_SENDER", l1["email"], l1["phone"], r1["lead_id"] == r2["lead_id"])
    assert r1["lead_id"] != r2["lead_id"], "two different form leads merged into one via the tool's noreply address"


# Same Message-ID re-injected does not grow history
def test_lead_email_same_message_id_dedup(env13):
    db, ids, sess = env13
    c = conn(sess, "a")
    mid = "dup" + secrets.token_hex(4)
    r1 = inject(sess, c["lead_email"], "Fwd: lead", "Name: Dee Dup\nEmail: dee.dup@gmail.com", mid=mid)
    inject(sess, c["lead_email"], "Fwd: lead", "Name: Dee Dup\nEmail: dee.dup@gmail.com", mid=mid)
    lead = sess["a"].get(f"{API}/portal/connect/leads/{r1['lead_id']}", timeout=20).json()
    assert len(lead["history"]) == 1


# Review forwarded by hand (From = owner's own gmail): platform should still be detected
def test_hand_forwarded_google_review(env13):
    db, ids, sess = env13
    c = conn(sess, "a")
    body = ("---------- Forwarded message ---------\nFrom: Google Business Profile <businessprofile-noreply@google.com>\n"
            "Subject: New review\n\nAnna Bell left a review for P13 a Co\n4 star\n\"Good work, a little late but tidy and polite.\"\n"
            "Reply to review: https://business.google.com/reviews/respond?r=zz")
    r = inject(sess, c["reviews_email"], "Fwd: New review", body, frm="Tess Owner <tess.owner@gmail.com>")
    it = sess["a"].get(f"{API}/portal/connect/inbox/item/{r['item_id']}", timeout=20).json()
    print("HAND_FWD", it["platform"], it["reviewer"], it["stars"], it["status"], it["text"][:40])
    assert it["platform"] == "Google"


# Unit: platform detection false positive on 'meta' substring
def test_platform_meta_false_positive():
    import connect
    r = connect.parse_review("alerts@nextdoor.com", "New recommendation", 'Lia Ng reviewed you\n"Great metal roof install, very clean job site."')
    print("META", r["platform"])
    assert r["platform"] != "Facebook"


# No drafter access -> ignored, nothing stored
def test_no_drafter_access_ignored(env13):
    db, ids, sess = env13
    c = conn(sess, "n")
    r = inject(sess, c["drafts_email"], "Fwd: hi", "From: X Y <x.y@gmail.com>\n\nHello?")
    assert r.get("action") in ("ignored",) or db.connect_inbox.count_documents({"client_id": ids["n"]}) == 0
    assert db.connect_inbox.count_documents({"client_id": ids["n"]}) == 0
