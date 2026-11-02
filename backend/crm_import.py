"""CRM Data Entry: CSV import with a downloadable template, mapping preview, validation and duplicate handling.
Only creates new records; existing records only get empty fields filled when the client turns that on."""
import asyncio
import csv
import io
import re
import uuid
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field

from billing import record_usage, tool_usage
from core import db, now_iso, EMAIL_RE
from crm import FIELDS, STAGES, crm_client, push
from tool_catalog import in_trial, TRIAL_CAPS

router = APIRouter(prefix="/api/portal/crm/import", tags=["crm"])
SLUG = "crm-data-entry"
MAX_BYTES, MAX_ROWS = 2 * 1024 * 1024, 1000
PUSH_GAP = 0.25
LABELS = {"first_name": "First name", "last_name": "Last name", "email": "Email", "phone": "Phone", "job_title": "Job title", "company": "Company",
          "website": "Website", "deal_name": "Deal name", "deal_value": "Deal value", "deal_stage": "Deal stage", "next_step": "Next step",
          "next_step_due": "Next step due", "notes": "Notes", "full_name": "Full name (split into first and last)"}
EXAMPLE_NOTE = "EXAMPLE ROW: delete this row before importing"
EXAMPLE = {"first_name": "Jane", "last_name": "Example", "email": "jane@example.com", "phone": "(512) 555-0142", "job_title": "Office manager",
           "company": "Example Dental", "website": "https://example.com", "deal_name": "Annual service plan", "deal_value": "2400",
           "deal_stage": "Qualified", "next_step": "Send the proposal", "next_step_due": "2026-12-01", "notes": EXAMPLE_NOTE}
ALIASES = {
    "first_name": ["first_name", "first name", "firstname", "given name", "fname", "first"],
    "last_name": ["last_name", "last name", "lastname", "surname", "family name", "lname", "last"],
    "full_name": ["name", "full name", "full_name", "contact name", "contact"],
    "email": ["email", "e-mail", "email address", "e-mail address", "mail", "work email"],
    "phone": ["phone", "phone number", "mobile", "cell", "telephone", "tel", "work phone"],
    "job_title": ["job_title", "job title", "title", "position", "role"],
    "company": ["company", "company name", "organization", "organisation", "account", "business", "account name"],
    "website": ["website", "web site", "url", "web", "site", "domain"],
    "deal_name": ["deal_name", "deal name", "deal", "opportunity", "opportunity name"],
    "deal_value": ["deal_value", "deal value", "value", "amount", "deal amount"],
    "deal_stage": ["deal_stage", "deal stage", "stage", "pipeline stage"],
    "next_step": ["next_step", "next step", "next action", "follow up", "follow-up"],
    "next_step_due": ["next_step_due", "next step due", "due date", "due", "follow up date", "follow-up date"],
    "notes": ["notes", "note", "comments", "comment", "description"],
}


