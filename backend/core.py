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

IS_PROD = os.environ.get("APP_ENV", "preview").strip().lower() == "production"


def env(name: str) -> str:
    """Optional secret: empty, whitespace or the literal 'unset' (any case) means not configured."""
    v = (os.environ.get(name) or "").strip()
    return "" if v.lower() == "unset" else v

NO_DASH_RULE = "Never use em dashes or en dashes (the long dash characters). Use commas, periods, colons or parentheses instead; for number ranges write 'to' or a plain hyphen."
_DASH = re.compile("[\u2013\u2014]")


def undash(text: str) -> str:
    if not isinstance(text, str) or not _DASH.search(text):
        return text
    t = re.sub(r"(?m)^(\s*)[\u2013\u2014]\s*", r"\1- ", text)
    t = re.sub(r"(\d)\s*[\u2013\u2014]\s*(\$?\d)", r"\1-\2", t)
    t = re.sub(r"\s*[\u2013\u2014]\s*(?=\n|$)", ".", t)
    t = re.sub(r"\s+[\u2013\u2014]\s+|(?<=\w)[\u2013\u2014](?=\w)|\s*[\u2013\u2014]\s*", ", ", t)
    t = re.sub(r",\s*([,.;:!?])", r"\1", t)
    return re.sub(r"([.;:!?]),", r"\1", t)


def deep_undash(v):
    if isinstance(v, str):
        return undash(v)
    if isinstance(v, list):
        return [deep_undash(x) for x in v]
    if isinstance(v, dict):
        return {k: deep_undash(x) for k, x in v.items()}
    return v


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
