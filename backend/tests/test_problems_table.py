"""Problems-we-solve table: in the pre-rendered HTML of / and /automations, tool names match the catalog, one H1."""
import os
import re
import requests
import pytest

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
SAYS = ["People pay me late", "Customers no-show", "Leads go cold", "Quoting takes forever", "Our inbox is drowning",
        "I never answer reviews", "New clients need paperwork", "Nobody updates the CRM", "I don\u2019t know how the week went"]


def body(path):
    h = requests.get(f"{BASE_URL}{path}", headers={"Accept": "text/html"}, timeout=60).text
    return h[h.find('<div id="root"'):h.rfind("</body>")]


@pytest.mark.parametrize("path,prefix", [("/", "home"), ("/automations", "automations")])
def test_table_prerendered(path, prefix):
    b = body(path)
    assert len(re.findall(r"<h1[\s>]", b)) == 1
    assert f'data-testid="{prefix}-problems-table"' in b and f'data-testid="{prefix}-problems-cards"' in b
    assert re.search(r"<h2[^>]*>(<!-- -->)?Sound familiar\?", b)
    for s in SAYS:
        assert f"\u201C{s}\u201D" in b, s
    names = {t["slug"]: t["name"] for t in requests.get(f"{BASE_URL}/api/tools/catalog", timeout=30).json()}
    for slug, name in names.items():
        assert f'href="/faq#tool-{slug}"' in b and name in b.replace("&amp;", "&"), slug
    assert "Book a 20-minute discovery call" in b and "Try every tool free for 14 days" in b
    assert "\u2014" not in b and "\u2013" not in b
