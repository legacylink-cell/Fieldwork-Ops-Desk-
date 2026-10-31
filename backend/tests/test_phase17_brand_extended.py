# Phase 17 brand kit: extended checks (content, sizes, access, share flow)
import io
import os
import re
import zipfile
import pytest
import requests
from PIL import Image

BASE = [l.split("=", 1)[1].strip() for l in open("/app/frontend/.env") if l.startswith("REACT_APP_BACKEND_URL")][0].rstrip("/")
API = BASE + "/api"
KEEP_TOKEN = "8nAPxaKwMUI0JfEGra9S3DrWumTbQDwT"


def _login(email, pw):
    r = requests.post(f"{API}/auth/login", json={"email": email, "password": pw}, timeout=30)
    r.raise_for_status()
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture(scope="module")
def admin():
    return _login("admin@fieldwork.co", "Fieldwork-Admin-2026")


@pytest.fixture(scope="module")
def client_h():
    return _login("tom@haldenandsons.co", "Halden-Demo-2026")


@pytest.fixture(scope="module")
def kit(admin):
    d = requests.get(f"{API}/admin/brand", headers=admin, timeout=30).json()
    z = requests.get(f"{API}/admin/brand/kit.zip", headers=admin, timeout=120)
    assert z.status_code == 200
    return d, zipfile.ZipFile(io.BytesIO(z.content))


# Groups present
def test_groups(kit):
    d, _ = kit
    groups = {f["group"] for f in d["files"]}
    assert groups == {"Logos", "Icons", "Social", "Colours", "Guidelines", "Email signature"}
    assert "_id" not in str(d["shares"])


# Banner sizes exact
EXPECT = {"1128x191", "1584x396", "1500x500", "1640x624", "2560x1440"}


def test_social_sizes(kit):
    d, z = kit
    names = z.namelist()
    found = set()
    for n in names:
        if "/social/" in n and n.endswith(".png"):
            im = Image.open(io.BytesIO(z.read(n)))
            found.add(f"{im.size[0]}x{im.size[1]}")
            m = re.search(r"(\d{3,4})x(\d{3,4})", n)
            if m:
                assert (int(m.group(1)), int(m.group(2))) == im.size, n
    assert EXPECT <= found, found
    # manifest sizes match real sizes
    for f in d["files"]:
        if f.get("size") and f["path"].endswith(".png"):
            zn = [n for n in names if n.endswith("/" + f["path"])][0]
            assert list(Image.open(io.BytesIO(z.read(zn))).size) == list(f["size"]), f["path"]


# Outlined SVG logos
def test_svg_outlined(kit):
    _, z = kit
    svgs = [n for n in z.namelist() if n.endswith(".svg") and ("/logos/" in n or "/icons/" in n)]
    assert svgs
    for n in svgs:
        s = z.read(n).decode()
        assert "<text" not in s and "font-family" not in s and "@font-face" not in s, n
        assert "<path" in s, n


# No dashes / Emergent in text files
def test_no_dashes_or_emergent(kit):
    _, z = kit
    bad = []
    for n in z.namelist():
        if n.rsplit(".", 1)[-1] in {"txt", "svg", "html", "json", "css", "md"}:
            s = z.read(n).decode("utf-8", "ignore")
            if "\u2014" in s or "\u2013" in s or "emergent" in s.lower():
                bad.append(n)
    assert not bad, bad


def test_pdf_pages(kit):
    _, z = kit
    pdf = [n for n in z.namelist() if n.endswith(".pdf")]
    assert pdf
    data = z.read(pdf[0])
    assert data[:4] == b"%PDF"
    pages = len(re.findall(rb"/Type\s*/Page[^s]", data))
    assert pages == 7, pages
    assert b"Emergent" not in data


def test_typography_links(kit):
    _, z = kit
    t = [n for n in z.namelist() if n.endswith("typography.txt")][0]
    s = z.read(t).decode()
    for font in ["Gambarino", "Schibsted", "IBM Plex Mono"]:
        assert font in s
    assert "http" in s


def test_icons(kit):
    _, z = kit
    names = " ".join(z.namelist())
    for k in ["favicon.ico", "16", "32", "180", "192", "512", "1080"]:
        assert k in names, k


# Per-file downloads
def test_every_file_downloads(admin, kit):
    d, _ = kit
    for f in d["files"][:200]:
        r = requests.get(f"{API}/admin/brand/file/{f['path']}?download=true", headers=admin, timeout=30)
        assert r.status_code == 200, f["path"]
        assert "attachment" in r.headers.get("content-disposition", ""), f["path"]
        assert len(r.content) == f["bytes"], f["path"]


def test_public_signature_png():
    r = requests.get(f"{BASE}/email/fieldwork-signature@2x.png", timeout=30)
    assert r.status_code == 200 and r.content[:4] == b"\x89PNG"


@pytest.mark.parametrize("path", ["/admin/brand", "/admin/brand/kit.zip", "/admin/brand/file/logos/fieldwork-mark-ink.svg"])
def test_client_forbidden(client_h, path):
    r = requests.get(f"{API}{path}", headers=client_h, timeout=30)
    assert r.status_code == 403


def test_client_cannot_create_share(client_h):
    assert requests.post(f"{API}/admin/brand/shares", headers=client_h, timeout=30).status_code == 403
    assert requests.post(f"{API}/admin/brand/shares", timeout=30).status_code == 401


@pytest.mark.parametrize("p", ["..%2Fbrand.py", "logos/..%2F..%2Fbrand.py", "%2e%2e/server.py", "fieldwork-brand-kit.zip", "manifest.json"])
def test_traversal(admin, p):
    assert requests.get(f"{API}/admin/brand/file/{p}", headers=admin, timeout=30).status_code == 404


def test_revoke_unknown_404(admin):
    assert requests.delete(f"{API}/admin/brand/shares/nope-not-real", headers=admin, timeout=30).status_code == 404


def test_user_share_still_live():
    r = requests.get(f"{API}/brand-kit/share/{KEEP_TOKEN}.zip", timeout=60, stream=True)
    assert r.status_code == 200
    r.close()
