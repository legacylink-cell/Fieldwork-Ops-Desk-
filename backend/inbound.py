"""Inbound mail: IMAP reader (Gmail, SSL 993) and the shared ingest pipeline (bounces, Gmail forwarding confirmations, triage routing)."""
import asyncio
import email
import email.policy
import imaplib
import logging
import re
from datetime import datetime, timedelta, timezone
from email.utils import parseaddr, getaddresses, parsedate_to_datetime
from typing import Optional

from pymongo.errors import DuplicateKeyError

from core import db, now_iso, env

logger = logging.getLogger("fieldwork.inbound")
MAX_TEXT = 2 * 1024 * 1024
UNMATCHED = "Fieldwork Triage/Unmatched"
TAG_RE = re.compile(r"support\+([a-z0-9-]{3,40})@", re.I)
ROUTE_RE = re.compile(r"(leads|drafts|reviews|chaser|followup|remind)\+([a-z0-9-]{3,40})@", re.I)
# Customer replies to our own outbound mail: each tool pauses or stops itself and forwards the reply to the client.
REPLY_ROUTES = {"chaser": ("invoices", "Chaser"), "followup": ("sequences", "Follow-up"), "remind": ("appointments", "Reminder")}
CONNECT_LABEL = "Fieldwork Connect/{}"


def find_route(msg) -> Optional[tuple]:
    for a in _addrs(msg, "Delivered-To", "X-Original-To", "X-Forwarded-To", "Envelope-To", "To", "Cc"):
        m = ROUTE_RE.search(a)
        if m:
            return m.group(1).lower(), m.group(2).lower()
    return None
POLL_SECONDS = 120


# ---------- parsing ----------
def _text_of(msg) -> tuple:
    plain, html, atts = None, None, []
    for part in msg.walk():
        if part.is_multipart():
            continue
        fn = part.get_filename()
        disp = (part.get("Content-Disposition") or "").lower()
        if fn or "attachment" in disp:
            atts.append(fn or "attachment")
            continue
        ct = part.get_content_type()
        try:
            payload = part.get_content()
        except Exception:
            payload = (part.get_payload(decode=True) or b"").decode("utf-8", "replace")
        if ct == "text/plain" and plain is None:
            plain = payload
        elif ct == "text/html" and html is None:
            html = payload
    if plain is None and html:
        t = re.sub(r"(?is)<(script|style).*?</\1>", "", html)
        t = re.sub(r"(?i)<br\s*/?>|</p>|</div>", "\n", t)
        plain = re.sub(r"<[^>]+>", "", t)
        import html as h
        plain = h.unescape(plain)
    return plain or "", atts


def clean_body(text: str) -> str:
    out = []
    lines = text.replace("\r\n", "\n").split("\n")
    for i, ln in enumerate(lines):
        s = ln.strip()
        if re.match(r"^On .{4,200}wrote:$", s) or re.match(r"^-{2,}\s*Original Message\s*-{2,}$", s, re.I) or \
                re.match(r"^-{5,}\s*Forwarded message", s, re.I) and i > 3 or \
                (re.match(r"^From:\s.+", s) and i > 0 and not lines[i - 1].strip() and any(x.strip().lower().startswith(("sent:", "date:")) for x in lines[i + 1:i + 3])):
            break
        if s.startswith(">"):
            continue
        out.append(ln.rstrip())
    body = re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip()
    return body[:20000]


def _addrs(msg, *headers) -> list:
    vals = []
    for h in headers:
        vals += [str(v) for v in (msg.get_all(h) or [])]
    return [a.lower() for _, a in getaddresses(vals) if a]


def find_tag(msg) -> Optional[str]:
    for a in _addrs(msg, "Delivered-To", "X-Original-To", "X-Forwarded-To", "Envelope-To", "To", "Cc"):
        m = TAG_RE.search(a)
        if m:
            return m.group(1).lower()
    return None


def is_auto(msg) -> bool:
    auto = (msg.get("Auto-Submitted") or "").lower()
    prec = (msg.get("Precedence") or "").lower()
    return (auto and auto != "no") or prec in ("bulk", "auto_reply", "junk", "list") or bool(msg.get("X-Autoreply")) or \
        bool(msg.get("X-Autorespond")) or (msg.get("X-Auto-Response-Suppress") or "").lower() in ("all", "oof")


def is_daemon(frm: str) -> bool:
    local = frm.split("@")[0]
    return local in ("mailer-daemon", "postmaster") or frm.startswith("mailer-daemon")


