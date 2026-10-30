# CRM sync with mocked HTTP (respx). No real HubSpot/Pipedrive sandbox: this is the Q-42 mocked-transport check; a real-token check is a human step.
import asyncio
import json
import sys

sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv  # noqa: E402

load_dotenv("/app/backend/.env")
import httpx  # noqa: E402
import respx  # noqa: E402

import crm  # noqa: E402
from stripe_bootstrap import _fernet  # noqa: E402

REC = {"_id": "r1", "first_name": "Dana", "last_name": "", "email": "dana@brightwatercafe.com", "phone": "555-0142", "job_title": "ops manager",
       "company": "Brightwater Cafe", "website": "brightwatercafe.com", "deal_name": "Monthly bookkeeping", "deal_value": 800.0, "deal_stage": "New lead",
       "next_step": "Call Thursday", "next_step_due": "2026-11-05", "notes": "Wants monthly bookkeeping."}


def conn(provider, domain=""):
    return {"provider": provider, "token_enc": _fernet().encrypt(b"tok-123456789").decode(), "domain": domain}


def run(c):
    return asyncio.run(c)


@respx.mock
def test_hubspot_creates_contact_company_deal_task():
    respx.post(f"{crm.HUBSPOT}/crm/v3/objects/contacts/search").mock(return_value=httpx.Response(200, json={"results": []}))
    c = respx.post(f"{crm.HUBSPOT}/crm/v3/objects/contacts").mock(return_value=httpx.Response(201, json={"id": "101"}))
    respx.post(f"{crm.HUBSPOT}/crm/v3/objects/companies/search").mock(return_value=httpx.Response(200, json={"results": []}))
    co = respx.post(f"{crm.HUBSPOT}/crm/v3/objects/companies").mock(return_value=httpx.Response(201, json={"id": "202"}))
    a = respx.put(f"{crm.HUBSPOT}/crm/v4/objects/contacts/101/associations/default/companies/202").mock(return_value=httpx.Response(200, json={}))
    d = respx.post(f"{crm.HUBSPOT}/crm/v3/objects/deals").mock(return_value=httpx.Response(201, json={"id": "303"}))
    t = respx.post(f"{crm.HUBSPOT}/crm/v3/objects/tasks").mock(return_value=httpx.Response(201, json={"id": "404"}))

    async def go():
        async with crm._client(conn("hubspot")) as hc:
            return await crm.hubspot_sync(hc, REC, "999")
    res = run(go())
    assert res["ids"] == {"contact": "101", "company": "202", "deal": "303", "task": "404"}
    assert res["url"] == "https://app.hubspot.com/contacts/999/record/0-1/101"
    assert json.loads(c.calls[0].request.content)["properties"]["email"] == "dana@brightwatercafe.com"
    assert c.calls[0].request.headers["authorization"] == "Bearer tok-123456789"
    assert json.loads(co.calls[0].request.content)["properties"]["domain"] == "brightwatercafe.com"
    deal = json.loads(d.calls[0].request.content)
    assert deal["properties"]["amount"] == "800.0" and {x["to"]["id"] for x in deal["associations"]} == {"101", "202"}
    task = json.loads(t.calls[0].request.content)
    assert task["properties"]["hs_task_subject"] == "Call Thursday" and task["properties"]["hs_timestamp"].startswith("2026-11-05")
    assert a.called


@respx.mock
def test_hubspot_updates_existing_contact():
    respx.post(f"{crm.HUBSPOT}/crm/v3/objects/contacts/search").mock(return_value=httpx.Response(200, json={"results": [{"id": "55"}]}))
    p = respx.patch(f"{crm.HUBSPOT}/crm/v3/objects/contacts/55").mock(return_value=httpx.Response(200, json={"id": "55"}))
    create = respx.post(f"{crm.HUBSPOT}/crm/v3/objects/contacts").mock(return_value=httpx.Response(201, json={"id": "X"}))
    rec = {**REC, "company": "", "deal_name": "", "deal_value": None, "next_step": ""}

    async def go():
        async with crm._client(conn("hubspot")) as hc:
            return await crm.hubspot_sync(hc, rec, "1")
    res = run(go())
    assert res["ids"] == {"contact": "55"} and p.called and not create.called


