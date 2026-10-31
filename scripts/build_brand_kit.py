"""Build the Fieldwork brand kit from the site's real fonts and colours. Output: backend/brand_kit (admin-only).
Run: python3 scripts/build_brand_kit.py  (needs fonttools, brotli, uharfbuzz, pillow, reportlab; dev only)."""
import io
import json
import shutil
import zipfile
from pathlib import Path

import uharfbuzz as hb
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer
from fontTools.pens.basePen import BasePen
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from PIL import Image, ImageDraw, ImageChops, ImageFont

ROOT = Path(__file__).resolve().parents[1]
PUB = ROOT / "frontend" / "public"
OUT = ROOT / "backend" / "brand_kit"
TMP = Path("/tmp/fw-brand-fonts")

COLOURS = [
    ("Ink", "ink", "#141312", "Text, wordmark, dark backgrounds"),
    ("Paper", "paper", "#F3EEE4", "Main background"),
    ("Sheet", "sheet", "#FBF8F3", "Cards and panels on paper"),
    ("Vermilion", "vermilion", "#BF3A1D", "Accent: Ops desk mark, links, key numbers"),
    ("Vermilion bright", "vermilion-bright", "#E5482B", "Accent on ink backgrounds"),
    ("Vermilion dark", "vermilion-dark", "#A8321A", "Hover and pressed accent"),
    ("Ink 2", "ink-2", "#5C564E", "Secondary text"),
    ("Ink 3", "ink-3", "#6A6258", "Captions and labels"),
    ("Rule", "rule", "#D4CBC0", "Hairlines and borders"),
]
C = {k: h for _, k, h, _ in COLOURS}
manifest = []


# ---------- fonts ----------
def ttf(name, wght=None):
    TMP.mkdir(exist_ok=True)
    out = TMP / f"{name}{'-' + str(wght) if wght else ''}.ttf"
    if not out.exists():
        f = TTFont(PUB / "fonts" / f"{name}.woff2")
        f.flavor = None
        if wght and "fvar" in f:
            f = instancer.instantiateVariableFont(f, {"wght": wght})
        f.save(out)
    return out


class Face:
    def __init__(self, path):
        self.path = str(path)
        self.tt = TTFont(path)
        self.upem = self.tt["head"].unitsPerEm
        self.gs = self.tt.getGlyphSet()
        self.order = self.tt.getGlyphOrder()
        self.hb = hb.Font(hb.Face(Path(path).read_bytes()))
        os2 = self.tt["OS/2"]
        self.cap = getattr(os2, "sCapHeight", 0) or int(self.upem * 0.7)

    def shape(self, text, size, tracking_em=0.0):
        """Glyph names and pen positions in px (y up), plus total advance, using HarfBuzz like the browser."""
        buf = hb.Buffer()
        buf.add_str(text)
        buf.guess_segment_properties()
        hb.shape(self.hb, buf, {"kern": True, "liga": True})
        k, x, out = size / self.upem, 0.0, []
        for info, pos in zip(buf.glyph_infos, buf.glyph_positions):
            out.append((self.order[info.codepoint], x + pos.x_offset * k, pos.y_offset * k))
            x += pos.x_advance * k + tracking_em * size
        return out, x


class Flat(BasePen):
    """Flattens outlines into polygons for supersampled raster fills."""
    def __init__(self, gs):
        super().__init__(gs)
        self.contours, self.cur = [], []

    def _moveTo(self, p):
        self.cur = [p]

    def _lineTo(self, p):
        self.cur.append(p)

    def _curveToOne(self, p1, p2, p3):
        p0 = self.cur[-1]
        for i in range(1, 13):
            t = i / 12
            self.cur.append(tuple((1 - t) ** 3 * a + 3 * (1 - t) ** 2 * t * b + 3 * (1 - t) * t * t * c + t ** 3 * d for a, b, c, d in zip(p0, p1, p2, p3)))

    def _qCurveToOne(self, p1, p2):
        p0 = self.cur[-1]
        for i in range(1, 9):
            t = i / 8
            self.cur.append(tuple((1 - t) ** 2 * a + 2 * (1 - t) * t * b + t * t * c for a, b, c in zip(p0, p1, p2)))

    def _closePath(self):
        if len(self.cur) > 2:
            self.contours.append(self.cur)
        self.cur = []

    _endPath = _closePath


