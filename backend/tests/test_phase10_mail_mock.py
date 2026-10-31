# Mock-only tests for Phase 10: SMTP sending (aiosmtplib mocked) and the IMAP reader (fake imaplib connection).
# No real Google Workspace credentials are used. Real SMTP/IMAP is a human check after the Secrets are added.
import asyncio
import os
import sys
from unittest import mock

sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv  # noqa: E402

load_dotenv("/app/backend/.env")
import aiosmtplib  # noqa: E402
import pytest  # noqa: E402

ENV = {"SMTP_HOST": "smtp.gmail.com", "SMTP_PORT": "587", "SMTP_USER": "hello@fieldworkopsdesk.com", "SMTP_PASSWORD": "app-pass",
       "EMAIL_FROM_ADDRESS": "hello@fieldworkopsdesk.com"}


LOOP = asyncio.new_event_loop()


def run(c):
    return LOOP.run_until_complete(c)


@pytest.fixture(autouse=True)
def fresh_loop():
    asyncio.set_event_loop(LOOP)
    import core
    from motor.motor_asyncio import AsyncIOMotorClient
    core.db = AsyncIOMotorClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"] + "_mocktest"]
    import smtp_mailer
    smtp_mailer.db = core.db
    smtp_mailer._state["auth_failed_at"] = None
    run(core.db.mail_daily.delete_many({}))
    run(core.db.smtp_sent.delete_many({}))
    yield
    run(core.db.client.drop_database(os.environ["DB_NAME"] + "_mocktest"))


@mock.patch.dict(os.environ, ENV)
def test_smtp_send_from_address_display_name_reply_to():
    import mailer
    sent = {}

    async def fake_send(msg, **kw):
        sent["msg"], sent["kw"] = msg, kw
    with mock.patch("smtp_mailer.aiosmtplib.send", fake_send):
        mid = run(mailer.send_email(to="x@example.com", subject="Your quote", html="<p>Hi</p>", text="Hi", reply_to="maya@northside.example",
                                    from_name="Northside Dental", idempotency_key="quote-abc"))
    m = sent["msg"]
    assert m["From"] == "Northside Dental <hello@fieldworkopsdesk.com>" and m["Reply-To"] == "maya@northside.example"
    assert sent["kw"]["start_tls"] is True and sent["kw"]["port"] == 587 and sent["kw"]["hostname"] == "smtp.gmail.com"
    assert mid.endswith("@fieldworkopsdesk.com")
    import smtp_mailer
    st = run(smtp_mailer.status())
    assert st["active"] == "SMTP" and st["today"] == 1


@mock.patch.dict(os.environ, ENV)
def test_platform_default_name_is_fieldwork():
    import mailer
    sent = {}

    async def fake_send(msg, **kw):
        sent["msg"] = msg
    with mock.patch("smtp_mailer.aiosmtplib.send", fake_send):
        run(mailer.send_email(to="x@example.com", subject="Reset", html="<p>Hi</p>", priority="auth"))
    assert sent["msg"]["From"].startswith(f"{mailer.EMAIL_FROM_NAME} <hello@fieldworkopsdesk.com>")


@mock.patch.dict(os.environ, ENV)
def test_4xx_transient_5xx_permanent():
    import mailer

    async def busy(msg, **kw):
        raise aiosmtplib.SMTPResponseException(421, "Try again later")
    with mock.patch("smtp_mailer.aiosmtplib.send", busy):
        with pytest.raises(mailer.MailError) as e:
            run(mailer.send_email(to="x@example.com", subject="s", html="<p>h</p>"))
    assert e.value.transient

    async def perm(msg, **kw):
        raise aiosmtplib.SMTPResponseException(550, "No such user")
    with mock.patch("smtp_mailer.aiosmtplib.send", perm):
        with pytest.raises(mailer.MailError) as e:
            run(mailer.send_email(to="x@example.com", subject="s", html="<p>h</p>"))
    assert not e.value.transient and "550" in str(e.value)


@mock.patch.dict(os.environ, ENV)
def test_auth_failure_falls_back_and_alerts():
    import mailer
    import smtp_mailer

    async def bad(msg, **kw):
        raise aiosmtplib.SMTPAuthenticationError(535, "Username and Password not accepted")
    with mock.patch("smtp_mailer.aiosmtplib.send", bad), mock.patch("mailer._send_managed", mock.AsyncMock(return_value="managed-1")) as mg:
        mid = run(mailer.send_email(to="x@example.com", subject="s", html="<p>h</p>"))
    assert mid == "managed-1" and mg.called
    st = run(smtp_mailer.status())
    assert st["auth_failed"] and st["active"] == "Managed" and st["last_error"] == "Email login failed. Check the app password."


