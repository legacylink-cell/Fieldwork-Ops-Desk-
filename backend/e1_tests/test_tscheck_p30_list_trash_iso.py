# ruff: noqa: F403, F405
from p30_helpers import *


def test_close_undo_delete_trash_restore_isolation():
    adm, ns, made = admin_c(), login(*NORTHSIDE), []
    uid = None
    try:
        ids = [inject(adm, raw(f"tscheck-p30 list {i}", f"Hi, can I book a cleaning next week? ({i})"), made)["id"] for i in range(3)]
        r = ns.post("/portal/triage/messages/bulk", json={"ids": ids, "action": "close"})
        assert r.status_code == 200 and r.json()["message"] == "3 closed", r.text
        assert all(ns.get(f"/portal/triage/messages/{i}").json()["status"] == "Done" for i in ids)
        ns.post("/portal/triage/messages/bulk", json={"ids": ids, "action": "undo_close"})
        assert all(ns.get(f"/portal/triage/messages/{i}").json()["status"] == "Open" for i in ids)
        ns.post("/portal/triage/messages/bulk", json={"ids": [ids[0]], "action": "close"})
        r = ns.post("/portal/triage/messages/bulk", json={"ids": ids[:2], "action": "delete"})
        assert set(r.json()["done"]) == set(ids[:2]), r.text
        assert ns.get(f"/portal/triage/messages/{ids[0]}").status_code == 404
        tr = {t["id"]: t for t in ns.get("/portal/triage/trash").json()}
        assert set(ids[:2]) <= set(tr)
        # isolation
        uid, other = triage_user()
        for path, body in (("messages/bulk", {"ids": [ids[2]], "action": "close"}), ("messages/bulk", {"ids": [ids[2]], "action": "delete"}),
                           ("trash/restore", {"ids": [ids[0]]})):
            r = other.post(f"/portal/triage/{path}", json=body)
            assert r.status_code in (403, 404) or (r.status_code == 200 and not r.json().get("done")), (path, r.status_code, r.text)
        assert ns.get(f"/portal/triage/messages/{ids[2]}").json()["status"] == "Open"
        assert ns.get(f"/portal/triage/messages/{ids[0]}").status_code == 404
        r = ns.post("/portal/triage/trash/restore", json={"ids": [ids[0]]})
        assert r.json()["done"] == [ids[0]] and ns.get(f"/portal/triage/messages/{ids[0]}").json()["status"] == "Done", r.text
    finally:
        if uid:
            drop_user(uid)
        cleanup(made)
