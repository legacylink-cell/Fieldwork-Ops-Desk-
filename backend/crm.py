import csv
import io
import json
import logging
import re
import uuid
from datetime import datetime, timezone, date, timedelta
from typing import Optional, Literal, List

import httpx
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field

from billing import enforce_trial_cap, record_usage
from business import profile_of
from core import db, now_iso, EMAIL_RE
from stripe_bootstrap import _fernet
from tools import tool_client, llm, model_of

logger = logging.getLogger("fieldwork.crm")
router = APIRouter(prefix="/api/portal/crm", tags=["crm"])
crm_client = tool_client("crm-data-entry")

STAGES = ["New lead", "Qualified", "Proposal", "Negotiation", "Won", "Lost"]
HS_STAGE = {"New lead": "appointmentscheduled", "Qualified": "qualifiedtobuy", "Proposal": "presentationscheduled",
            "Negotiation": "contractsent", "Won": "closedwon", "Lost": "closedlost"}
FIELDS = ["first_name", "last_name", "email", "phone", "job_title", "company", "website", "deal_name", "deal_value", "deal_stage",
          "next_step", "next_step_due", "notes"]
HUBSPOT = "https://api.hubapi.com"
TIME_WORDS = re.compile(r"\b(mon|tue|wed|thu|fri|sat|sun)[a-z]*\b|\b(today|tomorrow|tonight|next week|this week|next month|end of (the )?(week|month))\b|"
                        r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?\s+\d{1,2}\b|\b\d{1,2}/\d{1,2}(/\d{2,4})?\b|\b\d{4}-\d{2}-\d{2}\b|"
                        r"\bin \d+ (days?|weeks?)\b", re.I)


# ---------- models ----------
class Fields(BaseModel):
    first_name: str = Field(default="", max_length=80)
    last_name: str = Field(default="", max_length=80)
    email: str = Field(default="", max_length=254)
    phone: str = Field(default="", max_length=60)
    job_title: str = Field(default="", max_length=120)
    company: str = Field(default="", max_length=160)
    website: str = Field(default="", max_length=300)
    deal_name: str = Field(default="", max_length=200)
    deal_value: Optional[float] = Field(default=None, ge=0, le=1_000_000_000)
    deal_stage: str = Field(default="", max_length=40)
    next_step: str = Field(default="", max_length=300)
    next_step_due: Optional[date] = None
    notes: str = Field(default="", max_length=2000)


class ExtractIn(BaseModel):
    text: str = Field(min_length=3, max_length=20000)


class SaveIn(Fields):
    mode: Optional[Literal["update", "new"]] = None
    match_id: Optional[str] = None


class ConnIn(BaseModel):
    provider: Literal["hubspot", "pipedrive"]
    token: str = Field(default="", max_length=500)
    domain: str = Field(default="", max_length=120)
    auto_sync: bool = True


class RecordOut(Fields):
    id: str
    sync: dict
    created_at: str
    updated_at: Optional[str] = None


# ---------- extraction: model output, then a deterministic check against the source text ----------
def _tokens(s: str) -> set:
    return {t for t in re.findall(r"[a-z0-9]+", s.lower())}


def _numbers(s: str) -> set:
    out = set()
    for m in re.finditer(r"\d[\d,]*(?:\.\d+)?\s*(k|m)?\b", s.lower()):
        raw = m.group(0).replace(",", "").strip()
        mult = 1000 if raw.endswith("k") else 1_000_000 if raw.endswith("m") else 1
        try:
            out.add(round(float(raw.rstrip("km").strip()) * mult, 2))
        except ValueError:
            pass
    return out


