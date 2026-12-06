#!/usr/bin/env python3
"""غلاف الفيديو (1080x1920): عنوان عربي متشكّل صح + نص لاتيني في نفس السطر."""
import os, sys, subprocess
from PIL import Image, ImageDraw, ImageFont, features

W, H = 1080, 1920
out_path = sys.argv[1] if len(sys.argv) > 1 else "work/cover.png"
title = os.environ.get("TITLE", "اختبار مصنع الفيديو")
episode = os.environ.get("EPISODE", "test-001")
footer = os.environ.get("FOOTER", "مصنع الفيديو")

HAS_RAQM = bool(features.check("raqm"))
print("raqm:", HAS_RAQM)
if not HAS_RAQM:
    import arabic_reshaper
    from bidi.algorithm import get_display


def fc(fam):
    try:
        p = subprocess.run(["fc-match", "-f", "%{file}", fam], capture_output=True, text=True, timeout=15).stdout.strip()
    except Exception:
        return ""
    return p if p and os.path.exists(p) else ""


def pick_arabic():
    for fam in ("Noto Naskh Arabic:bold", "Noto Naskh Arabic", "KacstOne", "Amiri:bold", "Amiri",
                "Noto Sans Arabic:bold", "Noto Sans Arabic"):
        p = fc(fam)
        if p and any(k in p.lower() for k in ("noto", "kacst", "amiri")):
            return p
    for root, _d, names in os.walk("/usr/share/fonts"):
        for n in names:
            if n.lower().endswith((".ttf", ".otf")) and any(k in n.lower() for k in ("arab", "naskh", "kacst", "amiri")):
                return os.path.join(root, n)
    return ""


def pick_latin():
    for fam in ("DejaVu Sans:bold", "DejaVu Sans", "Liberation Sans:bold", "Liberation Sans"):
        p = fc(fam)
        if p and any(k in p.lower() for k in ("dejavu", "liberation")):
            return p
    return fc("DejaVu Sans:bold")


AR_PATH = pick_arabic() or pick_latin()
LA_PATH = pick_latin() or AR_PATH
print("arabic font:", AR_PATH)
print("latin font: ", LA_PATH)

AR_BLOCKS = ((0x0600, 0x06FF), (0x0750, 0x077F), (0x08A0, 0x08FF),
             (0xFB50, 0xFDFF), (0xFE70, 0xFEFF))


def is_ar(ch):
    o = ord(ch)
    return any(a <= o <= b for a, b in AR_BLOCKS)


def fnt(path, size):
    try:
        return ImageFont.truetype(path, size)
    except Exception:
        return ImageFont.load_default()


def build(text, size):
    """مقاطع جاهزة للرسم من الشمال لليمين: (نوع, نص, خط, اتجاه)."""
    fa, fl = fnt(AR_PATH, size), fnt(LA_PATH, size)
    if HAS_RAQM:
        runs = []
        for word in text.split():
            kind = "ar" if is_ar(word[0]) else "la"
            if runs and runs[-1][0] == kind:
                runs[-1][1].append(word)
            else:
                runs.append([kind, [word]])
        runs = runs[::-1]  # سطر عربي: آخر مقطع هو الأول من الشمال
        return [(kind, " ".join(words), fa if kind == "ar" else fl,
                 "rtl" if kind == "ar" else "ltr") for kind, words in runs]
    visual = get_display(arabic_reshaper.reshape(text))
    runs = []
    for ch in visual:
        kind = "ar" if is_ar(ch) else "la"
        if runs and (runs[-1][0] == kind or ch.isspace()):
            runs[-1][1] += ch
        else:
            runs.append([kind, ch])
    return [(kind, seg, fa if kind == "ar" else fl, None) for kind, seg in runs]


def width_of(parts):
    tot = 0.0
    for i, (_kind, seg, f, direction) in enumerate(parts):
        kw = {"direction": direction} if direction else {}
        tot += f.getlength(seg, **kw)
        if i:
            tot += f.getlength(" ")
    return tot


def fit(text, size, maxw):
    while size > 20:
        parts = build(text, size)
        if width_of(parts) <= maxw:
            return parts
        size -= 4
    return build(text, size)


img = Image.new("RGB", (W, H), (15, 23, 42))
d = ImageDraw.Draw(img)
for y in range(H):
    t = y / H
    d.line([(0, y), (W, y)], fill=(int(15 + 15 * t), int(23 + 35 * t), int(42 + 53 * t)))
d.rounded_rectangle([60, 300, W - 60, H - 300], radius=48, outline=(51, 65, 85), width=4)


def draw_line(text, size, y, fill):
    parts = fit(text, size, W - 200)
    total = width_of(parts)
    x = (W - total) / 2
    for i, (_kind, seg, f, direction) in enumerate(parts):
        if i:
            x += f.getlength(" ")
        kw = {"direction": direction} if direction else {}
        d.text((x, y), seg, font=f, fill=fill, **kw)
        x += f.getlength(seg, **kw)


draw_line(title, 96, 660, (248, 250, 252))
draw_line("الحلقة " + str(episode), 62, 860, (148, 163, 184))
draw_line(footer, 44, 1500, (100, 116, 139))

img.save(out_path, "PNG")
print("saved:", out_path, img.size)
