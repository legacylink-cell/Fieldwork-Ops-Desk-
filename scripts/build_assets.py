"""Self-host Fieldwork fonts (latin subset), convert photos to WebP, build the favicon set."""
import re
import json
import urllib.request
from pathlib import Path
from PIL import Image, ImageDraw

PUB = Path("/app/frontend/public")
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
CSS = ("https://fonts.googleapis.com/css2?family=Fraunces:ital,opsz,wght@0,9..144,300..800;1,9..144,300..800"
       "&family=Schibsted+Grotesk:ital,wght@0,400..800;1,400..800&family=IBM+Plex+Mono:wght@400;500;600&display=swap")


def get(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=30).read()


def fonts():
    out = PUB / "fonts"
    out.mkdir(exist_ok=True)
    css = get(CSS).decode()
    blocks = re.findall(r"/\* latin \*/\s*(@font-face\s*{[^}]*})", css)
    faces = []
    for b in blocks:
        fam = re.search(r"font-family: '([^']+)'", b).group(1)
        style = re.search(r"font-style: (\w+)", b).group(1)
        weight = re.search(r"font-weight: ([\d ]+);", b).group(1).strip()
        url = re.search(r"url\((https://[^)]+)\)", b).group(1)
        name = f"{fam.lower().replace(' ', '-')}-{style}-{weight.replace(' ', '-')}.woff2"
        (out / name).write_bytes(get(url))
        faces.append(re.sub(r"url\(https://[^)]+\)", f"url(/fonts/{name})", b))
    (out / "fonts.css").write_text("\n".join(faces) + "\n")
    print("fonts:", [f.name for f in sorted(out.glob("*.woff2"))])


def images():
    sizes = {}
    for k in ("workshop", "team", "desk", "dock"):
        im = Image.open(PUB / "images" / f"{k}.jpeg").convert("RGB")
        im.save(PUB / "images" / f"{k}.webp", "WEBP", quality=72, method=6)
        sizes[k] = im.size
    print("images:", sizes)


def mark(size):
    s = size / 64
    im = Image.new("RGBA", (size, size), "#141312")
    d = ImageDraw.Draw(im)
    d.polygon([(18 * s, 14 * s), (48 * s, 14 * s), (48 * s, 22 * s), (27 * s, 22 * s), (27 * s, 30 * s), (44 * s, 30 * s),
               (44 * s, 38 * s), (27 * s, 38 * s), (27 * s, 50 * s), (18 * s, 50 * s)], fill="#F3EEE4")
    d.rectangle([44 * s, 42 * s, 52 * s, 50 * s], fill="#E5482B")
    return im


def icons():
    big = mark(512)
    big.save(PUB / "logo-512.png")
    for n, px in (("favicon-16x16.png", 16), ("favicon-32x32.png", 32), ("apple-touch-icon.png", 180), ("icon-192.png", 192)):
        mark(px * 4).resize((px, px), Image.LANCZOS).save(PUB / n)
    mark(256).save(PUB / "favicon.ico", sizes=[(16, 16), (32, 32), (48, 48)])
    (PUB / "site.webmanifest").write_text(json.dumps({
        "name": "Fieldwork", "short_name": "Fieldwork", "start_url": "/", "display": "standalone",
        "background_color": "#F3EEE4", "theme_color": "#F3EEE4",
        "icons": [{"src": "/icon-192.png", "sizes": "192x192", "type": "image/png"},
                  {"src": "/logo-512.png", "sizes": "512x512", "type": "image/png"}]}, indent=2))
    print("icons ok")


if __name__ == "__main__":
    fonts()
    images()
    icons()
