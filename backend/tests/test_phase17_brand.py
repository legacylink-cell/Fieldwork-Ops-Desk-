import io
import os
import sys
import asyncio
import zipfile
import requests

API = [l.split("=", 1)[1].strip() for l in open("/app/frontend/.env") if l.startswith("REACT_APP_BACKEND_URL")][0] + "/api"
FOLDERS = {"logos", "icons", "social", "colours", "guidelines", "email-signature"}


def _login(email, pw):
    r = requests.post(f"{API}/auth/login", json={"email": email, "password": pw}, timeout=30)
    r.raise_for_status()
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_admin_manifest_and_zip():
    admin = _login("admin@fieldwork.co", "Fieldwork-Admin-2026")
    d = requests.get(f"{API}/admin/brand", headers=admin, timeout=30).json()
    paths = {f["path"] for f in d["files"]}
    assert len(paths) >= 70 and "<table" in d["signature_html"]
    z = requests.get(f"{API}/admin/brand/kit.zip", headers=admin, timeout=60)
    assert z.status_code == 200
    names = zipfile.ZipFile(io.BytesIO(z.content)).namelist()
    assert {n.split("/")[1] for n in names if n.count("/") >= 2} == FOLDERS
    assert {n.split("/", 1)[1] for n in names} >= paths
    assert requests.get(f"{API}/admin/brand/file/logos/fieldwork-mark-ink.svg", headers=admin, timeout=30).status_code == 200
    assert requests.get(f"{API}/admin/brand/file/../brand.py", headers=admin, timeout=30).status_code == 404


def test_not_public():
    assert requests.get(f"{API}/admin/brand", timeout=30).status_code == 401
    assert requests.get(f"{API}/admin/brand/kit.zip", timeout=30).status_code == 401
    assert requests.get(f"{API}/admin/brand/file/logos/fieldwork-mark-ink.svg", timeout=30).status_code == 401
    assert requests.get(f"{API}/brand-kit/share/not-a-real-token.zip", timeout=30).status_code == 404


def test_share_link_create_download_revoke():
    admin = _login("admin@fieldwork.co", "Fieldwork-Admin-2026")
    s = requests.post(f"{API}/admin/brand/shares", headers=admin, timeout=30).json()
    url = f"{API}/brand-kit/share/{s['token']}.zip"
    try:
        r = requests.get(url, timeout=60)
        assert r.status_code == 200 and r.content[:2] == b"PK"
        assert requests.delete(f"{API}/admin/brand/shares/{s['token']}", headers=admin, timeout=30).json()["revoked"]
        assert requests.get(url, timeout=30).status_code == 404
    finally:
        sys.path.insert(0, "/app/backend")
        from dotenv import load_dotenv
        load_dotenv("/app/backend/.env")
        from motor.motor_asyncio import AsyncIOMotorClient
        async def clean():
            await AsyncIOMotorClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]].brand_shares.delete_one({"_id": s["token"]})
        asyncio.run(clean())
