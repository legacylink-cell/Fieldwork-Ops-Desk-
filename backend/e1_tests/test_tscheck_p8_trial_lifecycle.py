# ruff: noqa: F403, F405
from conftest import *
def _ends(a, uid, days): return a.post(f"/admin/clients/{uid}/trial/ends-at", json={"ends_at": (datetime.now(timezone.utc) + timedelta(days=days)).isoformat()})
def test_reminder_once():
    c, email, uid = trial_user("p8rem"); a = admin_c()
    assert _ends(a, uid, 2.9).status_code == 200
    end = time.time() + 290
    while time.time() < end and not mdb().users.find_one({"_id": uid})["trial"].get("reminder_message_id"): time.sleep(5)
    t = mdb().users.find_one({"_id": uid})["trial"]; assert t.get("reminder_message_id") and t.get("reminded"), t
    mid = t["reminder_message_id"]; time.sleep(35)
    assert mdb().users.find_one({"_id": uid})["trial"]["reminder_message_id"] == mid
def test_expiry_locks_keeps_data_and_extend():
    c, email, uid = trial_user("p8exp"); a = admin_c()
    c.get("/portal/chatbot"); c.post("/portal/chatbot/domains", json={"domain": HOST})
    pid = mdb().bots.find_one({"client_id": uid})["public_id"]
    assert _ends(a, uid, -0.01).status_code == 200
    assert c.post("/portal/tools/email/draft", json={"email": "hi", "intent": "Answer"}).status_code in (402, 403)
    assert wchat(pid, "hi").status_code in (402, 403, 423, 429)
    assert mdb().bots.find_one({"client_id": uid})  # data kept
    before = datetime.fromisoformat(mdb().users.find_one({"_id": uid})["trial"]["ends_at"])
    _ends(a, uid, 5)
    before = datetime.fromisoformat(mdb().users.find_one({"_id": uid})["trial"]["ends_at"])
    r = a.post(f"/admin/clients/{uid}/trial/extend"); assert r.status_code == 200, r.text
    after = datetime.fromisoformat(mdb().users.find_one({"_id": uid})["trial"]["ends_at"])
    assert abs((after - before).total_seconds() - 7 * 86400) < 120, (before, after)
