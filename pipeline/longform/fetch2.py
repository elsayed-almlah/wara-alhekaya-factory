#!/usr/bin/env python3
"""fetch2.py - download every image in an images.md table into a folder.

Usage:  python3 fetch2.py IMAGES_MD OUT_DIR      (defaults: images.md img)
        PACE=3 python3 fetch2.py ...             seconds between downloads

Wikimedia's CDN answers 429 to browser User-Agents coming from servers, and
throttles an IP for ~10 minutes after a burst of about ten requests. It wants
a descriptive User-Agent with a contact URL, and a slow, steady pace. With the
UA below and PACE=3 a full 45-image table downloads without a single 429.
"""
import os, sys, time, urllib.error, urllib.request

UA = {"User-Agent": "WaraAlHekayaBot/1.0 "
      "(https://github.com/elsayed-almlah/wara-alhekaya-factory; "
      "contact: mnzxgh1@gmail.com)"}

md_path = sys.argv[1] if len(sys.argv) > 1 else "images.md"
out_dir = sys.argv[2] if len(sys.argv) > 2 else "img"
PACE = float(os.environ.get("PACE", "3"))

rows = []
for line in open(md_path, encoding="utf-8"):
    if line.startswith("|") and "http" in line:
        c = [x.strip() for x in line.strip("|").split("|")]
        if len(c) >= 7 and c[0].isdigit():
            rows.append((c[1], c[6]))

os.makedirs(out_dir, exist_ok=True)
ok = skip = fail = 0
for name, url in rows:
    p = os.path.join(out_dir, name)
    if os.path.exists(p) and os.path.getsize(p) > 20000:
        skip += 1
        continue
    got = False
    for attempt in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA),
                                        timeout=60) as f:
                d = f.read()
            if len(d) < 5000:
                raise Exception("short body %d" % len(d))
            open(p, "wb").write(d)
            ok += 1
            got = True
            break
        except urllib.error.HTTPError as e:
            if e.code == 429:
                wait = int(e.headers.get("retry-after") or 600)
                print(name, "429 - waiting", wait, "s", flush=True)
                time.sleep(min(wait, 620))
            else:
                print(name, "http", e.code, flush=True)
                time.sleep(5 * (attempt + 1))
        except Exception as e:
            print(name, "err", str(e)[:80], flush=True)
            time.sleep(5 * (attempt + 1))
    if not got:
        fail += 1
    time.sleep(PACE)
print("ok", ok, "skip", skip, "fail", fail)
