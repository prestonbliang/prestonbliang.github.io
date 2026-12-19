#!/usr/bin/env python3
"""Build the site's scroll film from the clips listed in scripts/clips.json.

Downloads each clip in order, joins them into one continuous film, and writes
video/film-720.mp4 and video/film-480.mp4. A keyframe every 4 frames keeps scrolling smooth (a jump decodes at most
3 extra frames) while keeping the picture clean.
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
OUT = ROOT / "video"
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
    OUT.mkdir(exist_ok=True)
    for name, h, crf in (("film-720.mp4", 720, "22"), ("film-480.mp4", 480, "24")):
        run("ffmpeg", "-v", "error", "-y", "-i", str(joined), "-an",
            "-vf", f"hqdn3d=1.5:1.5:4:4,scale=-2:{h}:flags=lanczos", "-c:v", "libx264", "-preset", "slow", "-tune", "film", "-crf", crf,
            "-g", "4", "-keyint_min", "4", "-sc_threshold", "0", "-bf", "0",
            "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(OUT / name))
print("film built:", ", ".join(f"{p.name} {p.stat().st_size // 1024} KB" for p in sorted(OUT.glob("*.mp4"))))
sys.exit(0)