# ---------- bounces ----------
def parse_dsn(msg) -> Optional[dict]:
    if msg.get_content_type() != "multipart/report":
        return None
    rcpt, status, diag, orig = "", "", "", ""
    for part in msg.walk():
        ct = part.get_content_type()
        if ct == "message/delivery-status":
            raw = part.as_string() if not part.is_multipart() else "\n".join(p.as_string() for p in part.get_payload())
            m = re.search(r"Final-Recipient:\s*[^;]*;\s*(\S+)", raw, re.I) or re.search(r"Original-Recipient:\s*[^;]*;\s*(\S+)", raw, re.I)
            rcpt = rcpt or (m.group(1).strip("<>").lower() if m else "")
            m = re.search(r"Status:\s*([\d.]+)", raw, re.I)
            status = status or (m.group(1) if m else "")
            m = re.search(r"Diagnostic-Code:\s*[^;]*;\s*(.+(?:\n[ \t].+)*)", raw, re.I)
            diag = diag or (re.sub(r"\s+", " ", m.group(1)).strip()[:300] if m else "")
        elif ct in ("message/rfc822", "text/rfc822-headers", "message/rfc822-headers"):
            raw = part.as_string()
            m = re.search(r"^Message-ID:\s*<([^>]+)>", raw, re.I | re.M)
            orig = orig or (m.group(1) if m else "")
    if not rcpt:
        return None
    return {"recipient": rcpt, "status": status, "reason": diag or f"Delivery failed ({status or 'unknown'})", "message_id": orig}


async def handle_bounce(b: dict) -> dict:
    from sequences import stop_lead
    reason = f"Bounced: {b['reason']}"
    hit = []
    q = {"message_id": b["message_id"]} if b["message_id"] else None
    if q:
        from triage_thread import bounce_reply
        if await bounce_reply(b):
            hit.append("triage")
        s = await db.seq_sends.find_one(q)
        if s:
            await db.seq_sends.update_one({"_id": s["_id"]}, {"$set": {"status": "Bounced", "error": reason}})
            await stop_lead(s["lead_id"], "Bounced", reason)
            hit.append("follow-up")
        for coll, parent in (("inv_sends", "invoice_id"), ("appt_sends", "appt_id")):
            s = await db[coll].find_one(q)
            if s:
                await db[coll].update_one({"_id": s["_id"]}, {"$set": {"status": "Bounced", "error": reason}})
                await db[coll].update_many({parent: s[parent], "status": {"$in": ["Scheduled", "Waiting"]}}, {"$set": {"status": "Stopped", "error": reason}})
                if coll == "inv_sends":
                    await db.chase_invoices.update_one({"_id": s["invoice_id"], "status": "Open"}, {"$set": {
                        "status": "Paused", "pause_reason": "Email bounced, check the address", "bounce": reason, "updated_at": now_iso()}})
                hit.append(coll)
        for coll in ("quotes", "onboarding_sends", "ops_reports"):
            res = await db[coll].update_many(q, {"$set": {"bounced": reason}})
            if res.modified_count:
                hit.append(coll)
    if not hit:
        async for lead in db.seq_leads.find({"email": b["recipient"], "status": {"$in": ["Active", "Scheduled", "active"]}}):
            await stop_lead(lead["_id"], "Bounced", reason)
            hit.append("lead-by-address")
    await db.bounces.insert_one({**b, "matched": hit, "at": now_iso()})
    from events import note
    await note("bounce", matched=hit)
    return {"action": "bounce", "recipient": b["recipient"], "matched": hit}


