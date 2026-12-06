#!/usr/bin/env python3
"""
build.py — assemble the 1080x1920 short from the narration files.

Steps (each one is separate so a failed run can resume):
  trim       build/tts/sNN.wav -> build/trim/sNN.wav, writes build/timeline.json
  scenes     img/raw/*.jpg    -> build/scenes/*.jpg (1080x1920 canvases)
  clips      one mp4 per scene with a zoom/pan move (zoompan)
  concat     build/clips/*.mp4 -> build/video_raw.mp4
  narration  the 8 clips laid on their start times -> build/narration.wav
  music      calls music.py with the real total length
  mix        narration + music (music ducked under the voice) -> build/mix.wav
  video      subtitles + fade pass, then mux the audio, then a lighter copy

Usage:  python3 build.py all
        python3 build.py trim scenes
        python3 build.py clips 0 5      # only the first five clips (time slicing)
"""
import json
import os
import re
import subprocess
import sys
import wave

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

CFG = json.load(open("config.json", encoding="utf-8"))
SCRIPT = json.load(open("script.json", encoding="utf-8"))

# a new episode is a new script.json: anything it carries wins over config.json,
# so config.json only holds the things that never change (size, voice, pacing)
for _k in ("title", "subtitle", "endline", "channel", "voice", "rate", "pitch"):
    if _k in SCRIPT:
        CFG[_k] = SCRIPT[_k]
if "title" in SCRIPT and "subtitle" not in SCRIPT:
    CFG["subtitle"] = ""

W, H, FPS = CFG["w"], CFG["h"], CFG["fps"]
SR = 48000
GAP, INTRO, END = CFG["gap"], CFG["intro"], CFG["endcard"]
FONTS = "/usr/share/fonts/truetype/noto"


def run(args):
    subprocess.run(args, check=True)


def dur(path):
    return float(subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", path], capture_output=True, text=True, check=True
    ).stdout.strip())


IMG_EXT = (".jpg", ".jpeg", ".png", ".webp")


def image_order():
    """the images in img/raw, in the order images.md lists them."""
    if not os.path.isdir("img/raw"):
        return []
    files = sorted(f for f in os.listdir("img/raw") if f.lower().endswith(IMG_EXT))
    order = []
    if os.path.exists("images.md"):
        for line in open("images.md", encoding="utf-8"):
            m = re.search(r"([\w.\-]+\.(?:jpg|jpeg|png|webp))", line)
            if m and m.group(1) in files and m.group(1) not in order:
                order.append(m.group(1))
    return order + [f for f in files if f not in order]


def scene_specs():
    """config.json may carry an explicit scene list (it must then match the
    sentence count). Otherwise: one scene per sentence, images cycled in order,
    so a new episode needs nothing but script.json and the images."""
    n = len(SCRIPT["sentences"])
    sp = CFG.get("scenes") or []
    if len(sp) == n:
        return sp
    imgs = image_order()
    if not imgs:
        return sp
    layouts = ["cover", "frame"]
    motions = ["zoom_in", "zoom_out"]
    pans = ["none", "left", "none", "right"]
    out = [{"img": imgs[i % len(imgs)], "layout": layouts[i % 2],
            "motion": motions[i % 2], "pan": pans[i % 4]} for i in range(n)]
    print(f"  auto scenes: {n} sentences over {len(imgs)} images")
    return out


_SCENES = None


def scenes():
    global _SCENES
    if _SCENES is None:
        _SCENES = scene_specs()
    return _SCENES


# ---------------------------------------------------------------- timeline
def step_trim():
    os.makedirs("build/trim", exist_ok=True)
    durs = []
    for i in range(1, len(SCRIPT["sentences"]) + 1):
        src = f"build/tts/s{i:02d}.wav"
        dst = f"build/trim/s{i:02d}.wav"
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
        print(f"  s{i:02d} {durs[-1]:6.2f}s")

    t = INTRO
    segs = []
    for i, d in enumerate(durs):
        segs.append({"i": i + 1, "start": round(t, 3), "end": round(t + d, 3),
                     "text": SCRIPT["sentences"][i], "dur": round(d, 3)})
        t += d + GAP
    total = round(t - GAP + END, 3)
    scene_durs = [round(s["dur"] + GAP + (END if k == len(segs) - 1 else 0), 3)
                  for k, s in enumerate(segs)]
    json.dump({"segments": segs, "total": total, "intro": INTRO,
               "endcard": END, "scene_durs": scene_durs},
              open("build/timeline.json", "w"), ensure_ascii=False, indent=1)
    print(f"  total {total}s  scenes {scene_durs}")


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
    im = ImageEnhance.Contrast(im).enhance(1.07)
    im = ImageEnhance.Color(im).enhance(1.06)
    a = np.asarray(im).astype(np.float32)
    a[..., 0] *= 1.03      # warm
    a[..., 2] *= 0.97
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))


