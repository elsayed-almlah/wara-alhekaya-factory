#!/usr/bin/env python3
"""
build_long.py — the long-form (10 min, 1920x1080) episode builder.

Same shape as the shorts pipeline but built for a documentary:
  * one scene per IMAGE (an image can cover several sentences)
  * English subtitles burned in
  * narration laid on the timeline sentence by sentence

Steps (run them separately so a crash does not lose work):
  trim      build/tts/sNN.wav  -> build/trim/sNN.wav + build/timeline.json
  scenes    img/*.jpg          -> build/scenes/scNN.jpg (1920x1080)
  clips     one mp4 per scene with a slow zoom/pan
  concat    build/clips/*.mp4  -> build/video_raw.mp4
  narration build/trim/*.wav   -> build/narration.wav
  mix       narration loudnorm -> build/mix.wav
  subs      build/subs.ass (English)
  video     burn subs, mux audio, delivery

Usage: python3 build_long.py all
       python3 build_long.py clips 0 10      # slice of the clips
"""
import json
import os
import re
import subprocess
import sys
import wave

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

W, H, FPS = 1920, 1080, 30
SR = 48000
INTRO, ENDCARD, GAP = 4.0, 8.0, 0.35
FONTS = "/usr/share/fonts/truetype/noto"

SCRIPT = json.load(open("script.json", encoding="utf-8"))
SENT = SCRIPT["sentences"]
EN = json.load(open("en.json", encoding="utf-8"))["en"]
assert len(SENT) == len(EN), "script and english must have the same length"


def run(args):
    subprocess.run(args, check=True)


def dur(path):
    return float(subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", path], capture_output=True, text=True, check=True
    ).stdout.strip())


# ------------------------------------------------------------------ images
def image_groups():
    """[(file, first_sentence, last_sentence)] in images.md order."""
    rows = []
    for line in open("images.md", encoding="utf-8"):
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if len(cells) < 3 or not cells[0].isdigit():
            continue
        name, segs = cells[1], cells[2]
        m = re.match(r"^(\d+)\s*(?:-\s*(\d+))?$", segs)
        if not m:
            continue
        a = int(m.group(1))
        b = int(m.group(2) or a)
        rows.append({"file": name, "a": a, "b": b})
    rows.sort(key=lambda r: r["a"])
    return rows


# ---------------------------------------------------------------- timeline
def step_trim():
    os.makedirs("build/trim", exist_ok=True)
    durs = []
    for i in range(1, len(SENT) + 1):
        src = "build/tts/s%02d.wav" % i
        dst = "build/trim/s%02d.wav" % i
        with wave.open(src) as w:
            a = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16) \
                .astype(np.float32) / 32768
        idx = np.where(np.abs(a) > 0.006)[0]
        if len(idx) == 0:
            s, e = 0, len(a)
        else:
            s = max(0, idx[0] - int(0.06 * SR))
            e = min(len(a), idx[-1] + int(0.06 * SR))
        a = a[s:e]
        with wave.open(dst, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(SR)
            w.writeframes((np.clip(a, -1, 1) * 32767).astype(np.int16).tobytes())
        durs.append(round(len(a) / SR, 3))
        if i % 10 == 0:
            print("  trimmed", i, flush=True)

    t = INTRO
    segs = []
    for i, d in enumerate(durs):
        segs.append({"i": i + 1, "start": round(t, 3), "end": round(t + d, 3),
                     "dur": d, "text": SENT[i], "en": EN[i]})
        t += d + GAP
    total = round(t - GAP + ENDCARD, 3)

    groups = image_groups()
    scenes = []
    for k, g in enumerate(groups):
        first = segs[g["a"] - 1]
        last = segs[g["b"] - 1]
        start = INTRO if k == 0 else round(first["start"] - GAP / 2, 3)
        end = round(total - ENDCARD, 3) if k == len(groups) - 1 else \
            round(segs[groups[k + 1]["a"] - 1]["start"] - GAP / 2, 3)
        scenes.append({"img": g["file"], "start": start, "end": end,
                       "dur": round(end - start, 3), "a": g["a"], "b": g["b"]})

    json.dump({"segments": segs, "scenes": scenes, "total": total,
               "intro": INTRO, "endcard": ENDCARD},
              open("build/timeline.json", "w"), ensure_ascii=False, indent=1)
    print("  total %.2fs  %d scenes  %d sentences" % (total, len(scenes), len(segs)))


# ------------------------------------------------------------------ scenes
def _cover(im, w, h):
    s = max(w / im.width, h / im.height)
    im2 = im.resize((max(1, int(im.width * s + .5)), max(1, int(im.height * s + .5))),
                    Image.LANCZOS)
    x, y = (im2.width - w) // 2, (im2.height - h) // 2
    return im2.crop((x, y, x + w, y + h))


def _fit(im, w, h):
    s = min(w / im.width, h / im.height)
    return im.resize((max(1, int(im.width * s + .5)), max(1, int(im.height * s + .5))),
                     Image.LANCZOS)


def _grade(im):
    im = ImageEnhance.Contrast(im).enhance(1.06)
    im = ImageEnhance.Color(im).enhance(1.05)
    a = np.asarray(im).astype(np.float32)
    a[..., 0] *= 1.02
    a[..., 2] *= 0.98
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))


