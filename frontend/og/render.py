"""Render branded 1200x630 Open Graph images from og/template.html with headless Chrome.

Re-run after changing og/config.json (e.g. the headline font picked on /type):
    python3 frontend/og/render.py
"""
import json
import subprocess
import tempfile
from pathlib import Path
from PIL import Image

HERE = Path(__file__).resolve().parent
PUBLIC = HERE.parent / "public"
OUT = PUBLIC / "og"
CHROME = "google-chrome"


def main():
    cfg = json.loads((HERE / "config.json").read_text())
    font = cfg["headline_font"]
    tpl = (HERE / "template.html").read_text()
    OUT.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        for img in cfg["images"]:
            css = font["css"] if font["css"].startswith("http") else (HERE / font["css"]).resolve().as_uri()
            html = (tpl.replace("{{FONT_CSS}}", css)
                    .replace("{{FONTS_DIR}}", (PUBLIC / "fonts").as_uri())
                    .replace("{{HEADLINE}}", font["family"]).replace("{{WEIGHT}}", str(font["weight"])).replace("{{EM_STYLE}}", font.get("em_style", "italic"))
                    .replace("{{TRACKING}}", font["letter_spacing"]).replace("{{KICKER}}", img["kicker"])
                    .replace("{{HEADLINE_TEXT}}", img["headline"]).replace("{{FOOT}}", img["foot"])
                    .replace("{{DOMAIN}}", cfg["domain"]))
            page = Path(tmp) / f"{img['slug']}.html"
            page.write_text(html)
            shot = Path(tmp) / f"{img['slug']}.png"
            subprocess.run([CHROME, "--headless=new", "--no-sandbox", "--disable-gpu", "--hide-scrollbars",
                            "--force-device-scale-factor=1", "--window-size=1200,630", "--virtual-time-budget=4000",
                            f"--screenshot={shot}", page.as_uri()], check=True, capture_output=True, timeout=60)
            im = Image.open(shot).convert("RGB").crop((0, 0, 1200, 630))
            dest = OUT / f"{img['slug']}.png"
            im.quantize(colors=128, method=Image.Quantize.MEDIANCUT).save(dest, optimize=True)
            print(dest.relative_to(PUBLIC.parent), f"{dest.stat().st_size // 1024}KB")


if __name__ == "__main__":
    main()