def grounded(f: dict, text: str) -> dict:
    """Drop any value that isn't literally in the text (emails, phones, URLs, amounts) or whose words aren't all in it (names)."""
    low = text.lower()
    toks = _tokens(text)
    digits = re.sub(r"\D", "", text)
    out = {k: "" for k in FIELDS}
    out["deal_value"] = None
    out["next_step_due"] = None
    e = (f.get("email") or "").strip().lower()
    if e and EMAIL_RE.match(e) and e in low:
        out["email"] = e
    p = (f.get("phone") or "").strip()
    pd = re.sub(r"\D", "", p)
    if p and len(pd) >= 7 and (p in text or pd in digits):
        out["phone"] = p
    w = (f.get("website") or "").strip()
    bare = re.sub(r"^https?://", "", w.lower()).removeprefix("www.").rstrip("/")
    if w and bare and bare in low:
        out["website"] = w
    for k in ("first_name", "last_name", "job_title", "company"):
        v = (f.get(k) or "").strip()
        if v and _tokens(v) and _tokens(v) <= toks:
            out[k] = v
    v = f.get("deal_value")
    try:
        v = None if v in (None, "") else round(float(str(v).replace(",", "").replace("$", "")), 2)
    except ValueError:
        v = None
    if v is not None and v in _numbers(text):
        out["deal_value"] = v
    for k in ("deal_name", "next_step", "notes"):
        out[k] = str(f.get(k) or "").strip()[:2000]
    if out["deal_value"] is None and not out["deal_name"]:
        out["deal_stage"] = ""
    else:
        out["deal_stage"] = f.get("deal_stage") if f.get("deal_stage") in STAGES else ("New lead" if out["deal_name"] else "")
    d = f.get("next_step_due")
    if d and out["next_step"] and TIME_WORDS.search(text):
        try:
            out["next_step_due"] = date.fromisoformat(str(d)[:10]).isoformat()
        except ValueError:
            pass
    return out


@router.post("/extract")
async def extract(body: ExtractIn, doc: dict = Depends(crm_client)):
    from zoneinfo import ZoneInfo
    today = datetime.now(ZoneInfo(profile_of(doc).timezone)).date()
    system = ("You extract CRM fields from a business email, note or call summary. Use only facts stated in the text. "
              "Use null for anything not stated. Never guess a last name, company, email, phone, website or amount. Reply with one JSON object only.")
    prompt = f"""Today is {today.strftime('%A')} {today.isoformat()}.
Text:
\"\"\"{body.text}\"\"\"

Return JSON with exactly these keys:
first_name, last_name, email, phone, job_title, company, website (copy exactly as written),
deal_name (short, e.g. "Monthly bookkeeping"), deal_value (number only, the amount as written, no currency symbol; null if no amount),
deal_stage (one of {STAGES} or null), next_step (short action, e.g. "Call Thursday"), next_step_due (YYYY-MM-DD resolved from the text, or null),
notes (one or two sentence summary of what the person wants)."""
    try:
        raw = await llm(model_of(doc), system, prompt)
        data = json.loads(raw[raw.find("{"): raw.rfind("}") + 1])
    except HTTPException:
        raise
    except Exception as e:
        logger.warning("CRM extract failed: %s", e)
        raise HTTPException(503, "We couldn't read that just now. Try again.")
    return grounded(data, body.text)


# ---------- records ----------
def rec_out(r: dict) -> RecordOut:
    return RecordOut(id=r["_id"], **{k: r.get(k) for k in FIELDS if r.get(k) is not None},
                     sync=r.get("sync") or {"status": "Not connected"}, created_at=r["created_at"], updated_at=r.get("updated_at"))


async def owned(rid: str, cid: str) -> dict:
    r = await db.crm_records.find_one({"_id": rid, "client_id": cid})
    if not r:
        raise HTTPException(404, "Record not found")
    return r


def _clean(f: Fields) -> dict:
    d = f.model_dump(include=set(FIELDS))
    d["email"] = (d["email"] or "").strip().lower()
    if d["email"] and not EMAIL_RE.match(d["email"]):
        raise HTTPException(422, "Enter a valid email address.")
    if d["deal_stage"] and d["deal_stage"] not in STAGES:
        raise HTTPException(422, "Choose a stage from the list.")
    d["next_step_due"] = d["next_step_due"].isoformat() if d["next_step_due"] else None
    if not any(d[k] for k in ("first_name", "last_name", "email", "company")):
        raise HTTPException(422, "Add at least a name, email or company.")
    return d


