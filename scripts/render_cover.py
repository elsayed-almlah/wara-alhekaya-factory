#!/usr/bin/env python3
"""رسم غلاف الفيديو (1080x1920) بعنوان عربي متشكّل صح."""
import os, sys, subprocess
from PIL import Image, ImageDraw, ImageFont
import arabic_reshaper
from bidi.algorithm import get_display

W, H = 1080, 1920
out_path = sys.argv[1] if len(sys.argv) > 1 else "work/cover.png"
title = os.environ.get("TITLE", "اختبار مصنع الفيديو")
episode = os.environ.get("EPISODE", "test-001")

# اكتشاف الخطوط عبر fontconfig بدل مسارات ثابتة
FAMILIES = [
    "Noto Naskh Arabic:bold", "Noto Naskh Arabic",
    "KacstOne", "KacstTitle",
    "Amiri:bold", "Amiri",
    "Noto Sans Arabic:bold", "Noto Sans Arabic",
    "DejaVu Sans",
]
FONT_CANDIDATES = []
for fam in FAMILIES:
    try:
        p = subprocess.run(["fc-match", "-f", "%{file}", fam], capture_output=True, text=True, timeout=15).stdout.strip()
    except Exception:
        p = ""
    if p and os.path.exists(p) and p not in FONT_CANDIDATES:
        FONT_CANDIDATES.append(p)
for root, _dirs, names in os.walk("/usr/share/fonts"):
    for n in names:
        if n.lower().endswith((".ttf", ".otf")) and any(k in n.lower() for k in ("arab", "kacst", "amiri", "naskh")):
            fp = os.path.join(root, n)
            if fp not in FONT_CANDIDATES:
                FONT_CANDIDATES.append(fp)

def font(size):
    for p in FONT_CANDIDATES:
        try:
            return ImageFont.truetype(p, size), p
        except Exception:
            continue
    return ImageFont.load_default(), "default"

def ar(txt):
    return get_display(arabic_reshaper.reshape(txt))

img = Image.new("RGB", (W, H), (15, 23, 42))
d = ImageDraw.Draw(img)
for y in range(H):
    t = y / H
    d.line([(0, y), (W, y)], fill=(int(15 + 15 * t), int(23 + 35 * t), int(42 + 53 * t)))

d.rounded_rectangle([60, 300, W - 60, H - 300], radius=48, outline=(51, 65, 85), width=4)

f_title, path_used = font(92)
f_ep, _ = font(58)
f_small, _ = font(40)
print("font:", path_used, "| candidates:", len(FONT_CANDIDATES))

def center(text, f, y, fill):
    t = ar(text)
    bbox = d.textbbox((0, 0), t, font=f)
    d.text(((W - (bbox[2] - bbox[0])) / 2 - bbox[0], y), t, font=f, fill=fill)

center(title, f_title, 700, (248, 250, 252))
center("الحلقة " + str(episode), f_ep, 880, (148, 163, 184))
center("مصنع الفيديو - GitHub Actions", f_small, 1500, (100, 116, 139))

img.save(out_path, "PNG")
print("saved:", out_path, img.size)
