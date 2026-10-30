# Helper: create/cleanup throwaway client for Phase 15 UI tests. usage: python p15_ui_user.py create|clean <uid>|paid <uid>|unpaid <uid>
import asyncio, os, sys, secrets, requests
from dotenv import load_dotenv
load_dotenv("/app/backend/.env")
from motor.motor_asyncio import AsyncIOMotorClient
API = [l.split("=", 1)[1].strip() for l in open("/app/frontend/.env") if l.startswith("REACT_APP_BACKEND_URL")][0] + "/api"


async def main():
    db = AsyncIOMotorClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
    cmd = sys.argv[1]
    if cmd == "create":
        email = f"test_p15ui{secrets.token_hex(3)}@example.org"
        r = requests.post(f"{API}/auth/register", json={"name": "TEST UI", "company": "TEST UI Co", "email": email, "password": "FreeAccess123!"}, timeout=30)
        print(r.json()["user"]["id"], email)
    elif cmd == "clean":
        uid = sys.argv[2]
        for c in await db.list_collection_names():
            for f in ("user_id", "client_id", "owner_id"):
                await db[c].delete_many({f: uid})
        await db.users.delete_one({"_id": uid})
        print("cleaned")
    elif cmd == "paid":
        await db.users.update_one({"_id": sys.argv[2]}, {"$set": {"tools.review-replies": {"status": "active", "source": "stripe"}}})
    elif cmd == "unpaid":
        await db.users.update_one({"_id": sys.argv[2]}, {"$unset": {"tools.review-replies": ""}})

asyncio.run(main())