@respx.mock
def test_pipedrive_creates_org_person_deal_activity():
    base = "https://acme.pipedrive.com/api/v1"
    respx.get(f"{base}/organizations/search").mock(return_value=httpx.Response(200, json={"data": {"items": []}}))
    o = respx.post(f"{base}/organizations").mock(return_value=httpx.Response(201, json={"data": {"id": 7}}))
    respx.get(f"{base}/persons/search").mock(return_value=httpx.Response(200, json={"data": {"items": []}}))
    p = respx.post(f"{base}/persons").mock(return_value=httpx.Response(201, json={"data": {"id": 8}}))
    d = respx.post(f"{base}/deals").mock(return_value=httpx.Response(201, json={"data": {"id": 9}}))
    ac = respx.post(f"{base}/activities").mock(return_value=httpx.Response(201, json={"data": {"id": 10}}))

    async def go():
        async with crm._client(conn("pipedrive", "acme")) as hc:
            return await crm.pipedrive_sync(hc, REC, "acme")
    res = run(go())
    assert res["ids"] == {"organization": 7, "person": 8, "deal": 9, "activity": 10}
    assert res["url"] == "https://acme.pipedrive.com/person/8"
    assert p.calls[0].request.url.params["api_token"] == "tok-123456789"
    person = json.loads(p.calls[0].request.content)
    assert person["org_id"] == 7 and person["email"][0]["value"] == "dana@brightwatercafe.com"
    assert json.loads(d.calls[0].request.content) == {"title": "Monthly bookkeeping", "person_id": 8, "org_id": 7, "value": 800.0}
    act = json.loads(ac.calls[0].request.content)
    assert act["type"] == "call" and act["due_date"] == "2026-11-05" and act["deal_id"] == 9
    assert o.called


@respx.mock
def test_invalid_token_exact_error():
    respx.get(f"{crm.HUBSPOT}/account-info/v3/details").mock(return_value=httpx.Response(401, json={"status": "error", "message": "Authentication credentials not found."}))
    ok, msg = run(crm.test_conn(conn("hubspot")))
    assert not ok and msg == "HubSpot said 401: Authentication credentials not found."
    respx.get("https://acme.pipedrive.com/api/v1/users/me").mock(return_value=httpx.Response(401, json={"success": False, "error": "unauthorized access"}))
    ok, msg = run(crm.test_conn(conn("pipedrive", "acme")))
    assert not ok and msg == "Pipedrive said 401: unauthorized access"


def test_mask_never_full():
    assert crm.mask("pat-na1-abcdef1234567890") == "pat-…7890"


def test_grounding_drops_invented_values():
    text = ("Hi, this is Dana Ortiz, ops manager at Brightwater Cafe (brightwatercafe.com). We'd like a quote for monthly bookkeeping, "
            "budget around $800 a month. Can you call me Thursday? 555-0142, dana@brightwatercafe.com")
    model = {"first_name": "Dana", "last_name": "Ortiz", "email": "dana@brightwatercafe.com", "phone": "555-0142", "job_title": "Ops Manager",
             "company": "Brightwater Cafe", "website": "brightwatercafe.com", "deal_name": "Monthly bookkeeping", "deal_value": 800,
             "deal_stage": "New lead", "next_step": "Call Thursday", "next_step_due": "2026-11-05", "notes": "x"}
    g = crm.grounded(model, text)
    assert g["last_name"] == "Ortiz" and g["deal_value"] == 800 and g["phone"] == "555-0142" and g["next_step_due"] == "2026-11-05"
    bad = {**model, "last_name": "Smith", "email": "dana@gmail.com", "phone": "555-9999", "website": "brightwater.io", "deal_value": 9600, "company": "Brightwater Coffee Co"}
    g = crm.grounded(bad, text)
    assert g["last_name"] == "" and g["email"] == "" and g["phone"] == "" and g["website"] == "" and g["deal_value"] is None and g["company"] == ""
    g = crm.grounded({**model, "next_step_due": "2026-11-05"}, "Dana from Brightwater wants bookkeeping. Call her back.")
    assert g["next_step_due"] is None


if __name__ == "__main__":
    import pytest
    sys.exit(pytest.main([__file__, "-q", "-p", "no:cacheprovider"]))
