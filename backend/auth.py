import os
import uuid
from datetime import datetime, timezone, timedelta
from typing import Optional

import bcrypt
import jwt
from fastapi import APIRouter, HTTPException, Request, Response, Depends
from pydantic import BaseModel, Field

from core import db, now_iso, EMAIL_RE, client_ip, IS_PROD
from models import User

JWT_ALG = "HS256"
ACCESS_TTL = timedelta(minutes=15)
REFRESH_TTL = timedelta(days=7)
SESSION_TTL = timedelta(days=7)
LOCKOUT_ATTEMPTS = 5
LOCKOUT_WINDOW = timedelta(minutes=15)

MSG_EXISTS = "An account with this email already exists"
MSG_SHORT = "Use at least 8 characters"
MSG_BAD_LOGIN = "Email or password is incorrect"
MSG_DISABLED = "This account has been disabled. Email hello@fieldworkopsdesk.com and we'll sort it out."


router = APIRouter(prefix="/api/auth", tags=["auth"])


def jwt_secret() -> str:
    return os.environ["JWT_SECRET"]


def hash_password(pw: str) -> str:
    return bcrypt.hashpw(pw.encode(), bcrypt.gensalt()).decode()


def verify_password(pw: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(pw.encode(), hashed.encode())
    except ValueError:
        return False


def new_user_id() -> str:
    return f"user_{uuid.uuid4().hex[:12]}"


def make_token(uid: str, kind: str, ttl: timedelta, tv: int = 0) -> str:
    payload = {"sub": uid, "type": kind, "tv": tv, "exp": datetime.now(timezone.utc) + ttl}
    return jwt.encode(payload, jwt_secret(), algorithm=JWT_ALG)


def _cookie(resp: Response, key: str, value: str, ttl: timedelta):
    resp.set_cookie(key=key, value=value, httponly=True, secure=True, samesite="lax", max_age=int(ttl.total_seconds()), path="/")


def issue_tokens(resp: Response, uid: str, tv: int = 0) -> str:
    access = make_token(uid, "access", ACCESS_TTL, tv)
    _cookie(resp, "access_token", access, ACCESS_TTL)
    _cookie(resp, "refresh_token", make_token(uid, "refresh", REFRESH_TTL, tv), REFRESH_TTL)
    return access


async def token_version(uid: str) -> int:
    return ((await db.users.find_one({"_id": uid}, {"token_version": 1})) or {}).get("token_version", 0)


async def _user_by_id(uid: str) -> Optional[User]:
    return User.from_mongo(await db.users.find_one({"_id": uid}))


async def _user_from_jwt(token: str, kind: str = "access") -> Optional[User]:
    try:
        payload = jwt.decode(token, jwt_secret(), algorithms=[JWT_ALG])
    except jwt.InvalidTokenError:
        return None
    if payload.get("type") != kind:
        return None
    doc = await db.users.find_one({"_id": payload.get("sub", "")})
    if not doc or payload.get("tv", 0) != doc.get("token_version", 0):
        return None
    return User.from_mongo(doc)


async def current_user(request: Request) -> User:
    if (t := request.cookies.get("access_token")) and (u := await _user_from_jwt(t)):
        return u
    auth = request.headers.get("Authorization", "")
    if auth.startswith("Bearer "):
        t = auth[7:].strip()
        if u := await _user_from_jwt(t):
            return u
    raise HTTPException(401, "Not authenticated")


async def require_client(user: User = Depends(current_user)) -> User:
    if user.role != "client":
        raise HTTPException(403, "Client accounts only")
    return user


async def require_admin(user: User = Depends(current_user)) -> User:
    if user.role != "admin":
        raise HTTPException(403, "Admin access required")
    return user


class RegisterIn(BaseModel):
    name: str = Field(default="", max_length=120)
    company: str = Field(default="", max_length=160)
    email: str = Field(default="", max_length=254)
    password: str = Field(default="", max_length=200)


class LoginIn(BaseModel):
    email: str = Field(default="", max_length=254)
    password: str = Field(default="", max_length=200)


class AuthOut(BaseModel):
    user: User
    access_token: Optional[str] = None


def _client_ip(request: Request) -> str:
    return client_ip(request)


@router.post("/register", response_model=AuthOut, response_model_by_alias=False, status_code=201)
async def register(body: RegisterIn, response: Response, request: Request):
    email = body.email.strip().lower()
    if not body.name.strip():
        raise HTTPException(422, "Tell us your name")
    if not body.company.strip():
        raise HTTPException(422, "Tell us your company name")
    if not EMAIL_RE.match(email):
        raise HTTPException(422, "Enter a valid email address")
    if len(body.password) < 8:
        raise HTTPException(422, MSG_SHORT)
    if await db.users.find_one({"email": email}, {"_id": 1}):
        raise HTTPException(409, MSG_EXISTS)
    user = User(_id=new_user_id(), email=email, name=body.name.strip(), company=body.company.strip(),
                role="client", providers=["password"], created_at=now_iso())
    doc = user.to_mongo()
    doc["password_hash"] = hash_password(body.password)
    doc["email_verified"] = False
    await db.users.insert_one(doc)
    from leads import record
    await record("signup", email=email, request=request, key=f"signup:{user.id}", name=user.name, company=user.company,
                 at=user.created_at, detail={"method": "Email and password"})
    from trial import send_verification
    await send_verification(doc)
    user.email_verified = False
    return AuthOut(user=user, access_token=issue_tokens(response, user.id))


@router.post("/login", response_model=AuthOut, response_model_by_alias=False)
async def login(body: LoginIn, request: Request, response: Response):
    email = body.email.strip().lower()
    ident = f"{_client_ip(request)}:{email}"
    now = datetime.now(timezone.utc)
    att = await db.login_attempts.find_one({"identifier": ident})
    if att and att.get("locked_until") and datetime.fromisoformat(att["locked_until"]) > now:
        raise HTTPException(429, "Too many attempts. Try again in 15 minutes.")
    doc = await db.users.find_one({"email": email})
    if doc and IS_PROD and doc.get("suspended") and doc.get("disabled_at"):
        raise HTTPException(403, MSG_DISABLED)
    if not doc or not doc.get("password_hash") or not verify_password(body.password, doc["password_hash"]):
        count = (att or {}).get("count", 0) + 1
        update = {"count": count, "updated_at": now.isoformat()}
        if count >= LOCKOUT_ATTEMPTS:
            update = {"count": 0, "locked_until": (now + LOCKOUT_WINDOW).isoformat(), "updated_at": now.isoformat()}
        await db.login_attempts.update_one({"identifier": ident}, {"$set": update}, upsert=True)
        raise HTTPException(401, MSG_BAD_LOGIN)
    await db.login_attempts.delete_one({"identifier": ident})
    await db.users.update_one({"_id": doc["_id"]}, {"$set": {"last_login_at": now.isoformat()}})
    user = User.from_mongo(doc)
    return AuthOut(user=user, access_token=issue_tokens(response, user.id, doc.get("token_version", 0)))


@router.post("/refresh")
async def refresh(request: Request, response: Response):
    token = request.cookies.get("refresh_token")
    user = await _user_from_jwt(token, "refresh") if token else None
    if not user:
        raise HTTPException(401, "Not authenticated")
    access = make_token(user.id, "access", ACCESS_TTL, await token_version(user.id))
    _cookie(response, "access_token", access, ACCESS_TTL)
    return {"ok": True, "access_token": access}


@router.post("/logout")
async def logout(request: Request, response: Response):
    for k in ("access_token", "refresh_token", "session_token"):
        response.delete_cookie(k, path="/", secure=True, httponly=True, samesite="lax")
    return {"ok": True}


@router.get("/me", response_model=User, response_model_by_alias=False)
async def me(user: User = Depends(current_user)):
    return user


@router.get("/session")
async def session(request: Request, response: Response):
    """Anonymous-friendly session probe: 200 with user or null (refreshes the access cookie when possible)."""
    try:
        user = await current_user(request)
    except HTTPException:
        user = None
        if (t := request.cookies.get("refresh_token")) and (user := await _user_from_jwt(t, "refresh")):
            _cookie(response, "access_token", make_token(user.id, "access", ACCESS_TTL, await token_version(user.id)), ACCESS_TTL)
    return {"user": user.model_dump(by_alias=False) if user else None}


async def ensure_auth_indexes():
    await db.users.create_index("email", unique=True)
    await db.login_attempts.create_index("identifier")
