#!/usr/bin/env python3
"""
subs.py — build build/subs.ass from build/timeline.json.

Two hard rules learned the hard way on this project:
 1. ASS colours are &HAABBGGRR (blue-green-red), NOT RGB. Writing RGB turns
    the gold #D9B65E into light blue.
 2. Spacing MUST be 0 on any style that renders Arabic. A non-zero Spacing
    makes libass disconnect and reverse the Arabic glyphs (it looked like a
    broken font, it was the spacing).
Latin-only lines (the photo credits) get their own style with its own
Dialogue lines so the text direction stays LTR and "(CC0)" keeps its brackets.
"""
import json
import re

CFG = json.load(open("config.json", encoding="utf-8"))
TL = json.load(open("build/timeline.json", encoding="utf-8"))

# a new episode is a new script.json: its own title/subtitle win over config.json
try:
    _S = json.load(open("script.json", encoding="utf-8"))
except OSError:
    _S = {}
for _k in ("title", "subtitle", "endline", "channel"):
    if _k in _S:
        CFG[_k] = _S[_k]
if "title" in _S and "subtitle" not in _S:
    CFG["subtitle"] = ""

W, H = CFG["w"], CFG["h"]
INTRO, END = TL["intro"], TL["endcard"]
TOTAL = TL["total"]


