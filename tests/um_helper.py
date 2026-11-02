"""Helper for unmatched-mail UI testing: seed / inspect / cleanup."""
import os, sys, uuid, json, requests
from pymongo import MongoClient
from dotenv import dotenv_values

BASE = dotenv_values("/app/frontend/.env")["REACT_APP_BACKEND_URL"].rstrip("/")
be = dotenv_values("/app/backend/.env")
db = MongoClient(be["MONGO_URL"])[be["DB_NAME"]]


def admin():
    s = requests.Session()
    r = s.post(f"{BASE}/api/auth/login", json={"email": "admin@fieldwork.co", "password": "Fieldwork-Admin-2026"})
    assert r.status_code == 200, r.text
    return s


def inject(s, to, subject, frm="Jane Doe <jane.test@example.com>"):
    mid = f"<{uuid.uuid4().hex}@um.test>"
    raw = f"From: {frm}\r\nTo: {to}\r\nSubject: {subject}\r\nMessage-ID: {mid}\r\nDate: Mon, 05 Jan 2026 10:00:00 +0000\r\nContent-Type: text/plain\r\n\r\nHello, I need a quote for a cleaning. Call me at 555-0100.\r\n"
    r = s.post(f"{BASE}/api/admin/triage/inject", json={"raw": raw})
    return r.status_code, r.json()


if __name__ == "__main__":
    cmd = sys.argv[1]
    s = admin()
    if cmd == "seed":
        tag = "nosuchtag-" + uuid.uuid4().hex[:6]
        out = []
        out.append(inject(s, f"support+{tag}@fieldworkopsdesk.com", "TEST_UM support A"))
        out.append(inject(s, f"support+{tag}@fieldworkopsdesk.com", "TEST_UM support B"))
        out.append(inject(s, f"leads+leadtag-{uuid.uuid4().hex[:6]}@fieldworkopsdesk.com", "TEST_UM lead C"))
        out.append(inject(s, f"leads+leadtag-{uuid.uuid4().hex[:6]}@fieldworkopsdesk.com", "TEST_UM lead D"))
        out.append(inject(s, "hello@fieldworkopsdesk.com", "TEST_UM plain hello"))
        print(json.dumps(out, indent=1))
        print("TAG", tag)
    elif cmd == "list":
        r = s.get(f"{BASE}/api/admin/inbound/unmatched")
        d = r.json()
        print("count", d["count"])
        for it in d["items"]:
            print(it["id"], it["subject"], it["to"], it["reason"], it["status"])
        k = s.get(f"{BASE}/api/admin/kpis").json() if s.get(f"{BASE}/api/admin/kpis").status_code == 200 else None
    elif cmd == "clients":
        for c in s.get(f"{BASE}/api/admin/clients").json():
            print(c["user"]["id"], c["user"]["email"])
    elif cmd == "clientcheck":
        c = requests.Session()
        c.post(f"{BASE}/api/auth/login", json={"email": "tom@haldenandsons.co", "password": "Halden-Demo-2026"})
        print("client GET", c.get(f"{BASE}/api/admin/inbound/unmatched").status_code)
    elif cmd == "cleanup":
        mids = [d["message_id"] for d in db.triage_unmatched.find({"message_id": {"$regex": "@um.test$"}})]
        print("unmatched", db.triage_unmatched.delete_many({"message_id": {"$regex": "@um.test$"}}).deleted_count)
        print("leads", db.seq_leads.delete_many({"subject": {"$regex": "^TEST_UM"}}).deleted_count if True else 0)
        for coll in ("connect_items", "leads", "inbound_leads"):
            try:
                n = db[coll].delete_many({"message_id": {"$in": mids}}).deleted_count
                print(coll, n)
            except Exception as e:
                print(coll, e)
    elif cmd == "state":
        for d in db.triage_unmatched.find({"message_id": {"$regex": "@um.test$"}}):
            print(d["_id"], d["subject"], d.get("status"), d.get("result"))
