import re
import asyncio
import secrets
from typing import List, Optional, Type, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, ValidationError
from pymongo.errors import DuplicateKeyError

from core import db, now_iso, oid_or_404, EMAIL_RE
from auth import require_admin, hash_password, new_user_id
from models import (User, Project, ProjectIn, Automation, AutomationIn, SavingsEntry, SavingsIn, Invoice, InvoiceIn,
                    Message, MessageIn, CatalogItem, CatalogIn, AutomationRequest, RequestStatusIn, Totals, partial)
from portal import totals_and_months, owned
from billing import chats_used, limits_for, emails_used, email_limit_for

router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(require_admin)])


def slugify(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:120] or "item"


async def get_client(cid: str) -> User:
    user = User.from_mongo(await db.users.find_one({"_id": cid, "role": "client"}))
    if not user:
        raise HTTPException(404, "Client not found")
    return user


def merge_validate(model_in: Type[BaseModel], current: dict, patch: BaseModel) -> dict:
    merged = {k: current.get(k) for k in model_in.model_fields} | patch.model_dump(exclude_unset=True)
    try:
        return model_in.model_validate(merged).model_dump()
    except ValidationError as e:
        raise HTTPException(422, e.errors(include_url=False, include_context=False))


# ---------- overview & leads ----------
@router.get("/overview")
async def overview():
    leads, clients, open_req, unread = await asyncio.gather(
        db.leads.count_documents({}), db.users.count_documents({"role": "client", "disabled_at": {"$exists": False}}),
        db.requests.count_documents({"status": {"$nin": ["Live", "Declined"]}}),
        db.messages.count_documents({"sender": "client", "read_by_admin": False}),
    )
    return {"leads": leads, "clients": clients, "open_requests": open_req, "unread_messages": unread}


class LeadRow(BaseModel):
    id: str
    name: str = ""
    email: str
    company: str = ""
    phone: str = ""
    message: str = ""
    source: str
    report_id: Optional[str] = None
    created_at: str


@router.get("/leads", response_model=List[LeadRow])
async def admin_leads(source: Optional[Literal["audit", "contact"]] = None, limit: int = Query(200, ge=1, le=1000)):
    q = {"source": source} if source else {}
    docs = await db.leads.find(q).sort("created_at", -1).to_list(limit)
    return [LeadRow(id=str(d.pop("_id")), **{k: v for k, v in d.items() if k in LeadRow.model_fields}) for d in docs]


# ---------- clients ----------
class ClientRow(BaseModel):
    user: User
    projects: int
    automations: int
    totals: Totals
    open_requests: int
    unread_messages: int
    chats_used: int = 0
    chats_limit: Optional[int] = None
    emails_used: int = 0
    emails_limit: int = 0


async def client_row(u: User) -> ClientRow:
    savings = await owned("savings", SavingsEntry, u.id)
    totals, _ = totals_and_months(savings)
    p, a, r, m, used, doc = await asyncio.gather(
        db.projects.count_documents({"client_id": u.id}), db.automations.count_documents({"client_id": u.id}),
        db.requests.count_documents({"client_id": u.id, "status": {"$nin": ["Live", "Declined"]}}),
        db.messages.count_documents({"client_id": u.id, "sender": "client", "read_by_admin": False}),
        chats_used(u.id), db.users.find_one({"_id": u.id}))
    return ClientRow(user=u, projects=p, automations=a, totals=totals, open_requests=r, unread_messages=m,
                     chats_used=used, chats_limit=limits_for(doc)[1], emails_used=await emails_used(u.id), emails_limit=email_limit_for(doc))


@router.get("/clients", response_model=List[ClientRow], response_model_by_alias=False)
async def list_clients():
    users = [User.from_mongo(d) for d in await db.users.find({"role": "client", "disabled_at": {"$exists": False}}).sort("created_at", -1).to_list(1000)]
    return await asyncio.gather(*(client_row(u) for u in users))


class ClientCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    company: str = Field(min_length=1, max_length=160)
    email: str = Field(max_length=254)
    password: str = Field(min_length=8, max_length=200)


@router.post("/clients", response_model=User, response_model_by_alias=False, status_code=201)
async def create_client(body: ClientCreate):
    email = body.email.strip().lower()
    if not EMAIL_RE.match(email):
        raise HTTPException(422, "Enter a valid email address")
    user = User(_id=new_user_id(), email=email, name=body.name.strip(), company=body.company.strip(),
                role="client", providers=["password"], created_at=now_iso())
    doc = user.to_mongo()
    doc["password_hash"] = hash_password(body.password)
    try:
        await db.users.insert_one(doc)
    except DuplicateKeyError:
        raise HTTPException(409, "An account with this email already exists")
    return user