def _post(c):
    """vignette + a soft gradient at the bottom so the subtitles always read."""
    a = np.asarray(c).astype(np.float32)
    yy, xx = np.mgrid[0:H, 0:W]
    r = np.sqrt(((xx - W / 2) / (W * .78)) ** 2 + ((yy - H * .45) / (H * .80)) ** 2)
    a *= np.clip(1 - 0.30 * np.clip(r - .60, 0, None) / .55, .70, 1)[..., None]
    g = np.clip((yy - H * .70) / (H * .30), 0, 1) ** 1.6 * .62
    a *= (1 - g)[..., None]
    g2 = np.clip((H * .12 - yy) / (H * .12), 0, 1) ** 1.4 * .35
    a *= (1 - g2)[..., None]
    a += np.random.normal(0, 1.4, (H, W, 1))
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))


def _scene(src, dst, layout):
    im = Image.open(src).convert("RGB")
    if layout == "cover":
        base = _grade(_cover(im, W, H))
    else:
        bg = _cover(im, W, H).filter(ImageFilter.GaussianBlur(34))
        bg = ImageEnhance.Brightness(bg).enhance(.42)
        bg = ImageEnhance.Color(bg).enhance(1.1)
        fg = _grade(_fit(im, int(W * .86), int(H * .80)))
        sh = Image.new("RGB", (fg.width + 60, fg.height + 60), (0, 0, 0))
        mask = Image.new("L", sh.size, 0)
        ImageDraw.Draw(mask).rounded_rectangle(
            [30, 30, fg.width + 29, fg.height + 29], radius=16, fill=190)
        mask = mask.filter(ImageFilter.GaussianBlur(16))
        x0 = (W - sh.width) // 2 + 6
        y0 = (H - fg.height) // 2 - int(H * .03)
        bg.paste(sh, (x0 + 8, y0 + 10), mask)
        bg.paste(fg, (x0, y0))
        base = bg
    _post(base).save(dst, quality=94, subsampling=1)


def _plate(title_lines=False):
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    r = np.sqrt(((xx - W / 2) / W) ** 2 + ((yy - H * .44) / H) ** 2)
    b = np.zeros((H, W, 3), np.float32)
    k = np.clip(r * 2, 0, 1)
    b[..., 0], b[..., 1], b[..., 2] = 26 - 16 * k, 18 - 12 * k, 12 - 8 * k
    im = Image.fromarray(np.clip(b + np.random.normal(0, 2.0, (H, W, 1)), 0, 255)
                         .astype(np.uint8))
    d = ImageDraw.Draw(im)
    d.rectangle([48, 48, W - 48, H - 48], outline=(150, 116, 60), width=3)
    d.rectangle([62, 62, W - 62, H - 62], outline=(90, 70, 38), width=1)
    return _post(im)


def step_scenes():
    os.makedirs("build/scenes", exist_ok=True)
    tl = json.load(open("build/timeline.json"))
    for i, s in enumerate(tl["scenes"], 1):
        layout = "cover" if i % 2 else "frame"
        _scene("img/" + s["img"], "build/scenes/sc%02d.jpg" % i, layout)
        print("  sc%02d %-28s %s %.1fs" % (i, s["img"], layout, s["dur"]), flush=True)
    _plate().save("build/scenes/intro.jpg", quality=94)
    _plate().save("build/scenes/endcard.jpg", quality=94)
    print("  intro + endcard")


# ------------------------------------------------------------------- clips
def _clip(src, seconds, out, motion, pan):
    n = max(1, round(seconds * FPS))
    if motion == "zoom_in":
        z = "'1+0.06*in/%d'" % n
    else:
        z = "'max(1.06-0.06*in/%d,1.0)'" % n
    if pan == "left":
        x = "'(iw-iw/zoom)*(1-in/%d)'" % n
    elif pan == "right":
        x = "'(iw-iw/zoom)*(in/%d)'" % n
    else:
        x = "'(iw-iw/zoom)/2'"
    vf = ("scale=2560:1440:flags=lanczos,"
          "zoompan=z=%s:x=%s:y='(ih-ih/zoom)/2':d=1:s=%dx%d:fps=%d,"
          "setsar=1,format=yuv420p" % (z, x, W, H, FPS))
    run(["ffmpeg", "-y", "-v", "error", "-loop", "1", "-framerate", str(FPS),
         "-i", src, "-t", str(seconds), "-vf", vf,
         "-c:v", "libx264", "-crf", "20", "-preset", "veryfast",
         "-profile:v", "high", "-level", "4.1", "-an", out])