@mock.patch.dict(os.environ, ENV)
def test_daily_cap_priority_and_warning():
    import mailer
    import smtp_mailer
    run(smtp_mailer.db.mail_daily.update_one({"_id": smtp_mailer.today()}, {"$set": {"count": 1700}}, upsert=True))
    sends = []

    async def ok(msg, **kw):
        sends.append(msg["To"])
    with mock.patch("smtp_mailer.aiosmtplib.send", ok):
        with pytest.raises(mailer.MailError) as e:
            run(mailer.send_email(to="bulk@example.com", subject="s", html="<p>h</p>", idempotency_key="seqsend-1"))
        assert e.value.retry_at is not None and e.value.transient
        run(mailer.send_email(to="rem@example.com", subject="s", html="<p>h</p>", idempotency_key="appt-1"))
        run(smtp_mailer.db.mail_daily.update_one({"_id": smtp_mailer.today()}, {"$set": {"count": 1800}}))
        with pytest.raises(mailer.MailError):
            run(mailer.send_email(to="rem2@example.com", subject="s", html="<p>h</p>", idempotency_key="inv-2"))
        run(mailer.send_email(to="auth@example.com", subject="s", html="<p>h</p>", priority="auth"))
    assert sends == ["rem@example.com", "auth@example.com"]
    st = run(smtp_mailer.status())
    assert st["warn"] and st["today"] == 1801


def test_not_configured_uses_managed():
    import mailer
    import smtp_mailer
    with mock.patch.dict(os.environ, {k: "" for k in ENV}), mock.patch("mailer._send_managed", mock.AsyncMock(return_value="m-2")):
        assert run(mailer.send_email(to="x@example.com", subject="s", html="<p>h</p>")) == "m-2"
        assert smtp_mailer.active_mailer() == "Managed"


class FakeImap:
    capabilities = (b"IMAP4REV1", b"X-GM-EXT-1")

    def __init__(self, msgs, seen=()):
        self.msgs, self.calls, self.seen = msgs, [], set(seen)

    def login(self, u, p):
        self.calls.append(("login", u))

    def select(self, box):
        return "OK", [b"1"]

    def uid(self, cmd, *args):
        self.calls.append((cmd, *args))
        if cmd == "SEARCH":
            return "OK", [b" ".join(self.msgs.keys())]
        if cmd == "FETCH" and "HEADER.FIELDS" in args[1]:
            out = []
            for u in args[0].split(b","):
                flags = b"\\Seen" if u in self.seen else b""
                out += [(b"1 (UID " + u + b" FLAGS (" + flags + b") BODY[HEADER.FIELDS (MESSAGE-ID TO)] {100}", self.msgs[u].split(b"\r\n\r\n")[0] + b"\r\n\r\n"), b")"]
            return "OK", out
        if cmd == "FETCH":
            return "OK", [(b"1 (UID 1 BODY[] {100}", self.msgs[args[0]]), b")"]
        return "OK", [b""]

    def logout(self):
        self.calls.append(("logout",))


@mock.patch.dict(os.environ, ENV)
def test_imap_poll_files_under_labels_and_is_idempotent():
    import inbound
    raw = b"Message-ID: <abc@x>\r\nFrom: A <a@example.com>\r\nTo: support+nomatch-zz99@fieldworkopsdesk.com\r\nSubject: Hi\r\n\r\nHello"
    auto = b"Message-ID: <auto@x>\r\nFrom: B <b@example.com>\r\nAuto-Submitted: auto-replied\r\nTo: support+nomatch-zz99@fieldworkopsdesk.com\r\nSubject: OOO\r\n\r\nAway"
    fake = FakeImap({b"7": raw, b"8": auto})
    inbound.db = __import__("core").db
    with mock.patch("triage.db", inbound.db):
        res = run(inbound.poll_once(inbound.ImapReader(lambda: fake)))
        assert [r["action"] for r in res] == ["unmatched", "ignored"]
        assert ("STORE", b"7", "+X-GM-LABELS", '("Fieldwork Triage/Unmatched")') in fake.calls
        assert ("STORE", b"7", "-X-GM-LABELS", "(\\Inbox)") in fake.calls
        assert ("STORE", b"8", "+FLAGS", "(\\Seen)") in fake.calls
        fake2 = FakeImap({b"7": raw})
        res2 = run(inbound.poll_once(inbound.ImapReader(lambda: fake2)))
        assert res2 == [] and ("STORE", b"7", "+X-GM-LABELS", '("Fieldwork Triage/Unmatched")') in fake2.calls
        assert run(inbound.db.triage_unmatched.count_documents({"message_id": "abc@x"})) == 1


THREAD = {"In-Reply-To": "<orig-1@example.com>", "References": "<root-0@example.com> <orig-1@example.com>"}


