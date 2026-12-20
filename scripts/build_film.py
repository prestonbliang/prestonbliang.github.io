#!/usr/bin/env python3
"""Build the site's scroll film from the clips listed in scripts/clips.json.

Downloads each clip in order, joins them into one continuous film, and writes it
as numbered pictures: frames/d/0001.webp... (1024x576, desktop) and frames/m/ (640x360, phones),
12 per second. The page draws these pictures as you scroll, which is much smoother than seeking a video.
If the film's length changes, set N in index.html to the number of pictures in frames/d.
Run by .github/workflows/build-film.yml.
"""
import json
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CLIPS = json.loads((ROOT / "scripts" / "clips.json").read_text())
OUT = ROOT / "frames"
import shutil
UA = {"User-Agent": "westview-hack-club-site/1.0 (+https://westviewhackclub.me)"}


def run(*cmd):
    print(" ".join(cmd))
    subprocess.run(cmd, check=True)


with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    parts = []
    for i, url in enumerate(CLIPS):
        src = tmp / f"c{i}.mp4"
        req = urllib.request.Request(url, headers=UA)
        with urllib.request.urlopen(req, timeout=120) as r:
            src.write_bytes(r.read())
        norm = tmp / f"n{i}.mp4"
        # same size, frame rate and pixel format for every clip
        run("ffmpeg", "-v", "error", "-y", "-i", str(src), "-an",
            "-vf", "scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720,fps=24,format=yuv420p",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", str(norm))
        parts.append(norm)
    lst = tmp / "list.txt"
    lst.write_text("".join(f"file '{p}'\n" for p in parts))
    joined = tmp / "joined.mp4"
    run("ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(joined))
    for sub, w, h, q in (("d", 1024, 576, "62"), ("m", 640, 360, "58")):
        d = OUT / sub
        shutil.rmtree(d, ignore_errors=True)
        d.mkdir(parents=True)
        run("ffmpeg", "-v", "error", "-y", "-i", str(joined), "-an",
            "-vf", f"hqdn3d=1.5:1.5:4:4,fps=12,scale={w}:{h}:flags=lanczos",
            "-c:v", "libwebp", "-quality", q, "-compression_level", "6", str(d / "%04d.webp"))
for sub in ("d", "m"):
    files = list((OUT / sub).glob("*.webp"))
    print(f"frames/{sub}: {len(files)} pictures, {sum(f.stat().st_size for f in files) // 1024} KB")
sys.exit(0)
