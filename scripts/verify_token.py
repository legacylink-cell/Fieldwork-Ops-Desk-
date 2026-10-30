"""Test helper: print a fresh verification token for an account. Usage: python scripts/verify_token.py <email>"""
import os
import sys
import asyncio
import hashlib
import secrets
from datetime import datetime, timezone, timedelta

from dotenv import load_dotenv
from motor.motor_asyncio import AsyncIOMotorClient

load_dotenv("/app/backend/.env")


async def main(email: str, expired: bool):
    db = AsyncIOMotorClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
    u = await db.users.find_one({"email": email.lower()})
    if not u:
        sys.exit("no such user")
    t = secrets.token_urlsafe(16)
    now = datetime.now(timezone.utc)
    await db.email_verifications.insert_one({"token_hash": hashlib.sha256(t.encode()).hexdigest(), "user_id": u["_id"], "created_at": now,
                                             "expires_at": now + (timedelta(hours=-1) if expired else timedelta(hours=24)), "used_at": None})
    print(t)


asyncio.run(main(sys.argv[1], "--expired" in sys.argv))
