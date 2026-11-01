# Chatbot leads follow the "Enroll new leads" switch like every other source. Scratch database, no emails sent.
import asyncio
import os
import sys

sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv  # noqa: E402

load_dotenv("/app/backend/.env")
import pytest  # noqa: E402
from fastapi import HTTPException  # noqa: E402
from motor.motor_asyncio import AsyncIOMotorClient  # noqa: E402

import connect  # noqa: E402
import sequences  # noqa: E402

LOOP = asyncio.new_event_loop()
DBN = os.environ["DB_NAME"] + "_chatleadtest"
DOC = {"_id": "tscheck-cl", "email": "owner@x.test", "name": "Sam", "company": "Brightline"}
STEPS = sequences.DEFAULT_STEPS


def run(c):
    return LOOP.run_until_complete(c)


@pytest.fixture(autouse=True)
def db():
    asyncio.set_event_loop(LOOP)
    d = AsyncIOMotorClient(os.environ["MONGO_URL"])[DBN]
    connect.db = sequences.db = d
    run(d.seq_leads.create_index([("client_id", 1), ("email", 1)], unique=True))
    run(d.inbound_leads.create_index([("client_id", 1), ("key", 1)], unique=True))
    yield d
    run(d.client.drop_database(DBN))


def setup(d, auto: bool, seq: bool = True, on: bool = True):
    run(connect.settings_of(DOC))
    run(d.connect_settings.update_one({"_id": DOC["_id"]}, {"$set": {"auto_enroll": auto}}))
    if seq:
        run(d.sequences.insert_one({"client_id": DOC["_id"], "name": "New-lead follow-up", "on": on, "steps": STEPS}))


def chat_lead(email="ann@x.test", phone=""):
    return run(connect.capture_lead(DOC, {"name": "Ann", "email": email, "phone": phone, "company": "", "message": "hi"}, "Chatbot",
                                    conversation_id="c1", chatbot=True))


def test_switch_on_enrolls(db):
    setup(db, auto=True)
    lead = chat_lead()
    assert lead["status"] == "Enrolled" and lead["sequence_name"] == "New-lead follow-up"
    assert run(db.seq_leads.count_documents({"email": "ann@x.test"})) == 1
    assert run(connect.connect_out({**DOC, "tools": {}})).chatbot_leads == "on"


def test_switch_off_saves_not_enrolled(db):
    setup(db, auto=False)
    lead = chat_lead()
    assert lead["status"] == "Not enrolled" and lead["enroll_error"] == "Automatic follow-ups are off"
    assert run(db.seq_leads.count_documents({})) == 0 and run(db.seq_sends.count_documents({})) == 0
    assert run(connect.connect_out({**DOC, "tools": {}})).chatbot_leads == "off"
    # Manual enroll from the lead row still works with the switch off.
    out = run(connect.enroll_lead(lead["_id"], DOC))
    assert out.status == "Enrolled" and run(db.seq_leads.count_documents({"email": "ann@x.test"})) == 1


def test_phone_only_stored_not_enrolled(db):
    setup(db, auto=True)
    lead = chat_lead(email="", phone="512 555 0100")
    assert lead["status"] == "Not enrolled" and "No email" in lead["enroll_error"] and run(db.seq_leads.count_documents({})) == 0


def test_no_sequence(db):
    setup(db, auto=True, seq=False)
    lead = chat_lead()
    assert lead["status"] == "Not enrolled" and lead["enroll_error"] == "No follow-up sequence set up yet."
    assert run(connect.connect_out({**DOC, "tools": {}})).chatbot_leads == "no_sequence"


def test_unsubscribed_never_reenrolled(db):
    setup(db, auto=True)
    run(db.seq_leads.insert_one({"_id": "lead_old", "client_id": DOC["_id"], "email": "ann@x.test", "status": "Unsubscribed"}))
    lead = chat_lead()
    assert lead["status"] == "Not enrolled" and "Already in your follow-ups" in lead["enroll_error"]
    assert run(db.seq_leads.find_one({"_id": "lead_old"}))["status"] == "Unsubscribed"
    with pytest.raises(HTTPException):
        run(connect.enroll_lead(lead["_id"], DOC))


def test_existing_lead_not_changed_when_off(db):
    setup(db, auto=False)
    run(db.inbound_leads.insert_one({"_id": "il_old", "client_id": DOC["_id"], "key": "e:ann@x.test", "name": "Ann", "email": "ann@x.test",
                                     "phone": "", "company": "", "source": "Web", "status": "New", "history": [], "created_at": "x"}))
    lead = chat_lead()
    assert lead["status"] == "New" and not lead.get("enroll_error")