# A "run" is text in one face, size, colour key and position (px, baseline y measured downward).
def draw_runs(runs, pen_factory):
    for r in runs:
        glyphs, _ = r["face"].shape(r["text"], r["size"], r.get("track", 0))
        k = r["size"] / r["face"].upem
        for name, gx, gy in glyphs:
            pen = pen_factory(r)
            r["face"].gs[name].draw(TransformPen(pen, (k, 0, 0, -k, r["x"] + gx, r["y"] - gy)))


def bounds(runs):
    xs, ys = [], []
    def fac(r):
        p = Flat(r["face"].gs)
        fac.pens.append(p)
        return p
    fac.pens = []
    draw_runs(runs, fac)
    for p in fac.pens:
        for c in p.contours:
            xs += [q[0] for q in c]
            ys += [q[1] for q in c]
    return min(xs), min(ys), max(xs), max(ys)


def svg(runs, colours, box, path):
    x0, y0, w, h = box
    paths = {}
    def fac(r):
        p = SVGPathPen(r["face"].gs, ntos=lambda v: f"{v:.2f}".rstrip("0").rstrip("."))
        paths.setdefault(r["colour"], []).append(p)
        return p
    draw_runs(runs, fac)
    body = "".join(f'<path fill="{colours[c]}" d="{" ".join(p.getCommands() for p in ps)}"/>' for c, ps in paths.items())
    path.write_text(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{x0:.2f} {y0:.2f} {w:.2f} {h:.2f}" width="{w:.0f}" height="{h:.0f}">'
                    f'<title>Fieldwork</title>{body}</svg>')


def raster(runs, colours, box, scale, bg=None, ss=4):
    """Supersampled even-odd fill of the same outlines used in the SVG."""
    x0, y0, w, h = box
    W, H = round(w * scale), round(h * scale)
    big = (W * ss, H * ss)
    out = Image.new("RGBA", (W, H), bg or (0, 0, 0, 0))
    by_colour = {}
    def fac(r):
        p = Flat(r["face"].gs)
        by_colour.setdefault(r["colour"], []).append(p)
        return p
    draw_runs(runs, fac)
    f = scale * ss
    for c, pens in by_colour.items():
        acc = Image.new("1", big, 0)
        for p in pens:
            for cont in p.contours:
                m = Image.new("1", big, 0)
                ImageDraw.Draw(m).polygon([((x - x0) * f, (y - y0) * f) for x, y in cont], fill=1)
                acc = ImageChops.logical_xor(acc, m)
        mask = acc.convert("L").resize((W, H), Image.LANCZOS)
        layer = Image.new("RGBA", (W, H), colours[c])
        out.paste(layer, (0, 0), mask)
    return out


# ---------- logo geometry (CSS px, as in the live header: 28px Gambarino, 8px gap, 10px Plex Mono 0.2em) ----------
def wordmark_runs(with_mark=True):
    g, m = FACES["display"], FACES["mono"]
    runs = [{"face": g, "text": "Fieldwork", "size": 28, "track": -0.012, "x": 0, "y": 0, "colour": "word"}]
    if with_mark:
        _, adv = g.shape("Fieldwork", 28, -0.012)
        runs.append({"face": m, "text": "OPS DESK", "size": 10, "track": 0.2, "x": adv + 8, "y": 0, "colour": "mark"})
    return runs


def padded(runs, pad):
    a, b, c, d = bounds(runs)
    return (a - pad, b - pad, c - a + 2 * pad, d - b + 2 * pad)


WAYS = {"ink": {"word": C["ink"], "mark": C["vermilion"]},
        "paper": {"word": C["paper"], "mark": C["vermilion-bright"]},
        "vermilion": {"word": C["vermilion"], "mark": C["vermilion"]}}
WAY_NOTE = {"ink": "Ink on transparent, for light backgrounds", "paper": "Paper on transparent, for dark backgrounds",
            "vermilion": "Vermilion on transparent, accent use"}