# ---------- pipeline ----------
async def ingest(raw: bytes, source: str = "imap") -> dict:
    """Returns {action, label?}. action: ignored, bounce, forwarding_confirmation, unmatched, triaged, over_cap, duplicate."""
    from triage import process, label_of
    msg = email.message_from_bytes(raw, policy=email.policy.default)
    frm_name, frm = parseaddr(str(msg.get("From") or ""))
    frm = frm.lower()
    own = (env("EMAIL_FROM_ADDRESS") or "hello@fieldworkopsdesk.com").lower()
    mid = str(msg.get("Message-ID") or "").strip().strip("<>") or f"nomid-{abs(hash(raw[:4000]))}"
    if is_daemon(frm):
        b = parse_dsn(msg)
        return await handle_bounce(b) if b else {"action": "ignored", "reason": "mailer-daemon"}
    if msg.get_content_type() == "multipart/report":
        b = parse_dsn(msg)
        if b:
            return await handle_bounce(b)
    own_domain = own.split("@")[1]
    route = find_route(msg) if not TAG_RE.search(" ".join(_addrs(msg, "Delivered-To", "X-Original-To", "To"))) else None
    # Our own address never feeds triage (loop guard), but the owner may forward into drafts, reviews or leads: none of those send mail.
    ours = frm == own or (frm.endswith("@" + own_domain) and frm.split("@")[0].split("+")[0] in (own.split("@")[0], "support"))
    manual_forward = not msg.get("X-Fieldwork-Mail") and re.match(r"^\s*(fwd?|fw)\s*:", str(msg.get("Subject") or ""), re.I)
    if not route and ours and not manual_forward:
        return {"action": "ignored", "reason": "own address"}
    if route:
        from connect import ingest_email
        kind, ctag = route
        subject = str(msg.get("Subject") or "(no subject)")[:300]
        text, _ = _text_of(msg)
        if len(text.encode("utf-8", "ignore")) > MAX_TEXT:
            return {"action": "ignored", "reason": "too large"}
        if kind in REPLY_ROUTES:
            if is_auto(msg):
                return {"action": "ignored", "reason": "auto-reply"}
            import importlib
            mod, label = REPLY_ROUTES[kind]
            handle_reply = importlib.import_module(mod).handle_reply
            res = await handle_reply(ctag, {"message_id": mid, "from_name": frm_name[:160], "from_email": frm, "subject": subject, "body": clean_body(text)})
            return {**res, "route": kind, "label": CONNECT_LABEL.format(label)}
        res = await ingest_email(kind, ctag, {"message_id": mid, "from_name": frm_name[:160], "from_email": frm, "subject": subject,
                                              "body": clean_body(text) if kind != "reviews" else text[:20000], "to_self": own})
        if res["action"] == "unmatched":
            return await _unmatched(mid, frm, subject, kind, ctag, source, {"from_name": frm_name[:160], "from_email": frm,
                                    "body": clean_body(text) if kind != "reviews" else text[:20000]})
        return {**res, "route": kind, "label": CONNECT_LABEL.format(kind.capitalize())}
    tag = find_tag(msg)
    st = await db.triage_settings.find_one({"tag": tag}) if tag else None
    doc = await db.users.find_one({"_id": st["_id"]}) if st else None
    subject = str(msg.get("Subject") or "(no subject)")[:300]
    if frm in ("forwarding-noreply@google.com",) or "forwarding confirmation" in subject.lower():
        text, _ = _text_of(msg)
        code = re.search(r"(?:Confirmation code|#)\s*:?\s*(\d{6,12})", subject + "\n" + text)
        link = re.search(r"https://(?:mail-settings\.google\.com|mail\.google\.com|isolated\.mail\.google\.com)/\S+", text)
        if doc:
            await db.triage_settings.update_one({"_id": doc["_id"]}, {"$set": {"forwarding": {
                "code": code.group(1) if code else "", "link": (link.group(0).rstrip(").,>") if link else ""), "from": frm, "at": now_iso()}}})
            return {"action": "forwarding_confirmation", "client_id": doc["_id"], "label": label_of(doc)}
        if not tag:
            return {"action": "ignored", "reason": "system mail"}
        return await _unmatched(mid, frm, subject, "support", tag, source)
    if not tag:
        return {"action": "ignored", "reason": "no tag"}
    ooo = bool((msg.get("Auto-Submitted") or "").lower().startswith("auto-replied") or msg.get("X-Autoreply") or msg.get("X-Autorespond"))
    hints = {"auto": is_auto(msg), "bulk": bool(msg.get("List-Unsubscribe") or msg.get("List-Id")), "fieldwork": bool(msg.get("X-Fieldwork-Mail")),
             "report": msg.get_content_type() == "multipart/report", "ooo": ooo}
    text, atts = _text_of(msg)
    if len(text.encode("utf-8", "ignore")) > MAX_TEXT:
        return {"action": "ignored", "reason": "too large"}
    try:
        when = parsedate_to_datetime(str(msg.get("Date"))).astimezone(timezone.utc).isoformat()
    except Exception:
        when = now_iso()
    m = {"message_id": mid, "from_name": frm_name[:160], "from_email": frm, "subject": subject, "received_at": when,
         "body": clean_body(text), "attachments": atts[:20], "source": source,
         "references": re.sub(r"\s+", " ", str(msg.get("References") or "")).strip()[:4000],
         "in_reply_to": str(msg.get("In-Reply-To") or "").strip()[:1000]}
    res = await process(doc, m, hints) if doc else {"action": "unmatched"}
    if res["action"] == "unmatched":
        return await _unmatched(mid, frm, subject, "support", tag, source, {k: m[k] for k in ("from_name", "from_email", "body", "attachments", "received_at", "references")})
    return {**res, "route": "support", "client_id": doc["_id"], "label": label_of(doc)}


