import asyncio
from collections import OrderedDict
from typing import List, Optional, Type

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from core import db, now_iso, oid_or_404, dsum
from auth import require_client
from tool_catalog import BUILT, tool_active
from models import (User, Project, Automation, SavingsEntry, Invoice, Message, MessageIn, CatalogItem,
                    AutomationRequest, RequestIn, MonthPoint, Totals, AuditSummary)

router = APIRouter(prefix="/api/portal", tags=["portal"])
public = APIRouter(prefix="/api", tags=["catalog"])


def totals_and_months(entries: List[SavingsEntry]):
    months = OrderedDict()
    for e in sorted(entries, key=lambda x: x.month):
        months.setdefault(e.month, []).append(e)
    series = [MonthPoint(month=m, hours=dsum(x.hours for x in es), dollars=dsum(x.dollars for x in es)) for m, es in months.items()]
    totals = Totals(hours=dsum(e.hours for e in entries), dollars=dsum(e.dollars for e in entries), entries=len(entries))
    return totals, series


async def owned(coll: str, model: Type, client_id: str, sort=("created_at", -1)):
    docs = await db[coll].find({"client_id": client_id}).sort(*sort).to_list(1000)
    return [model.from_mongo(d) for d in docs]


async def owned_one(coll: str, model: Type, client_id: str, rid: str):
    doc = await db[coll].find_one({"_id": oid_or_404(rid), "client_id": client_id})
    if not doc:
        raise HTTPException(404, "Not found")
    return model.from_mongo(doc)


async def audits_for_email(email: str) -> List[AuditSummary]:
    leads = await db.leads.find({"email": email, "source": "audit", "report_id": {"$ne": None}}, {"report_id": 1}).to_list(200)
    ids = list({lead["report_id"] for lead in leads if lead.get("report_id")})
    if not ids:
        return []
    docs = await db.reports.find({"_id": {"$in": ids}}, {"created_at": 1, "company_name": 1, "headline": 1, "model_label": 1, "totals": 1}) \
        .sort("created_at", -1).to_list(200)
    return [AuditSummary(id=d["_id"], created_at=d["created_at"], company_name=d.get("company_name", ""), headline=d.get("headline", ""),
                         model_label=d.get("model_label", ""), hours_week=d["totals"]["hours_week"], annual_usd=d["totals"]["annual_usd"]) for d in docs]


class PortalSummary(BaseModel):
    user: User
    projects: List[Project]
    automations: List[Automation]
    totals: Totals
    monthly: List[MonthPoint]
    invoices: List[Invoice]
    requests: List[AutomationRequest]
    audits: List[AuditSummary]
    unread_messages: int
    tools_on: int = 0


@router.get("/summary", response_model=PortalSummary, response_model_by_alias=False)
async def summary(user: User = Depends(require_client)):
    cid = user.id
    projects, automations, savings, invoices, requests, audits, unread = await asyncio.gather(
        owned("projects", Project, cid), owned("automations", Automation, cid), owned("savings", SavingsEntry, cid),
        owned("invoices", Invoice, cid, ("date", -1)), owned("requests", AutomationRequest, cid), audits_for_email(user.email),
        db.messages.count_documents({"client_id": cid, "sender": "admin", "read_by_client": False}),
    )
    totals, monthly = totals_and_months(savings)
    doc = await db.users.find_one({"_id": cid})
    return PortalSummary(user=user, projects=projects, automations=automations, totals=totals, monthly=monthly,
                         invoices=invoices, requests=requests, audits=audits, unread_messages=unread,
                         tools_on=sum(1 for t in BUILT if tool_active(doc, t["slug"])))


