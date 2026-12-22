#!/usr/bin/env python3
"""Build the site's scroll film from the clips listed in scripts/clips.json.

Each entry in clips.json is one chapter of the page. An entry is either one clip's address, or a list of
addresses: those clips are played back to back at higher speed, so the chapter still lasts one clip.
The clips are joined into one continuous film and saved as pictures, 24 per second, four side by side
in each file: frames/d/0001.webp... (each picture 1024x576, for computers) and frames/m/ (640x360, phones).
The number of pictures is written into index.html (N=...), so the page always matches the film.
Run by .github/workflows/build-film.yml.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHAPTERS = json.loads((ROOT / "scripts" / "clips.json").read_text())
OUT = ROOT / "frames"
PER = 4  # pictures per file
UA = {"User-Agent": "westview-hack-club-site/1.0 (+https://westviewhackclub.me)"}


def run(*cmd):
    print(" ".join(cmd))
    subprocess.run(cmd, check=True)


with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    parts = []
    for c, entry in enumerate(CHAPTERS):
        urls = entry if isinstance(entry, list) else [entry]
        speed = len(urls)
        for j, url in enumerate(urls):
            src = tmp / f"c{c}_{j}.mp4"
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=120) as r:
                src.write_bytes(r.read())
            norm = tmp / f"n{c}_{j}.mp4"
            # same size, frame rate and pixel format for every clip; a chapter of several clips plays them faster
            run("ffmpeg", "-v", "error", "-y", "-i", str(src), "-an",
                "-vf", f"scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720,setpts=PTS/{speed},fps=24,format=yuv420p",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", str(norm))
            parts.append(norm)
    lst = tmp / "list.txt"
    lst.write_text("".join(f"file '{p}'\n" for p in parts))
    raw = tmp / "raw.mp4"
    run("ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(raw))
    # where each clip starts, then smooth any join where two clips don't quite meet
    def frames_in(v):
        return int(subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0",
                                   "-show_entries", "stream=nb_read_frames", "-of", "csv=p=0", str(v)],
                                  check=True, capture_output=True, text=True).stdout.strip().split(",")[0])
    joins, at = [], 1
    for p in parts[:-1]:
        at += frames_in(p)
        joins.append(at)
    pics = tmp / "pics"
    pics.mkdir()
    run("ffmpeg", "-v", "error", "-y", "-i", str(raw), str(pics / "%05d.png"))
    run(sys.executable, str(ROOT / "scripts" / "smooth_joins.py"), str(pics), *map(str, joins))
    joined = tmp / "joined.mp4"
    run("ffmpeg", "-v", "error", "-y", "-framerate", "24", "-i", str(pics / "%05d.png"),
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "12", "-pix_fmt", "yuv420p", str(joined))
    count = int(subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0",
                                "-show_entries", "stream=nb_read_frames", "-of", "csv=p=0", str(joined)],
                               check=True, capture_output=True, text=True).stdout.strip().split(",")[0])
    files = count // PER
    if os.environ.get("JOINED_OUT"):  # kept for the sharp 1080p pictures, made by build_hd.py
        shutil.copy(joined, os.environ["JOINED_OUT"])
    for sub, w, h, q in (("d", 1024, 576, "62"), ("m", 640, 360, "58")):
        d = OUT / sub
        shutil.rmtree(d, ignore_errors=True)
        d.mkdir(parents=True)
        run("ffmpeg", "-v", "error", "-y", "-i", str(joined), "-an",
            "-vf", f"hqdn3d=1.5:1.5:4:4,scale={w}:{h}:flags=lanczos,tile={PER}x1",
            "-frames:v", str(files), "-c:v", "libwebp", "-quality", q, "-compression_level", "4", str(d / "%04d.webp"))

n = files * PER
page = ROOT / "index.html"
html = page.read_text()
html, hits = re.subn(r"\bN=\d+,FPS=24\b", f"N={n},FPS=24", html)
if hits != 1:
    sys.exit("could not find N=...,FPS=24 in index.html")
page.write_text(html)
for sub in ("d", "m"):
    fs = list((OUT / sub).glob("*.webp"))
    print(f"frames/{sub}: {len(fs)} files ({n} pictures), {sum(f.stat().st_size for f in fs) // 1024} KB")
