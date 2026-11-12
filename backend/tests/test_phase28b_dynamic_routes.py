# Dynamic public routes: 200 app shell with noindex on the preview server, real 404 for unknown paths, prod fallback guard in the build.
import re

import pytest
import requests

DEV = "http://localhost:3000"
DYNAMIC = ["/decks/s/tok123", "/q/tok", "/invoice-paid/tok", "/stop-reminders/tok", "/onboard/tok", "/appt/tok", "/appt/tok/confirm",
           "/unsubscribe/tok", "/reset-password?token=x", "/verify-email?token=x", "/report/abc", "/automations/invoice-chaser/request",
           "/login", "/signup", "/forgot-password", "/portal", "/admin/decks"]


@pytest.mark.parametrize("path", DYNAMIC)
def test_dynamic_route_is_200_shell_with_noindex(path):
    r = requests.get(DEV + path, headers={"Accept": "text/html"}, timeout=30)
    assert r.status_code == 200
    assert r.headers.get("x-robots-tag") == "noindex, nofollow"
    assert 'name="robots" content="noindex, nofollow"' in r.text
    assert "Page not found" not in r.text and 'id="root"></div>' in r.text


@pytest.mark.parametrize("path", ["/nope", "/reports/abc", "/decks/s"])
def test_unknown_path_is_real_404(path):
    assert requests.get(DEV + path, headers={"Accept": "text/html"}, timeout=30).status_code == 404


def test_public_route_has_no_noindex_locally():
    r = requests.get(DEV + "/pricing", headers={"Accept": "text/html"}, timeout=30)
    assert r.status_code == 200 and "x-robots-tag" not in r.headers


def test_build_home_file_guards_fallback_paths():
    html = open("/app/frontend/build/index.html").read()
    guard = re.search(r"<script>(if\(location\.pathname[\s\S]*?)</script>", html).group(1)
    assert "fw-other" in guard and 'noindex, nofollow' in guard and "canonical" in guard
    assert "<title>Fieldwork</title>" in open("/app/frontend/build/200.html").read()