class ClientPatch(BaseModel):
    name: Optional[str] = Field(default=None, max_length=120)
    company: Optional[str] = Field(default=None, max_length=160)


@router.patch("/clients/{cid}", response_model=User, response_model_by_alias=False)
async def update_client(cid: str, body: ClientPatch):
    await get_client(cid)
    upd = {k: v.strip() for k, v in body.model_dump(exclude_none=True).items()}
    if upd:
        await db.users.update_one({"_id": cid}, {"$set": upd})
    return await get_client(cid)


class ClientDetail(ClientRow):
    has_password: bool = False
    project_list: List[Project]
    automation_list: List[Automation]
    savings_list: List[SavingsEntry]
    invoice_list: List[Invoice]
    request_list: List[AutomationRequest]


@router.get("/clients/{cid}", response_model=ClientDetail, response_model_by_alias=False)
async def client_detail(cid: str):
    u = await get_client(cid)
    row, projects, automations, savings, invoices, requests = await asyncio.gather(
        client_row(u), owned("projects", Project, cid), owned("automations", Automation, cid),
        owned("savings", SavingsEntry, cid, ("month", -1)), owned("invoices", Invoice, cid, ("date", -1)),
        owned("requests", AutomationRequest, cid))
    return ClientDetail(**row.model_dump(), project_list=projects, automation_list=automations, savings_list=savings,
                        invoice_list=invoices, request_list=requests,
                        has_password=bool(await db.users.find_one({"_id": cid, "password_hash": {"$exists": True, "$ne": ""}}, {"_id": 1})))


class TempPasswordIn(BaseModel):
    password: str = Field(default="", max_length=200)


@router.post("/clients/{cid}/password")
async def set_temp_password(cid: str, body: TempPasswordIn):
    await get_client(cid)
    pw = body.password or secrets.token_urlsafe(9)
    if len(pw) < 8:
        raise HTTPException(422, "Use at least 8 characters")
    await db.users.update_one({"_id": cid}, {"$set": {"password_hash": hash_password(pw)}, "$addToSet": {"providers": "password"}, "$inc": {"token_version": 1}})
    return {"ok": True, "password": pw}


def add_client_crud(path: str, model_in: Type[BaseModel], model: Type):
    Patch = partial(model_in)

    async def create(cid: str, body: model_in):
        await get_client(cid)
        now = now_iso()
        item = model(**body.model_dump(), client_id=cid, created_at=now, updated_at=now)
        res = await db[path].insert_one(item.to_mongo())
        item.id = str(res.inserted_id)
        return item

    async def update(cid: str, item_id: str, body: Patch):
        q = {"_id": oid_or_404(item_id), "client_id": cid}
        cur = await db[path].find_one(q)
        if not cur:
            raise HTTPException(404, "Not found")
        data = merge_validate(model_in, cur, body)
        data["updated_at"] = now_iso()
        await db[path].update_one(q, {"$set": data})
        return model.from_mongo(await db[path].find_one(q))

    async def delete(cid: str, item_id: str):
        res = await db[path].delete_one({"_id": oid_or_404(item_id), "client_id": cid})
        if not res.deleted_count:
            raise HTTPException(404, "Not found")
        return {"ok": True}

    base = f"/clients/{{cid}}/{path}"
    router.add_api_route(base, create, methods=["POST"], response_model=model, response_model_by_alias=False, status_code=201, name=f"admin_create_{path}")
    router.add_api_route(f"{base}/{{item_id}}", update, methods=["PATCH"], response_model=model, response_model_by_alias=False, name=f"admin_update_{path}")
    router.add_api_route(f"{base}/{{item_id}}", delete, methods=["DELETE"], name=f"admin_delete_{path}")


add_client_crud("projects", ProjectIn, Project)
add_client_crud("automations", AutomationIn, Automation)
add_client_crud("savings", SavingsIn, SavingsEntry)
add_client_crud("invoices", InvoiceIn, Invoice)


# ---------- requests ----------
@router.get("/requests", response_model=List[AutomationRequest], response_model_by_alias=False)
async def list_requests(status: Optional[str] = None):
    q = {"status": status} if status else {}
    return [AutomationRequest.from_mongo(d) for d in await db.requests.find(q).sort("created_at", -1).to_list(1000)]