@router.get("/records", response_model=List[RecordOut])
async def list_records(q: str = "", has_deal: bool = False, due: bool = False, doc: dict = Depends(crm_client)):
    flt = {"client_id": doc["_id"]}
    if q.strip():
        rx = {"$regex": re.escape(q.strip()), "$options": "i"}
        flt["$or"] = [{k: rx} for k in ("first_name", "last_name", "email", "company", "deal_name", "notes")]
    if has_deal:
        flt["$and"] = [{"$or": [{"deal_name": {"$nin": ["", None]}}, {"deal_value": {"$ne": None}}]}]
    if due:
        from zoneinfo import ZoneInfo
        today = datetime.now(ZoneInfo(profile_of(doc).timezone)).date()
        flt["next_step_due"] = {"$ne": None, "$lte": (today + timedelta(days=7)).isoformat()}
    return [rec_out(r) for r in await db.crm_records.find(flt).sort("created_at", -1).to_list(2000)]


@router.get("/records.csv")
async def export_csv(doc: dict = Depends(crm_client)):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(FIELDS + ["sync_status", "created_at"])
    for r in await db.crm_records.find({"client_id": doc["_id"]}).sort("created_at", -1).to_list(10000):
        w.writerow([("" if r.get(k) is None else r.get(k)) for k in FIELDS] + [(r.get("sync") or {}).get("status", "Not connected"), r["created_at"]])
    return Response(content=buf.getvalue(), media_type="text/csv", headers={"Content-Disposition": 'attachment; filename="crm-records.csv"'})


@router.post("/records", response_model=RecordOut, status_code=201)
async def save_record(body: SaveIn, doc: dict = Depends(crm_client)):
    d = _clean(body)
    if d["email"] and body.mode is None:
        m = await db.crm_records.find_one({"client_id": doc["_id"], "email": d["email"]})
        if m:
            raise HTTPException(409, {"message": f"A contact with {d['email']} already exists.", "match_id": m["_id"],
                                      "match_name": " ".join(x for x in (m.get("first_name"), m.get("last_name")) if x) or m.get("company") or d["email"]})
    if body.mode == "update":
        m = await owned(body.match_id or "", doc["_id"])
        upd = {k: v for k, v in d.items() if v not in ("", None)}
        await db.crm_records.update_one({"_id": m["_id"]}, {"$set": {**upd, "updated_at": now_iso()}})
        r = await owned(m["_id"], doc["_id"])
    else:
        await enforce_trial_cap(doc, "crm-data-entry")
        r = {"_id": uuid.uuid4().hex, "client_id": doc["_id"], **d, "created_at": now_iso()}
        await db.crm_records.insert_one(r)
        await record_usage(doc, "crm-data-entry")
    return rec_out(await auto_sync(doc, r))


@router.put("/records/{rid}", response_model=RecordOut)
async def edit_record(rid: str, body: Fields, doc: dict = Depends(crm_client)):
    cur = await owned(rid, doc["_id"])
    d = _clean(body)
    if d["email"] and d["email"] != cur.get("email") and await db.crm_records.find_one({"client_id": doc["_id"], "email": d["email"], "_id": {"$ne": rid}}):
        raise HTTPException(409, f"Another contact already uses {d['email']}.")
    await db.crm_records.update_one({"_id": rid}, {"$set": {**d, "updated_at": now_iso()}})
    r = await owned(rid, doc["_id"])
    if (cur.get("sync") or {}).get("status") in ("Synced", "Failed"):
        r = await auto_sync(doc, r)
    return rec_out(r)


@router.delete("/records/{rid}", status_code=204)
async def delete_record(rid: str, doc: dict = Depends(crm_client)):
    await owned(rid, doc["_id"])
    await db.crm_records.delete_one({"_id": rid})
    return Response(status_code=204)


@router.post("/records/{rid}/sync", response_model=RecordOut)
async def sync_record(rid: str, doc: dict = Depends(crm_client)):
    r = await owned(rid, doc["_id"])
    conn = await db.crm_conn.find_one({"_id": doc["_id"]})
    if not conn:
        raise HTTPException(422, "Connect HubSpot or Pipedrive first.")
    return rec_out(await push(conn, r))


