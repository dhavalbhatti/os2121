#!/usr/bin/env python3
"""Regenerate the included UI glyphs and metallic logo from the approved desktop asset."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
import json, math

base = Path(__file__).resolve().parent
font = "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"
chars = "".join(chr(x) for x in [*range(32, 127), *range(160, 256), 0x2022, 0x2026, 0x2190, 0x2192])
pages = {}
for size in (16, 24, 40, 72):
    face = ImageFont.truetype(font, size)
    cell = int(size * 1.5)
    image = Image.new("L", (cell * 16, cell * math.ceil(len(chars) / 16)))
    canvas = ImageDraw.Draw(image)
    glyphs = {}
    for i, ch in enumerate(chars):
        l, t, r, b = face.getbbox(ch, anchor="lt")
        left, top, right, bottom = face.getbbox(ch, anchor="ls")
        x, y = i % 16 * cell+2, i // 16 * cell+2
        canvas.text((x-left, y-top), ch, fill=255, font=face, anchor="ls")
        glyphs[ch] = [x, y, max(0,right-left), max(0,bottom-top), left, top, round(face.getlength(ch)*64)]
    image.save(base/f"glyphs-{size}.png", optimize=True)
    pages[str(size)] = glyphs
(base/"glyphs.json").write_text(json.dumps(pages, separators=(",",":")), encoding="utf-8")
src = base.parents[2] / "packages/shell/usr/share/os2121/shell/magnesium.webp"
Image.open(src).convert("RGBA").save(base/"magnesium.png", optimize=True)