@router.patch("/requests/{rid}", response_model=AutomationRequest, response_model_by_alias=False)
async def update_request(rid: str, body: RequestStatusIn):
    q = {"_id": oid_or_404(rid)}
    res = await db.requests.update_one(q, {"$set": {"status": body.status, "updated_at": now_iso()}})
    if not res.matched_count:
        raise HTTPException(404, "Request not found")
    return AutomationRequest.from_mongo(await db.requests.find_one(q))


# ---------- catalog ----------
CatalogPatch = partial(CatalogIn)


@router.get("/catalog", response_model=List[CatalogItem], response_model_by_alias=False)
async def admin_catalog():
    return [CatalogItem.from_mongo(d) for d in await db.catalog.find().sort([("sort", 1), ("name", 1)]).to_list(500)]


@router.post("/catalog", response_model=CatalogItem, response_model_by_alias=False, status_code=201)
async def create_catalog(body: CatalogIn):
    now = now_iso()
    item = CatalogItem(**(body.model_dump() | {"slug": body.slug or slugify(body.name)}), created_at=now, updated_at=now)
    try:
        res = await db.catalog.insert_one(item.to_mongo())
    except DuplicateKeyError:
        raise HTTPException(409, "An automation with this slug already exists")
    item.id = str(res.inserted_id)
    return item


@router.patch("/catalog/{item_id}", response_model=CatalogItem, response_model_by_alias=False)
async def update_catalog(item_id: str, body: CatalogPatch):
    q = {"_id": oid_or_404(item_id)}
    cur = await db.catalog.find_one(q)
    if not cur:
        raise HTTPException(404, "Automation not found")
    data = merge_validate(CatalogIn, cur, body)
    data["slug"] = data["slug"] or cur["slug"]
    data["updated_at"] = now_iso()
    try:
        await db.catalog.update_one(q, {"$set": data})
    except DuplicateKeyError:
        raise HTTPException(409, "An automation with this slug already exists")
    return CatalogItem.from_mongo(await db.catalog.find_one(q))


@router.delete("/catalog/{item_id}")
async def delete_catalog(item_id: str):
    res = await db.catalog.delete_one({"_id": oid_or_404(item_id)})
    if not res.deleted_count:
        raise HTTPException(404, "Automation not found")
    return {"ok": True}


# ---------- messages ----------
class Thread(BaseModel):
    client_id: str
    client_name: str
    client_company: str
    last_body: str
    last_sender: str
    last_at: str
    unread: int


@router.get("/messages", response_model=List[Thread])
async def inbox():
    pipeline = [
        {"$sort": {"created_at": 1}},
        {"$group": {"_id": "$client_id", "last_body": {"$last": "$body"}, "last_sender": {"$last": "$sender"},
                    "last_at": {"$last": "$created_at"},
                    "unread": {"$sum": {"$cond": [{"$and": [{"$eq": ["$sender", "client"]}, {"$eq": ["$read_by_admin", False]}]}, 1, 0]}}}},
        {"$sort": {"last_at": -1}},
    ]
    groups = await db.messages.aggregate(pipeline).to_list(1000)
    users = {u["_id"]: u for u in await db.users.find({"_id": {"$in": [g["_id"] for g in groups]}}).to_list(1000)}
    groups = [g for g in groups if g["_id"] in users]
    return [Thread(client_id=g["_id"], client_name=users.get(g["_id"], {}).get("name", ""),
                   client_company=users.get(g["_id"], {}).get("company", ""), last_body=g["last_body"],
                   last_sender=g["last_sender"], last_at=g["last_at"], unread=g["unread"]) for g in groups]


@router.get("/clients/{cid}/messages", response_model=List[Message], response_model_by_alias=False)
async def thread(cid: str):
    await get_client(cid)
    docs = await db.messages.find({"client_id": cid}).sort("created_at", 1).to_list(2000)
    await db.messages.update_many({"client_id": cid, "sender": "client", "read_by_admin": False}, {"$set": {"read_by_admin": True}})
    return [Message.from_mongo(d) for d in docs]


@router.post("/clients/{cid}/messages", response_model=Message, response_model_by_alias=False, status_code=201)
async def reply(cid: str, body: MessageIn, admin: User = Depends(require_admin)):
    await get_client(cid)
    text = body.body.strip()
    if not text:
        raise HTTPException(422, "Write a message first")
    msg = Message(client_id=cid, sender="admin", sender_name=(admin.name or "Fieldwork team"), body=text,
                  read_by_admin=True, created_at=now_iso())
    res = await db.messages.insert_one(msg.to_mongo())
    msg.id = str(res.inserted_id)
    return msg