def step_clips(a=0, b=None):
    tl = json.load(open("build/timeline.json"))
    jobs = [("build/scenes/intro.jpg", tl["intro"], "build/clips/c00.mp4", "zoom_in", "none")]
    for i, s in enumerate(tl["scenes"]):
        motion = "zoom_in" if i % 2 == 0 else "zoom_out"
        pan = ["none", "left", "none", "right"][i % 4]
        jobs.append(("build/scenes/sc%02d.jpg" % (i + 1), s["dur"],
                     "build/clips/c%02d.mp4" % (i + 1), motion, pan))
    jobs.append(("build/scenes/endcard.jpg", tl["endcard"],
                 "build/clips/c%02d.mp4" % (len(tl["scenes"]) + 1), "zoom_in", "none"))
    os.makedirs("build/clips", exist_ok=True)
    for src, seconds, out, motion, pan in jobs[a:b]:
        if os.path.exists(out) and os.path.getsize(out) > 10000:
            print("  skip", out, flush=True)
            continue
        _clip(src, seconds, out, motion, pan)
        print("  %s %.1fs" % (out, seconds), flush=True)


def step_concat():
    tl = json.load(open("build/timeline.json"))
    n = len(tl["scenes"]) + 2
    with open("build/concat.txt", "w") as f:
        for i in range(n):
            f.write("file 'clips/c%02d.mp4'\n" % i)
    run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0",
         "-i", "build/concat.txt", "-c", "copy", "build/video_raw.mp4"])
    print("  video_raw %.2fs" % dur("build/video_raw.mp4"))


