import os
import re
import socket
import ipaddress
from pathlib import Path
from decimal import Decimal
from datetime import datetime, timezone
from typing import Optional, Annotated, Literal

from bson import ObjectId
from bson.errors import InvalidId
from dotenv import load_dotenv
from fastapi import HTTPException
from motor.motor_asyncio import AsyncIOMotorClient
from pydantic import BaseModel, Field, ConfigDict, BeforeValidator

load_dotenv(Path(__file__).parent / '.env')

client = AsyncIOMotorClient(os.environ['MONGO_URL'])
db = client[os.environ['DB_NAME']]

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$")

MODELS = {
    "Claude Sonnet 5.5": ("anthropic", "claude-sonnet-5-5"),
    "GPT 5.5": ("openai", "gpt-5.5"),
    "Gemini 3.1 Pro": ("gemini", "gemini-3.1-pro-preview"),
}
ModelLabel = Literal["Claude Sonnet 5.5", "GPT 5.5", "Gemini 3.1 Pro"]


def host_is_public(host: str) -> bool:
    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror:
        return False
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            return False
    return True


def client_ip(request) -> str:
    # Ingress appends TRUSTED_PROXY_HOPS entries; anything further left is client-supplied.
    hops = int(os.environ["TRUSTED_PROXY_HOPS"])
    parts = [p.strip() for p in request.headers.get("X-Forwarded-For", "").split(",") if p.strip()]
    if parts:
        return parts[-(hops + 1)] if len(parts) > hops else parts[0]
    return request.client.host if request.client else "unknown"


def current_month() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m")

PyObjectId = Annotated[str, BeforeValidator(lambda v: str(v) if isinstance(v, ObjectId) else v)]


class BaseDocument(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="ignore")
    id: Optional[PyObjectId] = Field(default=None, alias="_id")

    def to_mongo(self) -> dict:
        doc = self.model_dump(by_alias=True)
        if doc.get("_id") is None:
            doc.pop("_id", None)
        return doc

    @classmethod
    def from_mongo(cls, doc: Optional[dict]):
        return cls.model_validate(doc) if doc else None


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def oid_or_404(value: str, what: str = "Not found") -> ObjectId:
    try:
        return ObjectId(value)
    except (InvalidId, TypeError):
        raise HTTPException(404, what)


def dsum(values) -> float:
    return float(sum((Decimal(str(v)) for v in values), Decimal("0")))
