#!/usr/bin/env python3
"""
music.py — the bed music, generated from scratch with numpy. No samples, no
licence, nothing to attribute. Dark D-minor drone + slow pad + sparse bells +
air, stereo, 48 kHz, so it sits under an Egyptian history narration.

Usage:  python3 music.py 84.31        # writes build/music.wav of that length
"""
import sys
import wave

import numpy as np

SR = 48000


def env(n, a, r):
    e = np.ones(n)
    na, nr = min(int(a * SR), n // 2), min(int(r * SR), n // 2)
    if na > 0:
        e[:na] = np.linspace(0, 1, na) ** 1.5
    if nr > 0:
        e[-nr:] = np.linspace(1, 0, nr) ** 1.5
    return e


def chord(freqs, dur, cutoff=1400, detune=0.0025):
    n = int(dur * SR)
    t = np.arange(n) / SR
    out = np.zeros(n)
    for f in freqs:
        for d in (-detune, 0, detune):
            ff = f * (1 + d)
            k = 1
            while ff * k < cutoff and k < 16:
                out += np.sin(2 * np.pi * ff * k * t + np.random.rand() * 6.28) / k
                k += 1
    return out / (len(freqs) * 9)


def bell(f, dur):
    n = int(dur * SR)
    t = np.arange(n) / SR
    return ((np.sin(2 * np.pi * f * t)
             + .35 * np.sin(4 * np.pi * f * t)
             + .12 * np.sin(2 * np.pi * 3.01 * f * t))
            * np.exp(-t * 1.6) * (1 - np.exp(-t * 90)))


def main(total):
    n = int(total * SR)
    t = np.arange(n) / SR

    # 1) drone on D2 with slow LFO movement
    drone = np.zeros(n)
    for f, a, l in [(73.42, 1, .055), (110, .6, .041), (146.83, .35, .033), (36.71, .5, .021)]:
        drone += a * (.65 + .35 * np.sin(2 * np.pi * l * t + np.random.rand() * 6.28)) \
                 * np.sin(2 * np.pi * f * t + .3 * np.sin(2 * np.pi * .07 * t))
    drone *= .10

    # 2) pad, Dm - Bb - F - C, crossfaded every 9 s
    chords = [[146.83, 174.61, 220], [116.54, 146.83, 174.61],
              [87.31, 110, 130.81], [130.81, 164.81, 196]]
    pad = np.zeros(n)
    pos, i = 0.0, 0
    while pos < total:
        d = min(9.0, total - pos)
        m, s = int(d * SR), int(pos * SR)
        block = chord(chords[i % 4], d) * env(m, 2.2, 2.2)
        k = min(len(block), n - s)
        pad[s:s + k] += block[:k]
        pos += 9 * .85
        i += 1
    pad *= .16

    # 3) sparse bells from D minor pentatonic
    bells = np.zeros(n)
    scale = [587.33, 698.46, 783.99, 880, 1046.5]
    pos = 3.0
    while pos < total - 2:
        d = min(3.2, total - pos)
        s = int(pos * SR)
        b = bell(scale[np.random.randint(5)], d) * .055
        k = min(len(b), n - s)
        bells[s:s + k] += b[:k]
        pos += 6.5 + np.random.rand() * 3.5

    # 4) filtered noise "air" with a very slow swell
    air = (np.convolve(np.random.normal(0, 1, n), np.ones(400) / 400, mode="same")
           * (.6 + .4 * np.sin(2 * np.pi * .03 * t)) * .05)

    mix = drone + pad + bells + air
    fi, fo = int(2 * SR), int(3.5 * SR)
    mix[:fi] *= np.linspace(0, 1, fi)
    mix[-fo:] *= np.linspace(1, 0, fo)
    mix = np.tanh(mix * 1.4) / 1.4
    mix = mix / np.max(np.abs(mix)) * .7

    st = np.stack([mix, np.roll(mix, 240) * .98], axis=1)
    pcm = (st * 32767).astype(np.int16)
    with wave.open("build/music.wav", "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    print(f"wrote build/music.wav ({total:.2f}s)")


if __name__ == "__main__":
    main(float(sys.argv[1]) if len(sys.argv) > 1 else 84.31)
