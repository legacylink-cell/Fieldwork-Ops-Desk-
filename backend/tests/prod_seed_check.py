"""Runs startup seeding in production mode against a throwaway database. Invoked by test_prod_no_demo_seed.py."""
import asyncio
import json
import os
import sys

sys.path.insert(0, "/app/backend")
assert os.environ["APP_ENV"] == "production" and os.environ["DB_NAME"].startswith("fw_prodseed_test_")

from core import db, client, now_iso  # noqa: E402
import seed  # noqa: E402

DEMO = [os.environ[k].lower() for k in ("ADMIN_EMAIL", "DEMO_CLIENT_EMAIL", "NORTHSIDE_EMAIL", "BRIGHTLINE_EMAIL", "JUNIPER_EMAIL")]
HALDEN = os.environ["DEMO_CLIENT_EMAIL"].lower()


async def main():
    out = {}
    try:
        # An old Halden record already in production, with one automation and one invoice of its own.
        await db.users.insert_one({"_id": "user_halden_old", "email": HALDEN, "name": "Tom Halden", "company": "Halden & Sons Plumbing",
                                   "role": "client", "password_hash": "x", "created_at": now_iso()})
        await db.automations.insert_one({"_id": "auto_old", "client_id": "user_halden_old", "name": "QuickBooks payment reminders"})
        await db.invoices.insert_one({"_id": "inv_old", "client_id": "user_halden_old", "description": "Growth plan", "amount": 149})

        await seed.run_seeds()
        await seed.link_demo_audit("rep_x")

        out["created_demo_users"] = [e for e in DEMO if e != HALDEN and await db.users.find_one({"email": e})]
        h = await db.users.find_one({"email": HALDEN})
        out["halden_exists"] = bool(h)
        out["halden_disabled"] = bool(h and h.get("suspended") and h.get("disabled_at") and "password_hash" not in h and h.get("role") == "client")
        out["old_records_kept"] = bool(await db.automations.find_one({"_id": "auto_old", "name": "QuickBooks payment reminders"})
                                       and await db.invoices.find_one({"_id": "inv_old", "amount": 149}))
        out["new_automations"] = await db.automations.count_documents({"_id": {"$ne": "auto_old"}})
        out["new_invoices"] = await db.invoices.count_documents({"_id": {"$ne": "inv_old"}})
        out["demo_leads"] = await db.leads.count_documents({})
        out["chatbots"] = await db.chatbots.count_documents({})

        from admin import list_clients
        rows = await list_clients()
        row = next((r for r in rows if r.user.email == HALDEN), None)
        out["admin_list_disabled"] = bool(row and row.user.disabled_at)

        from admin_delete import delete_client, ClientDeleteIn

        class Admin:
            email = "owner-test@example.com"
        r = await delete_client("user_halden_old", ClientDeleteIn(confirm=HALDEN), admin=Admin())
        out["delete_ok"] = r.ok and bool(r.batch)
        out["gone_after_delete"] = not await db.users.find_one({"_id": "user_halden_old"})
        out["in_trash"] = await db.trash.count_documents({"batch": r.batch}) > 0
    finally:
        await client.drop_database(os.environ["DB_NAME"])
    print("RESULT " + json.dumps(out))


asyncio.run(main())
