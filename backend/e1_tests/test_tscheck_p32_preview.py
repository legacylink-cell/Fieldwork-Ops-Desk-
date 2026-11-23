from p32_helpers import fixture
cl = fixture("pv")

def test_preview_personalization(cl):
    rs = [{"email": cl.a("brian"), "first_name": "Brian"}, {"email": cl.a("sam"), "first_name": "Sam"}, {"email": cl.a("anon")}]
    pv = cl.preview(rs)
    by = {r["email"]: r for r in pv["recipients"]}
    assert pv["from_name"] == cl.company
    assert by[cl.a("brian")]["body"].startswith("Hi Brian,") and by[cl.a("brian")]["subject"] == "Holiday hours for Brian"
    assert by[cl.a("sam")]["body"].startswith("Hi Sam,")
    n = by[cl.a("anon")]
    assert n["body"].startswith("Hi there,") and n["subject"] == "Holiday hours", n
    assert not any(ch in n["body"] + n["subject"] + by[cl.a("brian")]["body"] for ch in "{}")