@mock.patch.dict(os.environ, ENV)
def test_smtp_threading_headers():
    import mailer
    sent = {}

    async def fake_send(msg, **kw):
        sent["msg"] = msg
    with mock.patch("smtp_mailer.aiosmtplib.send", fake_send):
        mid = run(mailer.send_email(to="x@example.com", subject="Re: Crown", html="<p>Hi</p>", from_name="Northside Dental",
                                    idempotency_key="triage-reply-1", headers={**THREAD, "X-Evil": "no"}))
    m = sent["msg"]
    assert m["In-Reply-To"] == "<orig-1@example.com>" and m["References"] == "<root-0@example.com> <orig-1@example.com>"
    assert m["X-Evil"] is None and m["Subject"] == "Re: Crown" and m["Message-ID"] == f"<{mid}>"


def test_resend_passes_headers_managed_does_not():
    import mailer
    env = {**{k: "" for k in ENV}, "RESEND_API_KEY": "re_test", "EMAIL_FROM_ADDRESS": "hello@fieldworkopsdesk.com"}
    captured = {}

    class Resp:
        status_code = 200

        def json(self):
            return {"id": "re-1"}

    async def fake_post(self, url, headers=None, json=None):
        captured["json"] = json
        return Resp()
    with mock.patch.dict(os.environ, env), mock.patch("httpx.AsyncClient.post", fake_post):
        assert run(mailer.send_email(to="x@example.com", subject="Re: A", html="<p>h</p>", headers=THREAD)) == "re-1"
    assert captured["json"]["headers"] == {**THREAD, "X-Fieldwork-Mail": "1"}
    with mock.patch.dict(os.environ, {k: "" for k in ENV}), mock.patch("mailer._send_managed", mock.AsyncMock(return_value="m-3")) as mg:
        run(mailer.send_email(to="x@example.com", subject="Re: A", html="<p>h</p>", headers=THREAD))
    assert "headers" not in mg.call_args.kwargs


@mock.patch.dict(os.environ, ENV)
def test_read_mail_to_plus_address_is_still_processed_and_reprocess_retries():
    import inbound
    inbound.db = __import__("core").db
    tag = "nomatch-" + os.urandom(3).hex()
    seen_routed = f"Message-ID: <seen-{tag}@x>\r\nFrom: Owner <hello@fieldworkopsdesk.com>\r\nTo: drafts+{tag}@fieldworkopsdesk.com\r\nSubject: Fwd: Quote\r\n\r\nPlease draft".encode()
    seen_plain = f"Message-ID: <plain-{tag}@x>\r\nFrom: A <a@example.com>\r\nTo: hello@fieldworkopsdesk.com\r\nSubject: Hi\r\n\r\nJust mail".encode()
    fake = FakeImap({b"21": seen_routed, b"22": seen_plain}, seen={b"21", b"22"})
    try:
        res = run(inbound.poll_once(inbound.ImapReader(lambda: fake)))
        assert [r["action"] for r in res] == ["unmatched"] and res[0]["route"] == "unmatched"
        assert not any(c[:2] == ("FETCH", b"22") for c in fake.calls)
        again = run(inbound.poll_once(inbound.ImapReader(lambda: FakeImap({b"21": seen_routed}, seen={b"21"}))))
        assert again == []
        retried = run(inbound.poll_once(inbound.ImapReader(lambda: FakeImap({b"21": seen_routed}, seen={b"21"})), reprocess=True))
        assert [r["action"] for r in retried][:1] == ["unmatched"]
        st = run(inbound.inbound_status())
        assert st["counts_24h"]["unmatched"] >= 1
    finally:
        run(inbound.db.inbound_seen.delete_many({"_id": {"$regex": tag}}))
        run(inbound.db.connect_unmatched.delete_many({"message_id": {"$regex": tag}})) if hasattr(inbound.db, "connect_unmatched") else None
        run(inbound.db.triage_unmatched.delete_many({"message_id": {"$regex": tag}}))


@mock.patch.dict(os.environ, ENV)
def test_owner_manual_forward_to_support_is_not_ignored_but_our_own_mail_is():
    import inbound
    inbound.db = __import__("core").db
    tag = "nomatch-" + os.urandom(3).hex()
    fwd = f"Message-ID: <fwd-{tag}@x>\r\nFrom: Owner <hello@fieldworkopsdesk.com>\r\nTo: support+{tag}@fieldworkopsdesk.com\r\nSubject: Fwd: Broken bike\r\n\r\nHelp".encode()
    ours = f"Message-ID: <ours-{tag}@x>\r\nFrom: Fieldwork <hello@fieldworkopsdesk.com>\r\nTo: support+{tag}@fieldworkopsdesk.com\r\nX-Fieldwork-Mail: 1\r\nSubject: Fwd: Daily digest\r\n\r\nDigest".encode()
    try:
        assert run(inbound.ingest(fwd))["action"] == "unmatched"
        assert run(inbound.ingest(ours)) == {"action": "ignored", "reason": "own address"}
    finally:
        run(inbound.db.triage_unmatched.delete_many({"message_id": {"$regex": tag}}))
