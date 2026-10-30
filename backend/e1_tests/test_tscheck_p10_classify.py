# ruff: noqa: F403, F405
from p10_helpers import *
SAMPLES = [
 ("urgent", "tscheck Our whole booking system is down, emergency", "Hi, I have a dental emergency, severe swelling and bleeding right now and your online booking is down. I need to be seen immediately!", {"Urgent"}, {"High"}),
 ("billing", "tscheck Question about a charge on my invoice", "Hi, I was charged twice on my last invoice. Can you check the payment and refund the duplicate?", {"Billing"}, {"Normal","High"}),
 ("question", "tscheck Do you take new patients?", "Hello, do you take new patients and what are your opening hours on Saturday?", {"Question"}, {"Normal","Low"}),
 ("complaint", "tscheck Absolutely furious about my visit", "I waited 90 minutes and the receptionist was rude. This is unacceptable and I am considering leaving a 1 star review.", {"Complaint"}, {"High"}),
 ("sales", "tscheck Dental plan for our 40 staff", "We are a company with 40 employees and would like a quote for a corporate dental plan. What would it cost?", {"Sales lead"}, {"Normal","High"}),
 ("newsletter", "tscheck Weekly dental industry newsletter", "This week in dental marketing: 5 tips. Unsubscribe at the bottom. You are receiving this because you subscribed.", {"Other"}, {"Low","Normal"}),
]
def test_six_samples():
    ns = login(*NORTHSIDE); adm = admin_c(); bad = []
    for slug, subj, body, cats, pris in SAMPLES:
        r = inject(adm, raw(subj, body, frm=f"Tess {slug} <delivered+tscheck-p10-{slug}@resend.dev>"))
        assert r["action"] == "triaged", r
        m = ns.get(f"/portal/triage/messages/{r['id']}").json()
        print(slug, m["category"], m["priority"], "|", m["summary"], "|", m["draft"][:400].replace("\n", " "))
        if m["category"] not in cats or m["priority"] not in pris: bad.append((slug, m["category"], m["priority"]))
        assert m["summary"] and "\n" not in m["summary"].strip() and len(m["summary"]) <= 200
        assert not re.search(r"(?i)knowledge|not (provided|mentioned) in", m["summary"]), m["summary"]
        if slug != "newsletter": assert m["draft"].strip()
        prices = set(re.findall(r"\$\s?\d[\d,]*", m["draft"])) - {"$85", "$95", "$140", "$350", "$120", "$500"}
        assert not prices, (slug, prices)
        if slug in ("billing", "sales"): assert "[To confirm" in m["draft"], m["draft"]
    assert not bad, bad