async def _unmatched(mid, frm, subject, route, tag, source, payload=None) -> dict:
    from unmatched import record
    await record(mid, frm, subject, route, tag, source, payload)
    return {"action": "unmatched", "route": "unmatched", "label": UNMATCHED}


# ---------- IMAP reader ----------
def imap_creds() -> tuple:
    return env("IMAP_USER") or env("SMTP_USER"), env("IMAP_PASSWORD") or env("SMTP_PASSWORD")


def imap_configured() -> bool:
    return bool(imap_creds()[0] and imap_creds()[1])


def _quote(label: str) -> str:
    return '"' + label.replace("\\", "\\\\").replace('"', '\\"') + '"'


SCAN_DAYS = 14
SCAN_MAX = 400
ADDR_HEADERS = "MESSAGE-ID TO CC DELIVERED-TO X-ORIGINAL-TO X-FORWARDED-TO ENVELOPE-TO"
FILED = ("triaged", "over_cap", "forwarding_confirmation", "unmatched", "duplicate", "lead", "drafted", "review", "thread_reply")
RETRYABLE = ("ignored", "unmatched")


def _routed(hdr: bytes) -> bool:
    blob = hdr.decode("utf-8", "ignore")
    return bool(TAG_RE.search(blob) or ROUTE_RE.search(blob))


class ImapReader:
    """Blocking imaplib calls, run in a worker thread. `conn_factory` lets tests inject a fake server.
    Scans recent mail by date instead of the read flag: opening a message in Gmail must not hide it from Fieldwork."""

    def __init__(self, conn_factory=None):
        self.conn_factory = conn_factory or (lambda: imaplib.IMAP4_SSL((env("IMAP_HOST") or "imap.gmail.com"), int(env("IMAP_PORT") or "993")))

    def connect(self):
        c = self.conn_factory()
        c.login(*imap_creds())
        return c

    @staticmethod
    def scan(c, box: str) -> list:
        """[(uid, message_id, unseen)] for recent mail that is unread or addressed to a plus-tag address."""
        typ, _ = c.select(box if box == "INBOX" else _quote(box))
        if typ != "OK":
            return []
        since = (datetime.now(timezone.utc) - timedelta(days=SCAN_DAYS)).strftime("%d-%b-%Y")
        typ, data = c.uid("SEARCH", None, "SINCE", since)
        uids = (data[0] or b"").split()[-SCAN_MAX:] if typ == "OK" else []
        if not uids:
            return []
        typ, d = c.uid("FETCH", b",".join(uids), f"(FLAGS BODY.PEEK[HEADER.FIELDS ({ADDR_HEADERS})])")
        out = []
        for part in d if typ == "OK" else []:
            if not isinstance(part, tuple):
                continue
            meta, hdr = part[0], part[1] or b""
            m = re.search(rb"UID (\d+)", meta)
            if not m:
                continue
            unseen = b"\\Seen" not in (re.search(rb"FLAGS \(([^)]*)\)", meta) or [b"", b""])[1]
            if not (unseen or _routed(hdr)):
                continue
            mid = email.message_from_bytes(hdr).get("Message-ID") or f"uid-{m.group(1).decode()}"
            out.append((m.group(1), str(mid).strip()[:300], unseen))
        return out

    @staticmethod
    def fetch(c, uid: bytes) -> Optional[bytes]:
        typ, d = c.uid("FETCH", uid, "(BODY.PEEK[])")
        return next((x[1] for x in d if isinstance(x, tuple)), None) if typ == "OK" else None

    @staticmethod
    def file(c, uid: bytes, label: Optional[str], seen_only: bool = False, from_label: Optional[str] = None):
        gmail = b"X-GM-EXT-1" in b" ".join(x if isinstance(x, bytes) else str(x).encode() for x in (getattr(c, "capabilities", ()) or ()))
        if seen_only or not label:
            c.uid("STORE", uid, "+FLAGS", "(\\Seen)")
            return
        if gmail:
            c.uid("STORE", uid, "+X-GM-LABELS", f"({_quote(label)})")
            c.uid("STORE", uid, "-X-GM-LABELS", f"({_quote(from_label)})" if from_label and from_label != label else "(\\Inbox)")
            c.uid("STORE", uid, "+FLAGS", "(\\Seen)")
        elif label != from_label:
            c.create(_quote(label))
            c.uid("COPY", uid, _quote(label))
            c.uid("STORE", uid, "+FLAGS", "(\\Seen \\Deleted)")
            c.expunge()