# ---------- connection ----------
def mask(t: str) -> str:
    return f"{t[:4]}…{t[-4:]}" if len(t) > 10 else "…"


def conn_out(c: Optional[dict]) -> dict:
    if not c:
        return {"connected": False}
    return {"connected": True, "provider": c["provider"], "token": mask(_fernet().decrypt(c["token_enc"].encode()).decode()), "domain": c.get("domain", ""),
            "account": c.get("account", ""), "status": c.get("status", ""), "error": c.get("error", ""), "auto_sync": c.get("auto_sync", True)}


def token_of(c: dict) -> str:
    return _fernet().decrypt(c["token_enc"].encode()).decode()


@router.get("/connection")
async def get_conn(doc: dict = Depends(crm_client)):
    return conn_out(await db.crm_conn.find_one({"_id": doc["_id"]}))


@router.put("/connection")
async def put_conn(body: ConnIn, doc: dict = Depends(crm_client)):
    cur = await db.crm_conn.find_one({"_id": doc["_id"]})
    token = body.token.strip()
    if not token:
        if not cur or cur["provider"] != body.provider:
            raise HTTPException(422, "Paste your access token.")
        token = token_of(cur)
    domain = re.sub(r"^https?://|\.pipedrive\.com.*$", "", body.domain.strip().lower()).strip("/")
    if body.provider == "pipedrive" and not re.match(r"^[a-z0-9-]{1,63}$", domain):
        raise HTTPException(422, "Enter your Pipedrive company domain, the part before .pipedrive.com")
    c = {"_id": doc["_id"], "provider": body.provider, "token_enc": _fernet().encrypt(token.encode()).decode(), "domain": domain,
         "auto_sync": body.auto_sync, "updated_at": now_iso()}
    ok, info = await test_conn(c)
    c |= {"status": "ok" if ok else "error", "account": info if ok else "", "error": "" if ok else info}
    await db.crm_conn.replace_one({"_id": doc["_id"]}, c, upsert=True)
    return {**conn_out(c), "message": f"Connected to {info}" if ok else info}


@router.post("/connection/test")
async def test_saved(doc: dict = Depends(crm_client)):
    c = await db.crm_conn.find_one({"_id": doc["_id"]})
    if not c:
        raise HTTPException(422, "Connect HubSpot or Pipedrive first.")
    ok, info = await test_conn(c)
    await db.crm_conn.update_one({"_id": doc["_id"]}, {"$set": {"status": "ok" if ok else "error", "account": info if ok else c.get("account", ""), "error": "" if ok else info}})
    return {**conn_out(await db.crm_conn.find_one({"_id": doc["_id"]})), "message": f"Connected to {info}" if ok else info}


@router.delete("/connection")
async def del_conn(doc: dict = Depends(crm_client)):
    await db.crm_conn.delete_one({"_id": doc["_id"]})
    return {"connected": False}


# ---------- CRM HTTP ----------
class CrmError(Exception):
    pass


def _err(r: httpx.Response) -> str:
    try:
        j = r.json()
        msg = j.get("message") or j.get("error") or j.get("error_info") or r.text[:200]
    except Exception:
        msg = r.text[:200] or r.reason_phrase
    return f"{r.status_code}: {msg}"


async def _call(hc: httpx.AsyncClient, method: str, url: str, **kw) -> dict:
    r = await hc.request(method, url, **kw)
    if r.status_code >= 400:
        raise CrmError(_err(r))
    return r.json() if r.content else {}


def _client(c: dict) -> httpx.AsyncClient:
    if c["provider"] == "hubspot":
        return httpx.AsyncClient(base_url=HUBSPOT, timeout=20, headers={"Authorization": f"Bearer {token_of(c)}", "Content-Type": "application/json"})
    return httpx.AsyncClient(base_url=f"https://{c['domain']}.pipedrive.com/api/v1", timeout=20, params={"api_token": token_of(c)})