def _post(c):
    """vignette + bottom gradient for the subtitles + top gradient + grain."""
    a = np.asarray(c).astype(np.float32)
    yy, xx = np.mgrid[0:H, 0:W]
    r = np.sqrt(((xx - W / 2) / (W * .75)) ** 2 + ((yy - H * .42) / (H * .75)) ** 2)
    a *= np.clip(1 - 0.28 * np.clip(r - .55, 0, None) / .6, .72, 1)[..., None]
    g = np.clip((yy - 1180) / (H - 1180), 0, 1) ** 1.5 * .62
    a *= (1 - g)[..., None]
    g2 = np.clip((230 - yy) / 230, 0, 1) ** 1.4 * .45
    a *= (1 - g2)[..., None]
    a += np.random.normal(0, 1.6, (H, W, 1))
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))


def _scene(src, dst, layout):
    im = Image.open(src).convert("RGB")
    if layout == "cover":
        base = _grade(_cover(im, W, H))
    else:
        # landscape shot: blurred dark copy behind, sharp image fit to width
        bg = _cover(im, W, H).filter(ImageFilter.GaussianBlur(38))
        bg = ImageEnhance.Brightness(bg).enhance(.45)
        bg = ImageEnhance.Color(bg).enhance(1.15)
        fg = _grade(_fit(im, W - 40, int(H * .62)))
        sh = Image.new("RGB", (fg.width + 60, fg.height + 60), (0, 0, 0))
        mask = Image.new("L", sh.size, 0)
        ImageDraw.Draw(mask).rounded_rectangle(
            [30, 30, fg.width + 29, fg.height + 29], radius=18, fill=200)
        mask = mask.filter(ImageFilter.GaussianBlur(18))
        y0 = int(H * .30)
        bg.paste(sh, ((W - sh.width) // 2 + 8, y0 + 10), mask)
        bg.paste(fg, ((W - fg.width) // 2, y0))
        base = bg
    _post(base).save(dst, quality=95, subsampling=1)


def step_scenes():
    os.makedirs("build/scenes", exist_ok=True)
    for i, s in enumerate(scenes(), 1):
        _scene(f"img/raw/{s['img']}", f"build/scenes/scene{i:02d}.jpg", s["layout"])
        print(f"  scene{i:02d} {s['img']} ({s['layout']})")
    # the intro plate: dark card with a thin gold frame
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    r = np.sqrt(((xx - W / 2) / W) ** 2 + ((yy - H * .44) / H) ** 2)
    b = np.zeros((H, W, 3), np.float32)
    k = np.clip(r * 2, 0, 1)
    b[..., 0], b[..., 1], b[..., 2] = 26 - 16 * k, 18 - 12 * k, 12 - 8 * k
    im = Image.fromarray(np.clip(b + np.random.normal(0, 2.2, (H, W, 1)), 0, 255)
                         .astype(np.uint8))
    d = ImageDraw.Draw(im)
    d.rectangle([56, 56, W - 56, H - 56], outline=(150, 116, 60), width=3)
    d.rectangle([72, 72, W - 72, H - 72], outline=(90, 70, 38), width=1)
    _post(im).save("build/scenes/intro.jpg", quality=95)
    print("  intro")


# ------------------------------------------------------------------- clips
def _clip(src, seconds, out, motion, pan):
    n = max(1, round(seconds * FPS))
    if motion == "zoom_in":
        z = f"'1+0.07*in/{n}'"
    else:
        z = f"'max(1.07-0.07*in/{n},1.0)'"
    if pan == "left":
        x = f"'(iw-iw/zoom)*(1-in/{n})'"
    elif pan == "right":
        x = f"'(iw-iw/zoom)*(in/{n})'"
    else:
        x = "'(iw-iw/zoom)/2'"
    vf = (f"scale=2160:3840:flags=lanczos,"
          f"zoompan=z={z}:x={x}:y='(ih-ih/zoom)/2':d=1:s={W}x{H}:fps={FPS},"
          f"setsar=1,format=yuv420p")
    run(["ffmpeg", "-y", "-v", "error", "-loop", "1", "-framerate", str(FPS),
         "-i", src, "-t", str(seconds), "-vf", vf,
         "-c:v", "libx264", "-crf", "20", "-preset", "ultrafast",
         "-profile:v", "high", "-level", "4.0", "-an", out])


def step_clips(a=0, b=None):
    tl = json.load(open("build/timeline.json"))
    jobs = [("build/scenes/intro.jpg", tl["intro"], "build/clips/c00.mp4",
             "zoom_in", "none")]
    for i, s in enumerate(scenes()):
        jobs.append((f"build/scenes/scene{i+1:02d}.jpg", tl["scene_durs"][i],
                     f"build/clips/c{i+1:02d}.mp4", s["motion"], s["pan"]))
    os.makedirs("build/clips", exist_ok=True)
    for src, seconds, out, motion, pan in jobs[a:b]:
        if os.path.exists(out) and os.path.getsize(out) > 10000:
            print(f"  skip {out}")
            continue
        _clip(src, seconds, out, motion, pan)
        print(f"  {out} {seconds}s")


def step_concat():
    tl = json.load(open("build/timeline.json"))
    n = len(tl["scene_durs"]) + 1
    with open("build/concat.txt", "w") as f:
        for i in range(n):
            f.write(f"file 'clips/c{i:02d}.mp4'\n")
    run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0",
         "-i", "build/concat.txt", "-c", "copy", "build/video_raw.mp4"])
    print(f"  video_raw {dur('build/video_raw.mp4'):.2f}s")


# ------------------------------------------------------------------- audio
def step_narration():
    tl = json.load(open("build/timeline.json"))
    total = tl["total"]
    nar = np.zeros(int(total * SR) + SR, dtype=np.float32)
    for s in tl["segments"]:
        with wave.open(f"build/trim/s{s['i']:02d}.wav") as w:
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
    print(f"  narration {len(nar) / SR:.2f}s")


def step_music():
    tl = json.load(open("build/timeline.json"))
    run(["python3", "music.py", str(tl["total"])])


def step_mix():
    """Music at 0.16, ducked under the voice with sidechaincompress, then the
    whole mix normalised to -16 LUFS / -1.5 dBTP (YouTube's target)."""
    vol = CFG.get("music_volume", 0.16)
    ln = CFG.get("loudnorm", "I=-16:TP=-1.5:LRA=11")
    fc = (f"[0:a]aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo[voice];"
          f"[1:a]volume={vol}[m];"
          f"[m][voice]sidechaincompress=threshold=0.035:ratio=5:attack=15:release=380[md];"
          f"[voice][md]amix=inputs=2:duration=first:normalize=0[mix];"
          f"[mix]loudnorm={ln}[aout]")
    run(["ffmpeg", "-y", "-v", "error", "-i", "build/narration.wav",
         "-i", "build/music.wav", "-filter_complex", fc,
         "-map", "[aout]", "-c:a", "pcm_s16le", "build/mix.wav"])
    print(f"  mix {dur('build/mix.wav'):.2f}s")


def step_video():
    """Two passes on purpose: putting ass= together with three audio inputs in
    one filter_complex makes ffmpeg fail with
    "Stream specifier 'voice' ... matches no streams"."""
    total = json.load(open("build/timeline.json"))["total"]
    fade_st = round(total - 0.9, 2)
    run(["ffmpeg", "-y", "-v", "error", "-threads", "2", "-i", "build/video_raw.mp4",
         "-vf", f"ass=build/subs.ass:fontsdir={FONTS},fade=t=out:st={fade_st}:d=0.9",
         "-c:v", "libx264", "-crf", "25", "-preset", "ultrafast", "-threads", "2",
         "-pix_fmt", "yuv420p", "-an", "build/final.mp4"])
    run(["ffmpeg", "-y", "-v", "error", "-i", "build/final.mp4", "-i", "build/mix.wav",
         "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "128k",
         "-ar", "48000", "-ac", "2", "-shortest", "-movflags", "+faststart",
         "build/delivery.mp4"])
    run(["ffmpeg", "-y", "-v", "error", "-threads", "2", "-i", "build/delivery.mp4",
         "-c:v", "libx264", "-crf", "26", "-preset", "veryfast", "-threads", "2",
         "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k",
         "-movflags", "+faststart", "build/delivery_small.mp4"])
    print(f"  delivery {dur('build/delivery_small.mp4'):.2f}s")


STEPS = {"trim": step_trim, "scenes": step_scenes, "clips": step_clips, "concat": step_concat,
         "narration": step_narration, "music": step_music, "mix": step_mix,
         "video": step_video}

if __name__ == "__main__":
    args = sys.argv[1:] or ["all"]
    if args[0] == "all":
        order = ["trim", "scenes", "clips", "concat", "narration", "music",
                 "mix", "video"]
    elif args[0] == "clips":
        step_clips(int(args[1]) if len(args) > 1 else 0,
                   int(args[2]) if len(args) > 2 else None)
        sys.exit(0)
    else:
        order = args
    for name in order:
        print(f"== {name}")
        STEPS[name]()