def add(group, rel, label, note="", preview=None):
    p = OUT / rel
    item = {"group": group, "path": rel, "label": label, "note": note, "bytes": p.stat().st_size}
    if p.suffix == ".png":
        with Image.open(p) as im:
            item["size"] = list(im.size)
    item["preview"] = preview or (rel if p.suffix in (".png", ".svg", ".jpg") else None)
    manifest.append(item)


def logos():
    d = OUT / "logos"
    d.mkdir(parents=True)
    for kind, runs in (("wordmark-ops-desk", wordmark_runs(True)), ("wordmark", wordmark_runs(False))):
        box = padded(runs, 6)
        for way, cols in WAYS.items():
            base = f"fieldwork-{kind}-{way}"
            svg(runs, cols, box, d / f"{base}.svg")
            add("Logos", f"logos/{base}.svg", f"{'Wordmark with Ops desk' if 'ops' in kind else 'Wordmark only'}, {way} (SVG, outlined)", WAY_NOTE[way])
            for n in (1, 2, 4):
                raster(runs, cols, box, 600 * n / box[2]).save(d / f"{base}@{n}x.png", optimize=True)
                add("Logos", f"logos/{base}@{n}x.png", f"{'Wordmark with Ops desk' if 'ops' in kind else 'Wordmark only'}, {way}, {n}x PNG", WAY_NOTE[way],
                    preview=f"logos/{base}@1x.png")
    tiles = {"ink": (C["ink"], C["paper"], C["vermilion-bright"]), "paper": (C["paper"], C["ink"], C["vermilion"]),
             "vermilion": (C["vermilion"], C["paper"], C["ink"])}
    for way, (bg, f, dot) in tiles.items():
        base = f"fieldwork-mark-{way}"
        (d / f"{base}.svg").write_text(mark_svg(bg, f, dot))
        add("Logos", f"logos/{base}.svg", f"Square mark, {way} tile (SVG)", "Use where the wordmark is too small: avatars, app icons")
        for n in (1, 2, 4):
            mark_png(256 * n, bg, f, dot).save(d / f"{base}@{n}x.png", optimize=True)
            add("Logos", f"logos/{base}@{n}x.png", f"Square mark, {way} tile, {n}x PNG", "", preview=f"logos/{base}@1x.png")


F_POLY = [(18, 14), (48, 14), (48, 22), (27, 22), (27, 30), (44, 30), (44, 38), (27, 38), (27, 50), (18, 50)]


def mark_svg(bg, f, dot):
    pts = "M" + "L".join(f"{x} {y}" for x, y in F_POLY) + "Z"
    tile = f'<rect width="64" height="64" fill="{bg}"/>' if bg else ""
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" width="512" height="512"><title>Fieldwork</title>{tile}'
            f'<path d="{pts}" fill="{f}"/><rect x="44" y="42" width="8" height="8" fill="{dot}"/></svg>')


def mark_png(px, bg, f, dot, ss=4):
    S = px * ss / 64
    im = Image.new("RGBA", (px * ss, px * ss), bg or (0, 0, 0, 0))
    dr = ImageDraw.Draw(im)
    dr.polygon([(x * S, y * S) for x, y in F_POLY], fill=f)
    dr.rectangle([44 * S, 42 * S, 52 * S - 1, 50 * S - 1], fill=dot)
    return im.resize((px, px), Image.LANCZOS)


def icons():
    d = OUT / "icons"
    d.mkdir()
    ink = (C["ink"], C["paper"], C["vermilion-bright"])
    for n, px in (("favicon-16.png", 16), ("favicon-32.png", 32), ("apple-touch-icon-180.png", 180), ("icon-192.png", 192), ("icon-512.png", 512)):
        mark_png(px, *ink).save(d / n, optimize=True)
        add("Icons", f"icons/{n}", f"{px} x {px} PNG", "Favicon and app icon")
    mark_png(256, *ink).save(d / "favicon.ico", sizes=[(16, 16), (32, 32), (48, 48)])
    add("Icons", "icons/favicon.ico", "favicon.ico (16, 32, 48)", "Browser tab icon", preview="icons/favicon-32.png")
    (d / "favicon.svg").write_text(mark_svg(*ink))
    add("Icons", "icons/favicon.svg", "favicon.svg", "Scalable browser icon")
    for name, bg, f, dot in (("paper", C["paper"], C["ink"], C["vermilion"]), ("ink", C["ink"], C["paper"], C["vermilion-bright"])):
        im = Image.new("RGBA", (1080, 1080), bg)
        m = mark_png(560, None, f, dot)
        im.paste(m, (260, 260), m)
        im.convert("RGB").save(d / f"avatar-1080-{name}.png", optimize=True)
        add("Icons", f"icons/avatar-1080-{name}.png", f"Social avatar 1080 x 1080, {name} background", "Mark sits inside the centre circle, safe for round crops")