async def test_conn(c: dict) -> tuple:
    try:
        async with _client(c) as hc:
            if c["provider"] == "hubspot":
                j = await _call(hc, "GET", "/account-info/v3/details")
                return True, f"HubSpot account {j.get('portalId')}" + (f" ({j['uiDomain']})" if j.get("uiDomain") else "")
            j = (await _call(hc, "GET", "/users/me")).get("data") or {}
            return True, f"Pipedrive: {j.get('company_name') or c['domain']}"
    except CrmError as e:
        return False, f"{'HubSpot' if c['provider'] == 'hubspot' else 'Pipedrive'} said {e}"
    except httpx.HTTPError as e:
        return False, f"Couldn't reach {'HubSpot' if c['provider'] == 'hubspot' else 'Pipedrive'}: {e.__class__.__name__}"


async def hubspot_sync(hc, r: dict, portal: str) -> dict:
    ids = {}
    props = {k2: r.get(k1) for k1, k2 in (("email", "email"), ("first_name", "firstname"), ("last_name", "lastname"), ("phone", "phone"),
                                          ("job_title", "jobtitle"), ("company", "company"), ("website", "website")) if r.get(k1)}
    cid = None
    if r.get("email"):
        s = await _call(hc, "POST", "/crm/v3/objects/contacts/search", json={"filterGroups": [{"filters": [{"propertyName": "email", "operator": "EQ", "value": r["email"]}]}], "limit": 1})
        if s.get("results"):
            cid = s["results"][0]["id"]
            await _call(hc, "PATCH", f"/crm/v3/objects/contacts/{cid}", json={"properties": props})
    if not cid:
        cid = (await _call(hc, "POST", "/crm/v3/objects/contacts", json={"properties": props}))["id"]
    ids["contact"] = cid
    if r.get("company"):
        s = await _call(hc, "POST", "/crm/v3/objects/companies/search", json={"filterGroups": [{"filters": [{"propertyName": "name", "operator": "EQ", "value": r["company"]}]}], "limit": 1})
        if s.get("results"):
            co = s["results"][0]["id"]
        else:
            cp = {"name": r["company"]}
            if r.get("website"):
                cp["domain"] = re.sub(r"^https?://|^www\.|/.*$", "", r["website"].lower())
            co = (await _call(hc, "POST", "/crm/v3/objects/companies", json={"properties": cp}))["id"]
        await _call(hc, "PUT", f"/crm/v4/objects/contacts/{cid}/associations/default/companies/{co}")
        ids["company"] = co
    if r.get("deal_name") or r.get("deal_value") is not None:
        dp = {"dealname": r.get("deal_name") or f"{r.get('company') or r.get('first_name') or 'New'} deal", "pipeline": "default",
              "dealstage": HS_STAGE.get(r.get("deal_stage") or "New lead", "appointmentscheduled")}
        if r.get("deal_value") is not None:
            dp["amount"] = str(r["deal_value"])
        assoc = [{"to": {"id": cid}, "types": [{"associationCategory": "HUBSPOT_DEFINED", "associationTypeId": 3}]}]
        if ids.get("company"):
            assoc.append({"to": {"id": ids["company"]}, "types": [{"associationCategory": "HUBSPOT_DEFINED", "associationTypeId": 5}]})
        ids["deal"] = (await _call(hc, "POST", "/crm/v3/objects/deals", json={"properties": dp, "associations": assoc}))["id"]
    if r.get("next_step"):
        due = r.get("next_step_due") or datetime.now(timezone.utc).date().isoformat()
        tp = {"hs_task_subject": r["next_step"], "hs_task_body": r.get("notes") or "", "hs_task_status": "NOT_STARTED", "hs_task_type": "TODO",
              "hs_timestamp": f"{due}T15:00:00Z"}
        ids["task"] = (await _call(hc, "POST", "/crm/v3/objects/tasks", json={"properties": tp, "associations": [
            {"to": {"id": cid}, "types": [{"associationCategory": "HUBSPOT_DEFINED", "associationTypeId": 204}]}]}))["id"]
    return {"ids": ids, "url": f"https://app.hubspot.com/contacts/{portal}/record/0-1/{cid}"}


