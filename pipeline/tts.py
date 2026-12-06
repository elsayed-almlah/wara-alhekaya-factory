#!/usr/bin/env python3
"""
tts.py — narration for one short video, one file per sentence.

CRITICAL: edge-tts sometimes saves a TRUNCATED mp3 with no error at all
(the websocket closes cleanly mid-stream). It happened twice on this project.
So every file is verified against the SentenceBoundary events the service
itself declared: the audio must be at least as long as the last boundary end.
Without this check the final video silently loses the end of a sentence.

Usage:  python3 tts.py            # all sentences, resumes what is already done
        python3 tts.py 4 8        # only sentences 4 and 8
"""
import asyncio
import json
import os
import subprocess
import sys

import edge_tts

CFG = json.load(open("config.json", encoding="utf-8"))
SCRIPT = json.load(open("script.json", encoding="utf-8"))

# a new episode may set its own voice/rate/pitch in script.json
for _k in ("voice", "rate", "pitch"):
    if _k in SCRIPT:
        CFG[_k] = SCRIPT[_k]

VOICE = CFG["voice"]          # ar-EG-ShakirNeural
RATE = CFG.get("rate", "-5%")  # slower reads better for history narration
PITCH = CFG.get("pitch", "+0Hz")  # -2Hz = slightly deeper
SR = 48000
OUT = "build/tts"


def duration(path):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", path],
        capture_output=True, text=True, check=True).stdout.strip()
    return float(out)


async def synth(text, out_mp3, tries=6):
    """Return True only if the saved file covers every declared sentence boundary."""
    for attempt in range(tries):
        audio = bytearray()
        ends = []
        try:
            comm = edge_tts.Communicate(text, VOICE, rate=RATE, pitch=PITCH)
            async for chunk in comm.stream():
                if chunk["type"] == "audio":
                    audio += chunk["data"]
                elif chunk["type"] in ("SentenceBoundary", "WordBoundary"):
                    # offset/duration are in 100-nanosecond units
                    ends.append((chunk["offset"] + chunk["duration"]) / 1e7)
            if len(audio) < 2000:
                raise RuntimeError("no audio returned")
            with open(out_mp3, "wb") as fh:
                fh.write(bytes(audio))
            got = duration(out_mp3)
            need = max(ends) if ends else 0.0
            if got + 0.25 >= need:
                return True
            print(f"   truncated: {got:.2f}s < declared {need:.2f}s "
                  f"(attempt {attempt})", file=sys.stderr)
        except Exception as exc:  # ConnectionClosedBeforeAudio, timeouts, ...
            print(f"   retry {attempt}: {type(exc).__name__}", file=sys.stderr)
        await asyncio.sleep(3)
    return False


def to_wav(src, dst):
    """Loudness/voice shaping: cut rumble, gentle compression, presence boost."""
    af = ("highpass=f=75,"
          "acompressor=threshold=0.09:ratio=3:attack=8:release=180:makeup=1.6,"
          "equalizer=f=2600:t=q:w=1.4:g=2.2,"
          "equalizer=f=180:t=q:w=1.0:g=-1.5,"
          "alimiter=limit=0.95")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", src,
                    "-ar", str(SR), "-ac", "1", "-af", af, dst], check=True)


async def main(only=None):
    os.makedirs(OUT, exist_ok=True)
    for i, text in enumerate(SCRIPT["sentences"], 1):
        if only and i not in only:
            continue
        wav = f"{OUT}/s{i:02d}.wav"
        if os.path.exists(wav) and os.path.getsize(wav) > 20000:
            print(f"s{i:02d} cached {duration(wav):.2f}s")
            continue
        mp3 = f"{OUT}/s{i:02d}.mp3"
        if not await synth(text, mp3):
            print(f"FAILED sentence {i}")
            sys.exit(2)
        to_wav(mp3, wav)
        print(f"s{i:02d} {duration(wav):6.2f}s  {text[:46]}")

    missing = [i for i in range(1, len(SCRIPT["sentences"]) + 1)
               if not os.path.exists(f"{OUT}/s{i:02d}.wav")]
    if missing:
        print("still missing:", missing)
        sys.exit(2)
    total = sum(duration(f"{OUT}/s{i:02d}.wav")
                for i in range(1, len(SCRIPT["sentences"]) + 1))
    print(f"TOTAL narration {total:.2f}s")


if __name__ == "__main__":
    only = {int(x) for x in sys.argv[1:]} or None
    asyncio.run(main(only))
