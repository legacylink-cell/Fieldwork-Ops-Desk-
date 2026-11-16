from p31_helpers import make_env, login
env = make_env("p31is")

def test_isolation(env):
    mid, _ = env.new_msg("Private q")
    ns = login("maya@northsidedental.co", "Northside-Demo-2026")
    assert ns.get(f"/portal/triage/messages/{mid}").status_code in (403, 404)
    assert ns.post(f"/portal/triage/messages/{mid}/reply", json={"draft": "x"}).status_code in (403, 404)