def ts(t):
    """seconds -> h:mm:ss.cc"""
    h = int(t // 3600)
    m = int((t % 3600) // 60)
    s = t % 60
    return f"{h:d}:{m:02d}:{s:05.2f}"


def wrap(text, width=33):
    lines, cur = [], ""
    for w in text.split():
        if len(cur) + len(w) + 1 <= width or not cur:
            cur = (cur + " " + w).strip()
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def chunk(text, maxlen=58):
    """Split on punctuation so one card never carries more than ~2-3 lines,
    then time each piece in proportion to its character count."""
    parts = [p.strip() for p in re.split(r"(?<=[،…\.])\s+", text) if p.strip()]
    out, cur = [], ""
    for p in parts:
        if not cur:
            cur = p
        elif len(cur) + 1 + len(p) <= maxlen:
            cur = cur + " " + p
        else:
            out.append(cur)
            cur = p
    if cur:
        out.append(cur)
    res = []
    for c in out:
        if len(c) <= maxlen + 12:
            res.append(c)
            continue
        t = ""
        for w in c.split():
            if len(t) + 1 + len(w) <= maxlen or not t:
                t = (t + " " + w).strip()
            else:
                res.append(t)
                t = w
        if t:
            res.append(t)
    return res


STYLES = [
    "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
    "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, "
    "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",

    # narration: white on a solid dark box (BorderStyle 3), Spacing 0
    "Style: Sub,Noto Naskh Arabic,47,&H00FFFFFF,&H000000FF,&H00141414,&H00000000,"
    "0,0,0,0,100,100,0,0,3,10,0,2,60,60,215,1",
    # channel watermark, top centre
    "Style: Mark,Noto Naskh Arabic,34,&H0061A9C9,&H000000FF,&H00101010,&H80000000,"
    "0,0,0,0,100,100,0,0,1,1.8,1.0,8,0,0,58,1",
    # intro title / end card title: gold #D9B65E -> &H005EB6D9
    "Style: Title,Noto Kufi Arabic,104,&H005EB6D9,&H000000FF,&H00081420,&HC0000000,"
    "0,0,0,0,100,100,0,0,1,4.0,2.5,5,60,60,0,1",
    "Style: TitleSub,Noto Naskh Arabic,54,&H00E0ECF2,&H000000FF,&H00081420,&HC0000000,"
    "0,0,0,0,100,100,0,0,1,3.0,2.0,5,60,60,0,1",
    "Style: End,Noto Kufi Arabic,86,&H005EB6D9,&H000000FF,&H00040C14,&HC0000000,"
    "0,0,0,0,100,100,0,0,1,3.6,2.2,5,60,60,0,1",
    "Style: Small,Noto Naskh Arabic,22,&H00CEDAE2,&H000000FF,&H00040C14,&H88000000,"
    "0,0,0,0,100,100,0,0,1,1.2,0,5,80,80,0,1",
    # Latin only (credits) - keeps its own bidi context, so brackets stay put
    "Style: Credit,Noto Sans,20,&H00CEDAE2,&H000000FF,&H00040C14,&H88000000,"
    "0,0,0,0,100,100,0,0,1,1.2,0,5,60,60,0,1",
    # the black strip the credits sit on (last 8% of the frame)
    "Style: Bar,Noto Sans,20,&H00000000,&H000000FF,&H00000000,&H00000000,"
    "0,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1",
]

L = ["[Script Info]", "ScriptType: v4.00+", f"PlayResX: {W}", f"PlayResY: {H}",
     "WrapStyle: 2", "ScaledBorderAndShadow: yes", "YCbCr Matrix: TV.709", "",
     "[V4+ Styles]"] + STYLES + [
     "", "[Events]",
     "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"]

# intro
L.append(f"Dialogue: 1,{ts(0.25)},{ts(INTRO + 0.2)},Title,,0,0,0,,"
         f"{{\\fad(300,250)\\pos(540,820)}}{CFG['title']}")
L.append(f"Dialogue: 1,{ts(0.65)},{ts(INTRO + 0.2)},TitleSub,,0,0,0,,"
         f"{{\\fad(350,250)\\pos(540,950)}}{CFG['subtitle']}")
# watermark for the whole body
L.append(f"Dialogue: 2,{ts(INTRO + 0.3)},{ts(TOTAL - END + 0.2)},Mark,,0,0,0,,"
         f"{{\\fad(400,300)}}{CFG['channel']}")

# narration subtitles
for seg in TL["segments"]:
    pieces = chunk(seg["text"])
    tot = sum(len(x) for x in pieces)
    t = seg["start"]
    for k, piece in enumerate(pieces):
        d = (seg["end"] - seg["start"]) * len(piece) / tot
        e = seg["end"] if k == len(pieces) - 1 else t + d
        body = "\\N".join(wrap(piece, 33))
        L.append(f"Dialogue: 3,{ts(t)},{ts(e)},Sub,,0,0,0,,{{\\fad(120,120)}}{body}")
        t = e

# end card
e0 = TOTAL - END + 0.25
L.append(f"Dialogue: 4,{ts(e0)},{ts(TOTAL)},End,,0,0,0,,"
         f"{{\\fad(400,300)\\pos(540,860)}}{CFG['channel']}")
L.append(f"Dialogue: 4,{ts(e0 + 0.2)},{ts(TOTAL)},TitleSub,,0,0,0,,"
         f"{{\\fad(400,300)\\pos(540,990)}}{CFG.get('endline', '')}")
# the photo credits sit on a black strip in the last 8% of the frame
BAR_Y = int(H * 0.92)
L.append(f"Dialogue: 4,{ts(e0 + 0.3)},{ts(TOTAL)},Bar,,0,0,0,,"
         f"{{\\an7\\pos(0,{BAR_Y})\\p1\\c&H000000&\\alpha&H66&\\fad(400,0)}}"
         f"m 0 0 l {W} 0 l {W} {H - BAR_Y} l 0 {H - BAR_Y}")
L.append(f"Dialogue: 5,{ts(e0 + 0.35)},{ts(TOTAL)},Small,,0,0,0,,"
         f"{{\\fad(500,300)\\pos(540,{BAR_Y + 26})}}الصور:")
L.append(f"Dialogue: 5,{ts(e0 + 0.4)},{ts(TOTAL)},Credit,,0,0,0,,"
         f"{{\\fad(500,300)\\pos(540,{BAR_Y + 60})}}The Metropolitan Museum of Art (CC0)")
L.append(f"Dialogue: 5,{ts(e0 + 0.45)},{ts(TOTAL)},Credit,,0,0,0,,"
         f"{{\\fad(500,300)\\pos(540,{BAR_Y + 94})}}"
         f"Wikimedia Commons: V. Argenberg (CC BY 4.0) · Ismoon (CC BY-SA 4.0)")

open("build/subs.ass", "w", encoding="utf-8").write("\n".join(L) + "\n")
print(f"wrote build/subs.ass ({len(L)} lines, {TOTAL:.2f}s total)")