# ------------------------------------------------------------------- audio
def step_narration():
    tl = json.load(open("build/timeline.json"))
    total = tl["total"]
    nar = np.zeros(int(total * SR) + SR, dtype=np.float32)
    for s in tl["segments"]:
        with wave.open("build/trim/s%02d.wav" % s["i"]) as w:
            a = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16) \
                .astype(np.float32) / 32768
        st = int(s["start"] * SR)
        nar[st:st + len(a)] += a
    nar = nar[:int(total * SR)]
    with wave.open("build/narration.wav", "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((np.clip(nar, -1, 1) * 32767).astype(np.int16).tobytes())
    print("  narration %.2fs" % (len(nar) / SR))


def step_mix():
    run(["ffmpeg", "-y", "-v", "error", "-i", "build/narration.wav",
         "-af", "loudnorm=I=-16:TP=-1.5:LRA=11",
         "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", "build/mix.wav"])
    print("  mix %.2fs" % dur("build/mix.wav"))


# --------------------------------------------------------------- subtitles
def _ts(t):
    h = int(t // 3600)
    m = int((t % 3600) // 60)
    s = t % 60
    return "%d:%02d:%05.2f" % (h, m, s)


def _wrap(text, width=76):
    out, cur = [], ""
    for w in text.split():
        if len(cur) + len(w) + 1 <= width or not cur:
            cur = (cur + " " + w).strip()
        else:
            out.append(cur)
            cur = w
    if cur:
        out.append(cur)
    return out


FONT_KUFI = "/usr/share/fonts/truetype/noto/NotoKufiArabic-Black.ttf"
FONT_NASKH = "/usr/share/fonts/truetype/noto/NotoNaskhArabic-Bold.ttf"


def _fit_lines(text, fontpath, sizes, maxw, maxlines=2):
    """Largest font size that keeps `text` within maxlines lines of maxw px."""
    lines = [text]
    for size in sizes:
        f = ImageFont.truetype(fontpath, size)
        lines, cur = [], ""
        for w in text.split():
            cand = (cur + " " + w).strip()
            if f.getlength(cand) <= maxw or not cur:
                cur = cand
            else:
                lines.append(cur)
                cur = w
        if cur:
            lines.append(cur)
        if len(lines) <= maxlines and all(f.getlength(l) <= maxw for l in lines):
            return size, lines
    return sizes[-1], lines


def step_subs():
    tl = json.load(open("build/timeline.json"))
    total = tl["total"]
    L = ["[Script Info]", "ScriptType: v4.00+", "PlayResX: %d" % W,
         "PlayResY: %d" % H, "WrapStyle: 2", "ScaledBorderAndShadow: yes",
         "YCbCr Matrix: TV.709", "", "[V4+ Styles]",
         "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, "
         "OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, "
         "ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, "
         "MarginL, MarginR, MarginV, Encoding",
         # English subtitles: white, black outline, bottom centre
         "Style: Sub,Noto Sans,46,&H00FFFFFF,&H000000FF,&H00000000,&H80000000,"
         "0,0,0,0,100,100,0,0,1,3.4,1.6,2,140,140,54,1",
         "Style: Title,Noto Kufi Arabic,112,&H005EB6D9,&H000000FF,&H00081420,"
         "&HC0000000,0,0,0,0,100,100,0,0,1,4.0,2.5,5,80,80,0,1",
         "Style: TitleSub,Noto Naskh Arabic,54,&H00E0ECF2,&H000000FF,&H00081420,"
         "&HC0000000,0,0,0,0,100,100,0,0,1,3.0,2.0,5,80,80,0,1",
         "Style: End,Noto Kufi Arabic,96,&H005EB6D9,&H000000FF,&H00040C14,"
         "&HC0000000,0,0,0,0,100,100,0,0,1,3.6,2.2,5,80,80,0,1",
         "", "[Events]",
         "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"]

    # intro card - a single long line gets clipped at 1920 wide, so fit and wrap it
    tsz, tlines = _fit_lines(SCRIPT["title"], FONT_KUFI, [96, 88, 80, 74, 68, 62], W - 280, 2)
    L.append("Dialogue: 1,%s,%s,Title,,0,0,0,,{\\fad(500,400)\\pos(%d,%d)\\fs%d}%s"
             % (_ts(0.6), _ts(INTRO - 0.2), W // 2, int(H * 0.40), tsz, "\\N".join(tlines)))
    sub = SCRIPT.get("subtitle", "")
    if sub:
        ssz, slines = _fit_lines(sub, FONT_NASKH, [50, 46, 42, 38, 34], W - 280, 2)
        L.append("Dialogue: 1,%s,%s,TitleSub,,0,0,0,,{\\fad(500,400)\\pos(%d,%d)\\fs%d}%s"
                 % (_ts(1.2), _ts(INTRO - 0.2), W // 2, int(H * 0.66), ssz, "\\N".join(slines)))
    # english subtitles
    for s in tl["segments"]:
        body = "\\N".join(_wrap(s["en"]))
        L.append("Dialogue: 2,%s,%s,Sub,,0,0,0,,{\\fad(120,120)}%s"
                 % (_ts(s["start"] + 0.05), _ts(s["end"] + 0.20), body))
    # end card
    e0 = total - ENDCARD + 0.6
    L.append("Dialogue: 3,%s,%s,End,,0,0,0,,{\\fad(500,400)\\pos(%d,%d)}وراء الحكاية"
             % (_ts(e0), _ts(total), W // 2, int(H * 0.46)))
    L.append("Dialogue: 3,%s,%s,TitleSub,,0,0,0,,{\\fad(500,400)\\pos(%d,%d)}"
             "المصادر والتراخيص في وصف الفيديو"
             % (_ts(e0 + 0.3), _ts(total), W // 2, int(H * 0.60)))
    open("build/subs.ass", "w", encoding="utf-8").write("\n".join(L) + "\n")
    print("  wrote build/subs.ass (%d lines, %.2fs)" % (len(L), total))


def step_video():
    total = json.load(open("build/timeline.json"))["total"]
    fade_st = round(total - 1.0, 2)
    run(["ffmpeg", "-y", "-v", "error", "-i", "build/video_raw.mp4",
         "-vf", "ass=build/subs.ass:fontsdir=%s,fade=t=out:st=%.2f:d=1.0"
         % (FONTS, fade_st),
         "-c:v", "libx264", "-crf", "21", "-preset", "veryfast",
         "-pix_fmt", "yuv420p", "-an", "build/final.mp4"])
    run(["ffmpeg", "-y", "-v", "error", "-i", "build/final.mp4",
         "-i", "build/mix.wav", "-map", "0:v", "-map", "1:a",
         "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
         "-shortest", "-movflags", "+faststart", "build/delivery.mp4"])
    print("  delivery %.2fs" % dur("build/delivery.mp4"))


STEPS = {"trim": step_trim, "scenes": step_scenes, "clips": step_clips,
         "concat": step_concat, "narration": step_narration, "mix": step_mix,
         "subs": step_subs, "video": step_video}

if __name__ == "__main__":
    args = sys.argv[1:] or ["all"]
    if args[0] == "all":
        order = ["trim", "scenes", "clips", "concat", "narration", "mix",
                 "subs", "video"]
    elif args[0] == "clips":
        step_clips(int(args[1]) if len(args) > 1 else 0,
                   int(args[2]) if len(args) > 2 else None)
        sys.exit(0)
    else:
        order = args
    for name in order:
        print("== %s" % name, flush=True)
        STEPS[name]()
