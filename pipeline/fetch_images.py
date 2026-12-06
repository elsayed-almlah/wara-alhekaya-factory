#!/usr/bin/env python3
"""
fetch_images.py — download the scene images listed in images.md, in order.

images.md is the only place an episode's image list lives: each entry is a
local file name on one line and its URL on the line below it. Nothing is
hard-coded in the workflow any more, so a new episode is just a new images.md.

Env:  IMAGE_COUNT  how many images to download (0 = all listed)
      IMAGES_MD    path to the list (default images.md)

Downloads run one at a time on purpose: Wikimedia answers 429 when they are
parallel, and the Met CDN is fine with the slow pace.
"""
import os
import re
import subprocess
import sys

UA = "WaraAlHekayaFactory/1.0 (educational video)"
MD = os.environ.get("IMAGES_MD", "images.md")
LIMIT = int(os.environ.get("IMAGE_COUNT") or 0)
OUT = "img/raw"

NAME_RE = re.compile(r"([\w.\-]+\.(?:jpg|jpeg|png|webp))", re.I)


def entries():
    """[(name, url)] in the order images.md lists them."""
    rows, name = [], None
    for line in open(MD, encoding="utf-8"):
        line = line.strip()
        if not line:
            continue
        if "http" in line:
            url = re.search(r"https?://\S+", line).group(0).rstrip(")")
            if name and url:
                rows.append((name, url))
            name = None
        else:
            m = NAME_RE.search(line)
            if m:
                name = m.group(1)
    return rows


def main():
    if not os.path.exists(MD):
        sys.exit(f"no {MD}")
    rows = entries()
    if not rows:
        sys.exit(f"{MD} lists no image URLs")
    if LIMIT:
        rows = rows[:LIMIT]
    os.makedirs(OUT, exist_ok=True)
    for name, url in rows:
        dst = os.path.join(OUT, name)
        if os.path.exists(dst) and os.path.getsize(dst) > 20000:
            print(f"  skip {name}")
            continue
        subprocess.run(["curl", "-fsSL", "-A", UA, "--retry", "4",
                        "--retry-delay", "3", "-o", dst, url], check=True)
        print(f"  {name} {os.path.getsize(dst)//1024}K")
    have = sorted(f for f in os.listdir(OUT) if f.lower().endswith((".jpg", ".jpeg", ".png", ".webp")))
    print(f"images in {OUT}: {len(have)} -> {', '.join(have)}")
    if not have:
        sys.exit("no images downloaded")


if __name__ == "__main__":
    main()