@router.get("/template.csv")
async def template(doc: dict = Depends(crm_client)):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(FIELDS)
    w.writerow([EXAMPLE[k] for k in FIELDS])
    return Response(content="\ufeff" + buf.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="fieldwork-crm-import-template.csv"'})


class ImportIn(BaseModel):
    csv: str = Field(min_length=1, max_length=8_000_000)
    mapping: Optional[dict] = None
    update_existing: bool = False
    send_to_crm: bool = False


def parse(text: str) -> tuple:
    """UTF-8 with or without BOM, comma or semicolon, quoted fields, blank rows ignored."""
    if len(text.encode("utf-8")) > MAX_BYTES:
        raise HTTPException(413, "That file is over 2 MB. Split it into smaller files and import them one at a time.")
    if text.startswith("PK\x03\x04") or "\x00" in text[:2000]:
        raise HTTPException(422, "That file isn't a CSV. In Excel use File, Save As, CSV UTF-8. In Google Sheets use File, Download, CSV.")
    text = text.lstrip("\ufeff")
    head = text.split("\n", 1)[0]
    delim = ";" if head.count(";") > head.count(",") else ","
    rd = csv.reader(io.StringIO(text), delimiter=delim)
    rows = [r for r in rd if any(c.strip() for c in r)]
    if not rows:
        raise HTTPException(422, "We couldn't find a header row in that CSV.")
    cols, n = [], {}
    for c in (c.strip() for c in rows[0]):
        n[c] = n.get(c, 0) + 1
        cols.append(c if n[c] == 1 else f"{c} ({n[c]})")
    body = rows[1:]
    if len(body) > MAX_ROWS:
        raise HTTPException(422, f"That file has {len(body):,} rows. The limit is 1,000 rows per import, so split it into smaller files.")
    return cols, [dict(zip(cols, r + [""] * (len(cols) - len(r)))) for r in body]


def guess(cols: list) -> dict:
    out, used = {}, set()
    for c in cols:
        k = c.strip().lower().replace("_", " ")
        for field, al in ALIASES.items():
            if field not in used and k in {a.replace("_", " ") for a in al}:
                out[c] = field
                used.add(field)
                break
    return out


def _date(v: str) -> Optional[str]:
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%m/%d/%y", "%b %d %Y", "%B %d %Y", "%b %d, %Y", "%B %d, %Y"):
        try:
            return datetime.strptime(v.strip(), fmt).date().isoformat()
        except ValueError:
            continue
    return None


def clean_row(raw: dict, mapping: dict) -> tuple:
    """Returns (fields, reason). reason is None when the row is valid."""
    f = {k: "" for k in FIELDS}
    for col, field in mapping.items():
        v = (raw.get(col) or "").strip()
        if not field or not v:
            continue
        if field == "full_name":
            first, _, last = v.partition(" ")
            f["first_name"] = f["first_name"] or first
            f["last_name"] = f["last_name"] or last.strip()
        elif field in f:
            f[field] = v
    f = {k: (v[:2000] if k == "notes" else v[:300]) for k, v in f.items()}
    f["email"] = f["email"].lower()
    if f["notes"].startswith("EXAMPLE ROW") or (f["email"] == EXAMPLE["email"] and f["last_name"] == "Example"):
        return f, "example"
    if not f["email"] and not f["phone"]:
        return f, "Needs an email or a phone number"
    if f["email"] and not EMAIL_RE.match(f["email"]):
        return f, f"Email address isn't valid: {f['email']}"
    if f["deal_value"]:
        n = re.sub(r"[,$\s]|USD", "", f["deal_value"])
        try:
            f["deal_value"] = round(float(n), 2)
            assert 0 <= f["deal_value"] <= 1_000_000_000
        except (ValueError, AssertionError):
            return f, f"Deal value isn't a number: {f['deal_value']}"
    else:
        f["deal_value"] = None
    if f["deal_stage"]:
        st = next((s for s in STAGES if s.lower() == f["deal_stage"].lower()), None)
        if not st:
            return f, f"Deal stage must be one of: {', '.join(STAGES)}"
        f["deal_stage"] = st
    if f["next_step_due"]:
        d = _date(f["next_step_due"])
        if not d:
            return f, f"Next step due isn't a date (use YYYY-MM-DD): {f['next_step_due']}"
        f["next_step_due"] = d
    else:
        f["next_step_due"] = None
    return f, None


async def analyze(doc: dict, body: ImportIn) -> dict:
    cols, rows = parse(body.csv)
    mapping = {c: m for c, m in (body.mapping if body.mapping is not None else guess(cols)).items() if c in cols and (m in LABELS or not m)}
    taken = set()
    for c in cols:
        if mapping.get(c) in taken:
            mapping[c] = ""
        elif mapping.get(c):
            taken.add(mapping[c])
    cap_left = None
    if in_trial(doc, SLUG):
        cap_left = max(0, TRIAL_CAPS[SLUG]["records"] - await tool_usage(doc, SLUG))
    digits = lambda p: re.sub(r"\D", "", p or "")  # noqa: E731
    phones = {digits(r["phone"]): r["_id"] async for r in db.crm_records.find(
        {"client_id": doc["_id"], "email": {"$in": ["", None]}, "phone": {"$nin": ["", None]}}, {"phone": 1})}
    seen, out = set(), []
    for i, raw in enumerate(rows, start=2):
        f, reason = clean_row(raw, mapping)
        name = " ".join(x for x in (f["first_name"], f["last_name"]) if x) or f["company"] or f["email"] or f["phone"]
        row = {"line": i, "name": name, "email": f["email"], "phone": f["phone"], "fields": f, "status": "Ready", "reason": ""}
        if reason == "example":
            row.update(status="Skipped", reason="Template example row")
        elif reason:
            row.update(status="Invalid", reason=reason)
        else:
            key = ("e", f["email"]) if f["email"] else ("p", digits(f["phone"]))
            if f["email"]:
                m = await db.crm_records.find_one({"client_id": doc["_id"], "email": f["email"]}, {"_id": 1})
            else:
                m = {"_id": phones[key[1]]} if key[1] in phones else None
            if key in seen:
                row.update(status="Skipped", reason="Same contact appears earlier in this file")
            elif m:
                row.update(status="Already exists", reason="Will fill empty fields only" if body.update_existing else "Skipped, already in your records", match_id=m["_id"])
            elif cap_left is not None and cap_left <= 0:
                row.update(status="Over trial limit", reason=f"Your trial includes {TRIAL_CAPS[SLUG]['records']} records")
            elif cap_left is not None:
                cap_left -= 1
            seen.add(key)
        out.append(row)
    count = lambda s: sum(1 for r in out if r["status"] == s)  # noqa: E731
    return {"columns": cols, "mapping": mapping, "fields": LABELS, "rows": out, "trial_left": cap_left,
            "summary": {"ready": count("Ready"), "existing": count("Already exists"), "invalid": count("Invalid"),
                        "skipped": count("Skipped"), "over_limit": count("Over trial limit")}}


def _view(a: dict) -> dict:
    return {**a, "rows": [{k: v for k, v in r.items() if k != "fields"} for r in a["rows"]]}


@router.post("/preview")
async def preview(body: ImportIn, doc: dict = Depends(crm_client)):
    a = await analyze(doc, body)
    a["crm_connected"] = bool(await db.crm_conn.find_one({"_id": doc["_id"]}, {"_id": 1}))
    return _view(a)


async def push_all(conn: dict, ids: list):
    """Background push, one record at a time with a short pause to stay inside HubSpot and Pipedrive rate limits."""
    for rid in ids:
        r = await db.crm_records.find_one({"_id": rid})
        try:
            if r:
                await push(conn, r)
        except Exception as e:  # one bad record must not stop the rest
            await db.crm_records.update_one({"_id": rid}, {"$set": {"sync": {"status": "Failed", "provider": conn.get("provider"), "at": now_iso(), "error": f"Couldn't send: {type(e).__name__}"}}})
        await asyncio.sleep(PUSH_GAP)


@router.post("")
async def run_import(body: ImportIn, doc: dict = Depends(crm_client)):
    a = await analyze(doc, body)
    conn = await db.crm_conn.find_one({"_id": doc["_id"]}) if body.send_to_crm else None
    has_conn = bool(conn) or bool(await db.crm_conn.find_one({"_id": doc["_id"]}, {"_id": 1}))
    imported, updated, ids, now = 0, 0, [], now_iso()
    for r in a["rows"]:
        f = r["fields"]
        if r["status"] == "Ready":
            sync = {"status": "Queued", "provider": conn["provider"], "at": now, "error": ""} if conn else \
                {"status": "Not sent", "at": now, "error": "Imported without sending to your CRM"} if has_conn else None
            rec = {"_id": uuid.uuid4().hex, "client_id": doc["_id"], **f, "source": "CSV import", "created_at": now, **({"sync": sync} if sync else {})}
            await db.crm_records.insert_one(rec)
            await record_usage(doc, SLUG)
            imported += 1
            ids.append(rec["_id"])
            r.update(status="Imported", reason="", id=rec["_id"])
        elif r["status"] == "Already exists" and body.update_existing:
            cur = await db.crm_records.find_one({"_id": r["match_id"], "client_id": doc["_id"]})
            fill = {k: v for k, v in f.items() if v not in ("", None) and cur.get(k) in ("", None)}
            if fill:
                await db.crm_records.update_one({"_id": cur["_id"], "client_id": doc["_id"]}, {"$set": {**fill, "updated_at": now}})
                updated += 1
                r.update(status="Updated", reason=f"Filled {len(fill)} empty field{'s' if len(fill) != 1 else ''}", id=cur["_id"])
            else:
                r.update(status="Skipped", reason="Already exists, nothing new to add")
        elif r["status"] == "Already exists":
            r.update(status="Skipped")
    if conn and ids:
        asyncio.create_task(push_all(conn, ids))
    sm = {"imported": imported, "updated": updated, "skipped": sum(1 for r in a["rows"] if r["status"] == "Skipped"),
          "invalid": a["summary"]["invalid"], "over_limit": a["summary"]["over_limit"], "sending_to_crm": len(ids) if conn else 0}
    return _view({**a, "summary": sm})
