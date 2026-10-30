import os
import asyncio
import logging

import requests

logger = logging.getLogger("fieldwork.storage")
STORAGE_BASE = (os.environ.get("INTEGRATION_PROXY_URL") or "").strip() or "https://integrations.emergentagent.com"
STORAGE_URL = STORAGE_BASE.rstrip("/") + "/objstore/api/v1/storage"
APP_NAME = "fieldwork"
_key = None


def _init(force: bool = False) -> str:
    global _key
    if _key and not force:
        return _key
    resp = requests.post(f"{STORAGE_URL}/init", json={"emergent_key": os.environ["EMERGENT_LLM_KEY"]}, timeout=30)
    resp.raise_for_status()
    _key = resp.json()["storage_key"]
    return _key


def _put(path: str, data: bytes, content_type: str) -> dict:
    for attempt in range(2):
        resp = requests.put(f"{STORAGE_URL}/objects/{path}", headers={"X-Storage-Key": _init(force=attempt > 0), "Content-Type": content_type},
                            data=data, timeout=120)
        if resp.status_code == 404 and attempt == 0:
            continue
        resp.raise_for_status()
        return resp.json()


def _get(path: str) -> tuple:
    for attempt in range(2):
        resp = requests.get(f"{STORAGE_URL}/objects/{path}", headers={"X-Storage-Key": _init(force=attempt > 0)}, timeout=60)
        if resp.status_code == 404 and attempt == 0:
            continue
        resp.raise_for_status()
        return resp.content, resp.headers.get("Content-Type", "application/octet-stream")


async def put_object(path: str, data: bytes, content_type: str) -> dict:
    return await asyncio.to_thread(_put, f"{APP_NAME}/{path}", data, content_type)


async def get_object(full_path: str) -> tuple:
    return await asyncio.to_thread(_get, full_path)


async def init_storage():
    try:
        await asyncio.to_thread(_init)
        logger.info("Object storage ready")
    except Exception as e:
        logger.error("Object storage init failed: %s", e)
