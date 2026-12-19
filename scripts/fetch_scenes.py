#!/usr/bin/env python3
"""Download the full-resolution scene pictures listed in scripts/scenes.json.

The site ships with smaller copies of each scene in img/scenes/. Run this once
(the "Fetch full-size scenes" GitHub Action does it for you) to replace them with
the full-size originals, resized to 2560 px wide.
"""
import io
import json
import sys
import urllib.request
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
LIST = ROOT / "scripts" / "scenes.json"
OUT = ROOT / "img" / "scenes"
UA = {"User-Agent": "westview-hack-club-site/1.0 (+https://westviewhackclub.me)"}

ok = 0
for name, url in json.loads(LIST.read_text()).items():
    try:
        req = urllib.request.Request(url, headers=UA)
        with urllib.request.urlopen(req, timeout=60) as r:
            data = r.read(40 * 1024 * 1024)
        im = Image.open(io.BytesIO(data)).convert("RGB")
        if im.width > 2560:
            im = im.resize((2560, round(im.height * 2560 / im.width)), Image.LANCZOS)
        OUT.mkdir(parents=True, exist_ok=True)
        im.save(OUT / f"{name}.webp", "WEBP", quality=84, method=5)
        ok += 1
        print(f"{name}: {im.width}x{im.height}")
    except Exception as err:  # keep the smaller copy that is already there
        print(f"{name}: failed ({err}); keeping the current copy", file=sys.stderr)
print(f"{ok} scenes saved")
