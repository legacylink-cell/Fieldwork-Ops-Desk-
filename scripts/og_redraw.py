"""Redraw the headline and footer of an existing OG card, keeping its logo, kicker and frame."""
import sys
from PIL import Image, ImageDraw, ImageFont

PAPER, INK, VERM, GREY = (243, 238, 228), (20, 19, 18), (229, 72, 43), (70, 68, 64)


def redraw(path, lines, footer):
    im = Image.open(path).convert("RGB")
    d = ImageDraw.Draw(im)
    d.rectangle([40, 230, 1160, 590], fill=PAPER)
    size = 94
    while True:
        big = ImageFont.truetype("/app/backend/assets/fonts/Gambarino-Regular.ttf", size)
        if max(sum(d.textlength(w, font=big) for w, _ in ln) for ln in lines) <= 1010:
            break
        size -= 2
    sans = ImageFont.truetype("/app/backend/assets/fonts/SchibstedGrotesk-Regular.ttf", 23)
    mono = ImageFont.truetype("/app/backend/assets/fonts/IBMPlexMono-Regular.ttf", 16)
    y = 455
    for line in lines[::-1]:
        x = 94
        for word, accent in line:
            d.text((x, y), word, font=big, fill=VERM if accent else INK, anchor="ls")
            x += d.textlength(word, font=big)
        y -= int(size * 1.06)
    d.rectangle([94, 498, 1106, 499], fill=INK)
    d.text((94, 543), footer, font=sans, fill=GREY, anchor="ls")
    dom = "fieldworkopsdesk.com"
    x = 1106 - sum(d.textlength(c, font=mono) + 1.6 for c in dom) + 1.6
    for c in dom:
        d.text((x, 543), c, font=mono, fill=INK, anchor="ls")
        x += d.textlength(c, font=mono) + 1.6
    im.save(path, optimize=True)


if __name__ == "__main__":
    redraw("/app/frontend/public/og/automations.png", [[("Ready-made tools.", False)], [("Monthly, ", False), ("no setup fee.", True)]],
           "Set it up yourself free, or we do it for you.")
    redraw("/app/frontend/public/og/pricing.png", [[("Every tool ", False), ("on its own.", True)], [("Monthly, no setup fee.", False)]],
           "Set it up yourself free, or we do it for you. 14-day free trial.")
