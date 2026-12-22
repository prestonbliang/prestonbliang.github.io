#!/usr/bin/env python3
"""Work out, for every picture of the film, how far away things are and how the camera moved.

  python3 scripts/build_scene_data.py MIDAS_SMALL.onnx

Reads the film pictures in frames/d/ and writes
  frames/z/0001.webp ...  depth (light = near), 16 pictures per file in a 4x4 grid, each 256x144
  frames/track.json       for each picture, how the camera has moved since its chapter began:
                          an affine transform [a, b, c, d, e, f] (x' = a x + b y + c, y' = d x + e y + f)
                          in picture coordinates where x and y run from 0 to 1.
The page uses the depth to put words behind things in the scene, and the camera motion to make
words and pieces of the page move with the scene.
"""
import json, os, re, sys
from pathlib import Path
import cv2
import numpy as np
import onnxruntime as ort

ROOT = Path(__file__).resolve().parent.parent
PER, CHAPTERS, ZW, ZH, ZG = 4, 8, 256, 144, 4


def frames():
    files = sorted((ROOT / "frames" / "d").glob("*.webp"))
    for f in files:
        strip = cv2.imread(str(f), cv2.IMREAD_COLOR)
        w = strip.shape[1] // PER
        for j in range(PER):
            yield strip[:, j * w:(j + 1) * w]


def depth_model(path):
    s = ort.InferenceSession(path, providers=["CPUExecutionProvider"])
    name = s.get_inputs()[0].name
    mean, std = np.array([0.485, 0.456, 0.406], np.float32), np.array([0.229, 0.224, 0.225], np.float32)

    def run(bgr):
        x = cv2.resize(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB), (256, 256), interpolation=cv2.INTER_AREA).astype(np.float32) / 255
        y = s.run(None, {name: ((x - mean) / std).transpose(2, 0, 1)[None]})[0][0]
        lo, hi = np.percentile(y, 2), np.percentile(y, 98)
        return np.clip((y - lo) / max(hi - lo, 1e-6), 0, 1)
    return run


def step(a, b):
    """Similarity transform (pixels) carrying picture a onto picture b."""
    pts = cv2.goodFeaturesToTrack(a, 600, 0.01, 8)
    if pts is None or len(pts) < 12:
        return None
    nxt, st, _ = cv2.calcOpticalFlowPyrLK(a, b, pts, None, winSize=(21, 21), maxLevel=3)
    ok = st.ravel() == 1
    if ok.sum() < 12:
        return None
    M, inl = cv2.estimateAffinePartial2D(pts[ok], nxt[ok], method=cv2.RANSAC, ransacReprojThreshold=2.0)
    if M is None or inl.sum() < 10:
        return None
    return np.vstack([M, [0, 0, 1]])


def main():
    depth = depth_model(sys.argv[1])
    pics = list(frames())
    n = len(pics)
    per_ch = n / CHAPTERS
    # depth: each picture on its own, then smoothed over time within a chapter so it doesn't flicker
    raw = [cv2.resize(depth(p), (ZW, ZH), interpolation=cv2.INTER_AREA) for p in pics]
    sm = [None] * n
    for c in range(CHAPTERS):
        a, b = int(round(c * per_ch)), int(round((c + 1) * per_ch))
        fw = raw[a].copy(); f1 = []
        for i in range(a, b):
            fw = 0.6 * fw + 0.4 * raw[i]; f1.append(fw.copy())
        bw = raw[b - 1].copy()
        for i in range(b - 1, a - 1, -1):
            bw = 0.6 * bw + 0.4 * raw[i]; sm[i] = 0.5 * (f1[i - a] + bw)
    out = ROOT / "frames" / "z"; out.mkdir(parents=True, exist_ok=True)
    for old in out.glob("*.webp"):
        old.unlink()
    per_file = ZG * ZG
    for k in range(0, n, per_file):
        grid = np.zeros((ZH * ZG, ZW * ZG), np.uint8)
        for j in range(per_file):
            if k + j < n:
                grid[(j // ZG) * ZH:(j // ZG + 1) * ZH, (j % ZG) * ZW:(j % ZG + 1) * ZW] = (sm[k + j] * 255).astype(np.uint8)
        cv2.imwrite(str(out / ("%04d.webp" % (k // per_file + 1))), cv2.cvtColor(grid, cv2.COLOR_GRAY2BGR), [cv2.IMWRITE_WEBP_QUALITY, 85])
    # camera motion since the start of each chapter, chained picture by picture
    h, w = pics[0].shape[:2]
    small = [cv2.cvtColor(cv2.resize(p, (512, 288), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY) for p in pics]
    D = np.diag([512.0, 288.0, 1.0]); Di = np.linalg.inv(D)
    track = [None] * n
    for c in range(CHAPTERS):
        a, b = int(round(c * per_ch)), int(round((c + 1) * per_ch))
        T = np.eye(3); track[a] = T
        for i in range(a + 1, b):
            S = step(small[i - 1], small[i])
            T = (S if S is not None else np.eye(3)) @ T
            track[i] = T
    m = []
    for T in track:
        N = Di @ T @ D
        m.append([round(float(v), 5) for v in (N[0, 0], N[0, 1], N[0, 2], N[1, 0], N[1, 1], N[1, 2])])
    (ROOT / "frames" / "track.json").write_text(json.dumps({"n": n, "chapters": CHAPTERS, "m": m}, separators=(",", ":")))
    print(f"{n} pictures: depth in frames/z ({len(list(out.glob('*.webp')))} files), camera motion in frames/track.json")


if __name__ == "__main__":
    main()