# ---------- social ----------
def font(key, size):
    return ImageFont.truetype(FACES[key].path, size, layout_engine=ImageFont.Layout.RAQM)


BANNERS = [("linkedin-company-1128x191", 1128, 191, (300, 20, 1108, 171), "LinkedIn company cover. Logo overlaps bottom left on mobile."),
           ("linkedin-personal-1584x396", 1584, 396, (600, 40, 1544, 356), "LinkedIn profile banner. Photo covers the bottom left."),
           ("x-header-1500x500", 1500, 500, (420, 70, 1430, 420), "X header. Avatar overlaps bottom left; top and bottom may crop."),
           ("facebook-cover-1640x624", 1640, 624, (220, 100, 1420, 524), "Facebook cover. Keep content in the centre, sides crop on mobile."),
           ("youtube-banner-2560x1440", 2560, 1440, (507, 509, 2053, 932), "YouTube banner. Only the centre 1546 x 423 shows on every device.")]
TAGLINE = "Operations automation for owner-run businesses."


def banner(w, h, safe):
    im = Image.new("RGB", (w, h), C["paper"])
    sx0, sy0, sx1, sy1 = safe
    sw, sh = sx1 - sx0, sy1 - sy0
    runs = wordmark_runs(True)
    box = padded(runs, 0)
    scale = min(sw * 0.62 / box[2], sh * 0.42 / box[3])
    logo = raster(runs, WAYS["ink"], box, scale)
    tf = font("sans", max(14, round(logo.height * 0.32)))
    uf = font("mono", max(11, round(logo.height * 0.2)))
    gap = round(logo.height * 0.38)
    th = tf.getbbox(TAGLINE)[3]
    total = logo.height + gap + th
    y = sy0 + (sh - total) // 2
    im.paste(logo, (sx0, y), logo)
    dr = ImageDraw.Draw(im)
    dr.text((sx0, y + logo.height + gap), TAGLINE, font=tf, fill=C["ink-2"])
    url = "FIELDWORKOPSDESK.COM"
    uw = dr.textlength(url, font=uf)
    dr.text((sx1 - uw, y + logo.height + gap + th - uf.getbbox(url)[3]), url, font=uf, fill=C["vermilion"])
    dr.line([(sx0, y - gap // 2), (sx1, y - gap // 2)], fill=C["ink"], width=max(1, h // 200))
    return im


def social():
    d = OUT / "social"
    (d / "safe-area-guides").mkdir(parents=True)
    for name, w, h, safe, note in BANNERS:
        im = banner(w, h, safe)
        im.save(d / f"{name}.png", optimize=True)
        add("Social", f"social/{name}.png", f"{name.rsplit('-', 1)[0].replace('-', ' ').title()} ({w} x {h})", note)
        g = im.copy()
        dr = ImageDraw.Draw(g)
        x0, y0, x1, y1 = safe
        for i in range(x0, x1, 16):
            dr.line([(i, y0), (min(i + 8, x1), y0)], fill=C["vermilion-bright"], width=2)
            dr.line([(i, y1), (min(i + 8, x1), y1)], fill=C["vermilion-bright"], width=2)
        for j in range(y0, y1, 16):
            dr.line([(x0, j), (x0, min(j + 8, y1))], fill=C["vermilion-bright"], width=2)
            dr.line([(x1, j), (x1, min(j + 8, y1))], fill=C["vermilion-bright"], width=2)
        g.save(d / "safe-area-guides" / f"{name}-guide.png", optimize=True)
        add("Social", f"social/safe-area-guides/{name}-guide.png", f"Safe area guide: {name.rsplit('-', 1)[0].replace('-', ' ')}", "Dashed box shows the safe area")
    (d / "og").mkdir()
    for p in sorted((PUB / "og").glob("*.png")):
        shutil.copy(p, d / "og" / p.name)
        add("Social", f"social/og/{p.name}", f"Share image: {p.stem.replace('-', ' ')} (1200 x 630)", "Used when a page is shared")


# ---------- colours & type ----------
def cmyk(hx):
    r, g, b = (int(hx[i:i + 2], 16) / 255 for i in (1, 3, 5))
    k = 1 - max(r, g, b)
    if k >= 1:
        return (0, 0, 0, 100)
    return tuple(round(v * 100) for v in ((1 - r - k) / (1 - k), (1 - g - k) / (1 - k), (1 - b - k) / (1 - k), k))


def rgb(hx):
    return tuple(int(hx[i:i + 2], 16) for i in (1, 3, 5))


def colours():
    d = OUT / "colours"
    d.mkdir()
    data = [{"name": n, "token": k, "hex": h, "rgb": rgb(h), "cmyk": cmyk(h), "use": u} for n, k, h, u in COLOURS]
    (d / "fieldwork-colours.json").write_text(json.dumps({"note": "CMYK values are converted from screen colours. Ask your printer for a proof.", "colours": data}, indent=2))
    (d / "fieldwork-colours.css").write_text(":root {\n" + "".join(f"  --fw-{c['token']}: {c['hex']};\n" for c in data) + "}\n")
    im = Image.new("RGB", (1600, 140 + 150 * len(data)), C["paper"])
    dr = ImageDraw.Draw(im)
    dr.text((80, 50), "Fieldwork colours", font=font("display", 56), fill=C["ink"])
    for i, c in enumerate(data):
        y = 140 + i * 150
        dr.rectangle([80, y, 300, y + 120], fill=c["hex"], outline=C["rule"])
        dr.text((340, y + 8), c["name"], font=font("sans", 34), fill=C["ink"])
        dr.text((340, y + 56), f"HEX {c['hex']}   RGB {', '.join(map(str, c['rgb']))}   CMYK {', '.join(map(str, c['cmyk']))}", font=font("mono", 24), fill=C["ink-2"])
        dr.text((340, y + 92), c["use"], font=font("sans", 22), fill=C["ink-3"])
    im.save(d / "fieldwork-colour-sheet.png", optimize=True)
    add("Colours", "colours/fieldwork-colour-sheet.png", "Colour sheet (PNG)", "HEX, RGB and CMYK for every brand colour")
    add("Colours", "colours/fieldwork-colours.json", "Colours (JSON)", "For design tools and scripts")
    add("Colours", "colours/fieldwork-colours.css", "Colours (CSS variables)", "Paste into any stylesheet")
    return data


TYPE = [("Gambarino", "display", "Headlines and the wordmark. Always weight 400. Never bold, never italic.", "https://www.fontshare.com/fonts/gambarino",
         "Free for personal and commercial use under the ITF Free Font License (Fontshare)."),
        ("Schibsted Grotesk", "sans", "Body text, buttons and forms. 400 for text, 600 for emphasis.", "https://fonts.google.com/specimen/Schibsted+Grotesk",
         "Free under the SIL Open Font License 1.1."),
        ("IBM Plex Mono", "mono", "Labels, kickers, numbers and the Ops desk mark. Uppercase with wide tracking.", "https://fonts.google.com/specimen/IBM+Plex+Mono",
         "Free under the SIL Open Font License 1.1.")]


def typography():
    d = OUT / "guidelines"
    d.mkdir(exist_ok=True)
    im = Image.new("RGB", (1600, 1100), C["paper"])
    dr = ImageDraw.Draw(im)
    y = 70
    for name, key, use, url, lic in TYPE:
        dr.text((80, y), "OPS DESK" if key == "mono" else name, font=font(key, 30 if key == "mono" else 72), fill=C["vermilion"] if key == "mono" else C["ink"])
        if key == "mono":
            dr.text((80, y + 50), "IBM Plex Mono", font=font("sans", 40), fill=C["ink"])
        dr.text((80, y + 120), "The quick brown fox jumps over the lazy dog. 0123456789", font=font(key, 34), fill=C["ink-2"])
        dr.text((80, y + 175), use, font=font("sans", 26), fill=C["ink"])
        dr.text((80, y + 215), url, font=font("mono", 22), fill=C["vermilion"])
        y += 330
    im.save(d / "fieldwork-type-sheet.png", optimize=True)
    lines = ["Fieldwork typography", "", "Font files are not included. Download them from the official pages below.", ""]
    for name, _, use, url, lic in TYPE:
        lines += [name, f"  Use: {use}", f"  Download: {url}", f"  Licence: {lic}", ""]
    (d / "typography.txt").write_text("\n".join(lines))
    add("Guidelines", "guidelines/fieldwork-type-sheet.png", "Type sheet (PNG)", "Gambarino, Schibsted Grotesk, IBM Plex Mono")
    add("Guidelines", "guidelines/typography.txt", "Typography and font links (TXT)", "Official free download pages and licence notes")


# ---------- guidelines PDF ----------
def guidelines(data):
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.pdfgen import canvas
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont as RLFont
    from reportlab.lib.utils import ImageReader
    for key, rl in (("display", "Gambarino"), ("sans", "Schibsted"), ("mono", "PlexMono"), ("sans600", "Schibsted-600")):
        pdfmetrics.registerFont(RLFont(rl, FACES[key].path))
    W, H = landscape(A4)
    c = canvas.Canvas(str(OUT / "guidelines" / "fieldwork-brand-guidelines.pdf"), pagesize=(W, H))
    c.setTitle("Fieldwork brand guidelines")
    c.setAuthor("Fieldwork")

    def page(n, title):
        c.setFillColor(C["paper"])
        c.rect(0, 0, W, H, fill=1, stroke=0)
        c.setFillColor(C["vermilion"])
        c.setFont("PlexMono", 9)
        c.drawString(48, H - 48, f"NO. {n:02d}   /   FIELDWORK BRAND GUIDELINES")
        c.setFillColor(C["ink"])
        c.setFont("Gambarino", 40)
        c.drawString(48, H - 104, title)
        c.setStrokeColor(C["ink"])
        c.setLineWidth(1)
        c.line(48, H - 122, W - 48, H - 122)

    def text(lines, x, y, size=12, font_name="Schibsted", lead=1.5, colour=None, width=None):
        c.setFont(font_name, size)
        c.setFillColor(colour or C["ink"])
        for ln in lines:
            words, cur = ln.split(" "), ""
            for w_ in words:
                t = (cur + " " + w_).strip()
                if width and c.stringWidth(t, font_name, size) > width:
                    c.drawString(x, y, cur)
                    y -= size * lead
                    cur = w_
                else:
                    cur = t
            c.drawString(x, y, cur)
            y -= size * lead * 1.2
        return y

    def img(rel, x, y, w):
        im = Image.open(OUT / rel)
        h = w * im.height / im.width
        c.drawImage(ImageReader(im), x, y, w, h, mask="auto")
        return h

    page(0, "Fieldwork brand guidelines")
    img("logos/fieldwork-wordmark-ops-desk-ink@4x.png", 48, H / 2 - 40, 420)
    text(["Operations automation for owner-run businesses.", "How to use the Fieldwork name, mark, colours, type and voice."], 48, H / 2 - 90, 14, width=600)
    c.showPage()

    page(1, "Logo")
    c.setFillColor(C["ink"])
    c.rect(W / 2 + 10, H - 400, W / 2 - 58, 200, fill=1, stroke=0)
    img("logos/fieldwork-wordmark-ops-desk-ink@4x.png", 60, H - 330, 330)
    img("logos/fieldwork-wordmark-ops-desk-paper@4x.png", W / 2 + 40, H - 330, 330)
    text(["Primary: the Fieldwork wordmark in Gambarino with the Ops desk mark in IBM Plex Mono, set on the baseline.",
          "Clear space: keep empty space on every side at least the height of the capital F.",
          "Minimum size: wordmark 96 px wide on screen, 25 mm in print. Below that, use the square mark (16 px minimum).",
          "Colourways: ink on light backgrounds, paper on dark backgrounds, vermilion only as an accent."], 48, H - 430, 12, width=W - 96)
    c.showPage()

    page(2, "Logo: do and don't")
    y = text(["Do"], 48, H - 160, 20, "Gambarino")
    y = text(["Use the supplied SVG or PNG files.", "Keep the clear space.", "Use ink or paper versions on plain backgrounds with strong contrast.",
              "Use the square mark for avatars and app icons."], 48, y, 12, width=W / 2 - 80)
    y = text(["Don't"], W / 2, H - 160, 20, "Gambarino")
    text(["Retype the wordmark or set it in another font.", "Make it bold, italic, outlined or shadowed.", "Stretch, rotate or recolour it outside the palette.",
          "Place it on busy photos or low-contrast colours.", "Separate Ops desk from Fieldwork or move it."], W / 2, y, 12, width=W / 2 - 80)
    c.showPage()

    page(3, "Colours")
    for i, col in enumerate(data):
        x = 48 + (i % 3) * ((W - 96) / 3)
        y = H - 230 - (i // 3) * 120
        c.setFillColor(col["hex"])
        c.setStrokeColor(C["rule"])
        c.rect(x, y, 70, 70, fill=1, stroke=1)
        text([col["name"]], x + 84, y + 54, 13, "Schibsted-600")
        text([f"HEX {col['hex']}", f"RGB {', '.join(map(str, col['rgb']))}", f"CMYK {', '.join(map(str, col['cmyk']))}"], x + 84, y + 36, 8.5, "PlexMono", 1.1)
    text(["CMYK values are converted from screen colours. Ask your printer for a proof before a large run."], 48, 60, 10, colour=C["ink-3"])
    c.showPage()

    page(4, "Type")
    y = H - 170
    for name, key, use, url, lic in TYPE:
        c.setFillColor(C["ink"])
        c.setFont({"display": "Gambarino", "sans": "Schibsted", "mono": "PlexMono"}[key], 26)
        c.drawString(48, y, name)
        y = text([use, f"Free download: {url}", lic], 48, y - 24, 11, width=W - 96) - 14
    text(["Gambarino has one weight and no italic. Build hierarchy with size, spacing and the vermilion accent."], 48, y, 11, colour=C["ink-3"])
    c.showPage()

    page(5, "Voice")
    text(["Plain and human. Write the way a capable office manager talks: short sentences, everyday words, no hype.",
          "Specific over grand. Name the task, the hours and the dollars. Estimates are called estimates.",
          "No em dashes or en dashes. Use a full stop, a comma or a colon instead.",
          "No jargon. Say \"chasing unpaid invoices\", not \"accounts receivable workflow optimisation\".",
          "Honest about limits. Say what a tool doesn't do as clearly as what it does."], 48, H - 170, 13, width=W - 96)
    c.showPage()

    page(6, "Image style")
    text(["Real work, real places: workshops, counters, clinics and kitchen tables, in natural light.",
          "Warm, editorial and calm. Paper tones, ink shadows, a small touch of vermilion at most.",
          "No stock handshakes, no glowing robots, no neon gradients.",
          "Plenty of empty space. Let type and numbers lead."], 48, H - 170, 13, width=W - 96)
    c.showPage()
    c.save()
    add("Guidelines", "guidelines/fieldwork-brand-guidelines.pdf", "Brand guidelines (PDF, 7 pages)", "Logo, colours, type, voice and image style")


# ---------- email signature ----------
def signature():
    d = OUT / "email-signature"
    d.mkdir()
    runs = wordmark_runs(True)
    img = raster(runs, WAYS["ink"], padded(runs, 2), 2 * 140 / padded(runs, 2)[2])
    (PUB / "email").mkdir(exist_ok=True)
    img.save(PUB / "email" / "fieldwork-signature@2x.png", optimize=True)
    img.save(d / "fieldwork-signature@2x.png", optimize=True)
    w, h = img.width // 2, img.height // 2
    html = f"""<table cellpadding="0" cellspacing="0" border="0" style="border-collapse:collapse;font-family:Helvetica,Arial,sans-serif;color:{C['ink']};">
  <tr><td style="padding:0 0 8px 0;"><a href="https://fieldworkopsdesk.com" style="text-decoration:none;"><img src="https://fieldworkopsdesk.com/email/fieldwork-signature@2x.png" width="{w}" height="{h}" alt="Fieldwork Ops desk" style="display:block;border:0;width:{w}px;height:{h}px;"></a></td></tr>
  <tr><td style="padding:8px 0 0 0;border-top:1px solid {C['rule']};font-size:13px;line-height:20px;">
    <span style="color:{C['ink-2']};">Operations automation for owner-run businesses</span><br>
    <a href="mailto:hello@fieldworkopsdesk.com" style="color:{C['ink']};text-decoration:none;">hello@fieldworkopsdesk.com</a>
    <span style="color:{C['rule']};">&nbsp;|&nbsp;</span>
    <a href="https://fieldworkopsdesk.com" style="color:{C['vermilion']};text-decoration:none;">fieldworkopsdesk.com</a><br>
    <a href="https://fieldworkopsdesk.com/contact" style="color:{C['vermilion']};font-size:12px;letter-spacing:1px;text-transform:uppercase;font-family:'Courier New',monospace;text-decoration:none;">Book a 20-minute discovery call</a>
  </td></tr>
</table>
"""
    (d / "signature.html").write_text(html)
    (d / "gmail-steps.txt").write_text("\n".join([
        "Add the Fieldwork signature in Gmail", "",
        "1. In the Brand kit page, press Copy signature.",
        "2. In Gmail, open Settings (the gear), then See all settings.",
        "3. On the General tab, scroll to Signature and press Create new. Name it Fieldwork.",
        "4. Click in the signature box and paste (Ctrl+V or Cmd+V). Don't use paste as plain text.",
        "5. Under Signature defaults, choose Fieldwork for new emails and for replies, for hello@fieldworkopsdesk.com.",
        "6. Scroll down and press Save Changes. Send yourself a test email.", "",
        "The logo loads from fieldworkopsdesk.com/email/fieldwork-signature@2x.png, so it appears once the site is live."]))
    add("Email signature", "email-signature/signature.html", "Email signature (HTML)", "For hello@fieldworkopsdesk.com")
    add("Email signature", "email-signature/fieldwork-signature@2x.png", "Signature logo (PNG)", "Hosted on the public site for email clients")
    add("Email signature", "email-signature/gmail-steps.txt", "Gmail setup steps (TXT)", "")


def check_text():
    bad = [p for p in OUT.rglob("*") if p.suffix in (".txt", ".html", ".json", ".css", ".svg") and any(ch in p.read_text() for ch in "\u2013\u2014")]
    bad += [m["label"] for m in manifest if any(ch in m["label"] + m["note"] for ch in "\u2013\u2014")]
    assert not bad, bad
    assert not any("emergent" in p.read_text().lower() for p in OUT.rglob("*") if p.suffix in (".txt", ".html", ".json", ".css", ".svg"))


def zip_all():
    z = OUT / "fieldwork-brand-kit.zip"
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
        for m in manifest:
            zf.write(OUT / m["path"], f"fieldwork-brand-kit/{m['path']}")
        zf.writestr("fieldwork-brand-kit/README.txt", "Fieldwork brand kit\n\nFolders: logos, icons, social, colours, guidelines, email-signature.\n"
                    "Fonts are not included. See guidelines/typography.txt for the official free download pages.\n")
    return z


if __name__ == "__main__":
    FACES = {"display": Face(ttf("gambarino-normal-400")), "mono": Face(ttf("ibm-plex-mono-normal-400")),
             "sans": Face(ttf("schibsted-grotesk-normal-400-800", 400)), "sans600": Face(ttf("schibsted-grotesk-normal-400-800", 600))}
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    logos()
    icons()
    social()
    data = colours()
    typography()
    guidelines(data)
    signature()
    check_text()
    z = zip_all()
    (OUT / "manifest.json").write_text(json.dumps({"files": manifest, "zip_bytes": z.stat().st_size}, indent=1))
    print(len(manifest), "files;", z.stat().st_size // 1024, "KB zip")