async def _claim(key: str, reprocess: bool) -> Optional[dict]:
    """Returns None if this message is ours to process now, else the stored record. Safe with several app replicas."""
    stale = (datetime.now(timezone.utc) - timedelta(minutes=10)).isoformat()
    try:
        await db.inbound_seen.insert_one({"_id": key, "status": "processing", "at": now_iso()})
        return None
    except DuplicateKeyError:
        pass
    retry = {"$or": [{"status": "processing", "at": {"$lt": stale}}] + ([{"result.action": {"$in": list(RETRYABLE)}}] if reprocess else [])}
    got = await db.inbound_seen.find_one_and_update({"_id": key, **retry}, {"$set": {"status": "processing", "at": now_iso()}})
    return None if got else (await db.inbound_seen.find_one({"_id": key}) or {})


async def poll_once(reader: Optional[ImapReader] = None, reprocess: bool = False) -> list:
    reader = reader or ImapReader()
    c = await asyncio.to_thread(reader.connect)
    results = []
    try:
        for box in ("INBOX", UNMATCHED) if reprocess else ("INBOX",):
            for uid, key, unseen in await asyncio.to_thread(reader.scan, c, box):
                rec = await _claim(key, reprocess)
                if rec is not None:
                    res = rec.get("result") or {}
                    if unseen and box == "INBOX" and res:
                        await asyncio.to_thread(ImapReader.file, c, uid, res.get("label") if res.get("action") in FILED else None, res.get("action") not in FILED)
                    continue
                try:
                    raw = await asyncio.to_thread(reader.fetch, c, uid)
                    res = await ingest(raw) if raw else {"action": "ignored", "reason": "empty"}
                except Exception:
                    logger.exception("Inbound message failed")
                    await db.inbound_seen.delete_one({"_id": key, "status": "processing"})
                    continue
                route = res.get("route") or ("ignored" if res.get("action") == "ignored" else res.get("action"))
                await db.inbound_seen.update_one({"_id": key}, {"$set": {"status": "done", "at": now_iso(), "route": route, "box": box,
                    "result": {k: v for k, v in res.items() if k in ("action", "label", "client_id", "reason", "route")}}})
                label = res.get("label") if res.get("action") in FILED else None
                if box != "INBOX" and label == box:
                    results.append(res)
                    continue
                await asyncio.to_thread(ImapReader.file, c, uid, label, label is None, box if box != "INBOX" else None)
                results.append(res)
    finally:
        try:
            await asyncio.to_thread(c.logout)
        except Exception:
            pass
    return results


async def _poll_and_record(reprocess: bool = False) -> list:
    try:
        res = await poll_once(reprocess=reprocess)
        if res:
            logger.info("IMAP processed %s message(s)", len(res))
        await db.mailer_state.update_one({"_id": "imap"}, {"$set": {"last_poll": now_iso(), "last_error": None}}, upsert=True)
        return res
    except imaplib.IMAP4.error as e:
        logger.error("IMAP login or command failed: %s", e)
        await db.mailer_state.update_one({"_id": "imap"}, {"$set": {"last_error": f"IMAP: {e}"[:300], "last_error_at": now_iso()}}, upsert=True)
        raise
    except Exception as e:
        logger.exception("IMAP poll failed")
        await db.mailer_state.update_one({"_id": "imap"}, {"$set": {"last_error": f"IMAP: {type(e).__name__}: {e}"[:300], "last_error_at": now_iso()}}, upsert=True)
        raise


async def imap_loop():
    while True:
        if imap_configured():
            try:
                await _poll_and_record()
            except Exception:
                pass
        await asyncio.sleep(POLL_SECONDS)


async def inbound_status() -> dict:
    st = await db.mailer_state.find_one({"_id": "imap"}) or {}
    since = (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat()
    counts = {k: 0 for k in ("support", "leads", "drafts", "reviews", "unmatched", "ignored")}
    async for r in db.inbound_seen.aggregate([{"$match": {"at": {"$gte": since}, "status": "done"}}, {"$group": {"_id": "$route", "n": {"$sum": 1}}}]):
        counts[r["_id"] or "other"] = counts.get(r["_id"] or "other", 0) + r["n"]
    return {"configured": imap_configured(), "host": env("IMAP_HOST") or "imap.gmail.com", "user": imap_creds()[0] or None,
            "last_poll": st.get("last_poll"), "last_error": st.get("last_error"), "last_error_at": st.get("last_error_at"),
            "poll_seconds": POLL_SECONDS, "scan_days": SCAN_DAYS, "counts_24h": counts}