def add_owned_routes(path: str, coll: str, model: Type, sort=("created_at", -1)):
    async def list_items(user: User = Depends(require_client)):
        return await owned(coll, model, user.id, sort)

    async def get_item(item_id: str, user: User = Depends(require_client)):
        return await owned_one(coll, model, user.id, item_id)

    router.add_api_route(f"/{path}", list_items, methods=["GET"], response_model=List[model], response_model_by_alias=False,
                         name=f"portal_list_{path}")
    router.add_api_route(f"/{path}/{{item_id}}", get_item, methods=["GET"], response_model=model, response_model_by_alias=False,
                         name=f"portal_get_{path}")


add_owned_routes("projects", "projects", Project)
add_owned_routes("automations", "automations", Automation)
add_owned_routes("savings", "savings", SavingsEntry, ("month", 1))
add_owned_routes("invoices", "invoices", Invoice, ("date", -1))
add_owned_routes("requests", "requests", AutomationRequest)


@router.get("/audits", response_model=List[AuditSummary])
async def my_audits(user: User = Depends(require_client)):
    return await audits_for_email(user.email)


@router.get("/messages", response_model=List[Message], response_model_by_alias=False)
async def my_messages(user: User = Depends(require_client)):
    docs = await db.messages.find({"client_id": user.id}).sort("created_at", 1).to_list(2000)
    await db.messages.update_many({"client_id": user.id, "sender": "admin", "read_by_client": False}, {"$set": {"read_by_client": True}})
    return [Message.from_mongo(d) for d in docs]


@router.get("/messages/{item_id}", response_model=Message, response_model_by_alias=False)
async def my_message(item_id: str, user: User = Depends(require_client)):
    return await owned_one("messages", Message, user.id, item_id)


@router.post("/messages", response_model=Message, response_model_by_alias=False, status_code=201)
async def send_message(body: MessageIn, user: User = Depends(require_client)):
    msg = Message(client_id=user.id, sender="client", sender_name=user.name or user.email, body=body.body.strip(),
                  read_by_client=True, created_at=now_iso())
    if not msg.body:
        raise HTTPException(422, "Write a message first")
    res = await db.messages.insert_one(msg.to_mongo())
    msg.id = str(res.inserted_id)
    return msg


@router.post("/requests", response_model=AutomationRequest, response_model_by_alias=False, status_code=201)
async def create_request(body: RequestIn, user: User = Depends(require_client)):
    item = CatalogItem.from_mongo(await db.catalog.find_one({"_id": oid_or_404(body.catalog_id, "Automation not found"), "hidden": False}))
    if not item:
        raise HTTPException(404, "Automation not found")
    now = now_iso()
    req = AutomationRequest(client_id=user.id, client_name=user.name, client_company=user.company, catalog_id=item.id,
                            catalog_slug=item.slug, catalog_name=item.name, note=body.note.strip(), status="Requested",
                            created_at=now, updated_at=now)
    res = await db.requests.insert_one(req.to_mongo())
    req.id = str(res.inserted_id)
    return req


class ProfileIn(BaseModel):
    name: Optional[str] = Field(default=None, max_length=120)
    company: Optional[str] = Field(default=None, max_length=160)


@router.patch("/profile", response_model=User, response_model_by_alias=False)
async def update_profile(body: ProfileIn, user: User = Depends(require_client)):
    upd = {k: v.strip() for k, v in body.model_dump(exclude_none=True).items()}
    if upd:
        await db.users.update_one({"_id": user.id}, {"$set": upd})
    return User.from_mongo(await db.users.find_one({"_id": user.id}))


@public.get("/catalog", response_model=List[CatalogItem], response_model_by_alias=False)
async def public_catalog():
    docs = await db.catalog.find({"hidden": False}).sort([("sort", 1), ("name", 1)]).to_list(500)
    return [CatalogItem.from_mongo(d) for d in docs]


@public.get("/catalog/{slug}", response_model=CatalogItem, response_model_by_alias=False)
async def public_catalog_item(slug: str):
    item = CatalogItem.from_mongo(await db.catalog.find_one({"slug": slug, "hidden": False}))
    if not item:
        raise HTTPException(404, "Automation not found")
    return item
