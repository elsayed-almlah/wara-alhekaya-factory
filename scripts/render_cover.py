#!/usr/bin/env python3
"""رسم غلاف الفيديو (1080x1920) بعنوان عربي متشكّل صح."""
import os, sys
from PIL import Image, ImageDraw, ImageFont
import arabic_reshaper
from bidi.algorithm import get_display

W, H = 1080, 1920
out_path = sys.argv[1] if len(sys.argv) > 1 else "work/cover.png"
title = os.environ.get("TITLE", "اختبار مصنع الفيديو")
episode = os.environ.get("EPISODE", "test-001")

FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/kacst/KacstOne.ttf",
    "/usr/share/fonts/truetype/kacst/KacstTitle.ttf",
    "/usr/share/fonts/truetype/amiri/Amiri-Bold.ttf",
    "/usr/share/fonts/truetype/amiri/Amiri-Regular.ttf",
    "/usr/share/fonts/truetype/noto/NotoNaskhArabic-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoNaskhArabic-Regular.ttf",
    "/usr/share/fonts/opentype/noto/NotoNaskhArabic-Regular.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
]

def font(size):
    for p in FONT_CANDIDATES:
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size), p
            except Exception:
                continue
    return ImageFont.load_default(), "default"

def ar(txt):
    return get_display(arabic_reshaper.reshape(txt))

img = Image.new("RGB", (W, H), (15, 23, 42))
d = ImageDraw.Draw(img)
# تدرج لوني بسيط
for y in range(H):
    t = y / H
    r = int(15 + (30 - 15) * t)
    g = int(23 + (58 - 23) * t)
    b = int(42 + (95 - 42) * t)
    d.line([(0, y), (W, y)], fill=(r, g, b))

# إطار
d.rounded_rectangle([60, 300, W - 60, H - 300], radius=48, outline=(51, 65, 85), width=4)

f_title, path_used = font(92)
f_ep, _ = font(58)
f_small, _ = font(40)
print("font:", path_used)

def center(text, f, y, fill):
    t = ar(text)
    bbox = d.textbbox((0, 0), t, font=f)
    d.text(((W - (bbox[2] - bbox[0])) / 2 - bbox[0], y), t, font=f, fill=fill)

center(title, f_title, 700, (248, 250, 252))
center(f"الحلقة {episode}", f_ep, 880, (148, 163, 184))
center("مصنع الفيديو - GitHub Actions", f_small, 1500, (100, 116, 139))

img.save(out_path, "PNG")
print("saved:", out_path, img.size)