async def pipedrive_sync(hc, r: dict, domain: str) -> dict:
    ids = {}
    org = None
    if r.get("company"):
        s = (await _call(hc, "GET", "/organizations/search", params={"term": r["company"], "exact_match": "true", "limit": 1})).get("data") or {}
        items = s.get("items") or []
        org = items[0]["item"]["id"] if items else (await _call(hc, "POST", "/organizations", json={"name": r["company"]}))["data"]["id"]
        ids["organization"] = org
    name = " ".join(x for x in (r.get("first_name"), r.get("last_name")) if x) or r.get("email") or r.get("company")
    person = {"name": name}
    if r.get("email"):
        person["email"] = [{"value": r["email"], "primary": True, "label": "work"}]
    if r.get("phone"):
        person["phone"] = [{"value": r["phone"], "primary": True, "label": "work"}]
    if org:
        person["org_id"] = org
    pid = None
    if r.get("email"):
        s = (await _call(hc, "GET", "/persons/search", params={"term": r["email"], "fields": "email", "exact_match": "true", "limit": 1})).get("data") or {}
        items = s.get("items") or []
        if items:
            pid = items[0]["item"]["id"]
            await _call(hc, "PUT", f"/persons/{pid}", json=person)
    if not pid:
        pid = (await _call(hc, "POST", "/persons", json=person))["data"]["id"]
    ids["person"] = pid
    if r.get("deal_name") or r.get("deal_value") is not None:
        dl = {"title": r.get("deal_name") or f"{r.get('company') or name} deal", "person_id": pid}
        if org:
            dl["org_id"] = org
        if r.get("deal_value") is not None:
            dl["value"] = r["deal_value"]
        if r.get("deal_stage") in ("Won", "Lost"):
            dl["status"] = r["deal_stage"].lower()
        ids["deal"] = (await _call(hc, "POST", "/deals", json=dl))["data"]["id"]
    if r.get("next_step"):
        act = {"subject": r["next_step"], "type": "call" if "call" in r["next_step"].lower() else "task", "person_id": pid,
               "due_date": r.get("next_step_due") or datetime.now(timezone.utc).date().isoformat(), "note": r.get("notes") or ""}
        if org:
            act["org_id"] = org
        if ids.get("deal"):
            act["deal_id"] = ids["deal"]
        ids["activity"] = (await _call(hc, "POST", "/activities", json=act))["data"]["id"]
    return {"ids": ids, "url": f"https://{domain}.pipedrive.com/person/{pid}"}


async def push(conn: dict, r: dict) -> dict:
    try:
        async with _client(conn) as hc:
            if conn["provider"] == "hubspot":
                portal = (conn.get("account") or "").split(" ")[2] if (conn.get("account") or "").startswith("HubSpot account ") else ""
                if not portal:
                    portal = str((await _call(hc, "GET", "/account-info/v3/details")).get("portalId", ""))
                res = await hubspot_sync(hc, r, portal)
            else:
                res = await pipedrive_sync(hc, r, conn["domain"])
        sync = {"status": "Synced", "provider": conn["provider"], "url": res["url"], "ids": res["ids"], "at": now_iso(), "error": ""}
    except (CrmError, httpx.HTTPError) as e:
        sync = {"status": "Failed", "provider": conn["provider"], "error": str(e) if isinstance(e, CrmError) else f"Couldn't reach the CRM ({e.__class__.__name__})", "at": now_iso()}
    except Exception as e:
        logger.exception("CRM sync crashed")
        sync = {"status": "Failed", "provider": conn["provider"], "error": f"Unexpected response from the CRM ({e.__class__.__name__})", "at": now_iso()}
    await db.crm_records.update_one({"_id": r["_id"]}, {"$set": {"sync": sync}})
    return {**r, "sync": sync}


async def auto_sync(doc: dict, r: dict) -> dict:
    conn = await db.crm_conn.find_one({"_id": doc["_id"]})
    if conn and conn.get("auto_sync", True):
        return await push(conn, await db.crm_records.find_one({"_id": r["_id"]}))
    return await db.crm_records.find_one({"_id": r["_id"]})


async def ensure_crm_indexes():
    await db.crm_records.create_index([("client_id", 1), ("email", 1)])
    await db.crm_records.create_index([("client_id", 1), ("created_at", -1)])
