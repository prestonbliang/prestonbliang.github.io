#!/usr/bin/env python3
"""Work out how everything moves from each film picture to the next, so the page can draw the moments in between.

  python3 scripts/build_motion.py

Reads frames/d/ and writes
  frames/v/0001.webp ...  16 pairs per file, 4x4 cells of 256x72; each cell holds sideways motion (left half) and
                          up-down motion (right half), 128 = still
  frames/motion.json      {"n": pairs, "s": [...]}: the largest motion in each pair, as a fraction of the picture's width
Without this, slow scrolling shows one picture fading into the next, which looks like a low frame rate.
"""
import json
from pathlib import Path
import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
PER, G, CW, CH = 4, 4, 128, 72
W, H = 512, 288                       # size the motion is measured at
GX, GY = np.meshgrid(np.arange(W, dtype=np.float32), np.arange(H, dtype=np.float32))


def frames():
    for f in sorted((ROOT / "frames" / "d").glob("*.webp")):
        strip = cv2.imread(str(f), cv2.IMREAD_COLOR)
        w = strip.shape[1] // PER
        for j in range(PER):
            yield cv2.resize(strip[:, j * w:(j + 1) * w], (W, H), interpolation=cv2.INTER_AREA)


def sample(img, fx, fy):
    return cv2.remap(img, GX + fx, GY + fy, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)


_dis = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM)


def motion(a, b):
    """Motion from a to b in pixels, laid out for the moment halfway between; still where it can't be trusted."""
    ga, gb = cv2.cvtColor(a, cv2.COLOR_BGR2GRAY), cv2.cvtColor(b, cv2.COLOR_BGR2GRAY)
    f, r = _dis.calc(ga, gb, None), _dis.calc(gb, ga, None)
    m = (f - r) * 0.5
    # refine: read each flow where the halfway pixel really came from
    fa = sample(f, -m[..., 0] * .5, -m[..., 1] * .5)
    rb = sample(r, m[..., 0] * .5, m[..., 1] * .5)
    m = cv2.GaussianBlur((fa - rb) * 0.5, (0, 0), 2.0)
    # keep it only where moving the pictures lines them up better than leaving them alone
    A = sample(a, -m[..., 0] * .5, -m[..., 1] * .5).astype(np.float32)
    B = sample(b, m[..., 0] * .5, m[..., 1] * .5).astype(np.float32)
    ew = cv2.GaussianBlur(np.abs(A - B).mean(2), (0, 0), 6)
    e0 = cv2.GaussianBlur(np.abs(a.astype(np.float32) - b.astype(np.float32)).mean(2), (0, 0), 6)
    trust = np.clip((e0 * 1.05 + .6 - ew) / (e0 * .25 + .6), 0, 1)
    return m * cv2.GaussianBlur(trust, (0, 0), 6)[..., None]


def main():
    pics = list(frames())
    n = len(pics)
    out = ROOT / "frames" / "v"
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob("*.webp"):
        old.unlink()
    scale, cells = [], []
    for i in range(n):
        m = motion(pics[i], pics[i + 1]) / W if i + 1 < n else np.zeros((H, W, 2), np.float32)
        m = cv2.resize(m, (CW, CH), interpolation=cv2.INTER_AREA)
        s = max(float(np.abs(m).max()), 1e-4)
        scale.append(round(s, 6))
        q = np.clip(np.round(m / s * 127 + 128), 1, 255).astype(np.uint8)
        cells.append(np.hstack([q[..., 0], q[..., 1]]))
    for k in range(0, n, G * G):
        grid = np.full((CH * G, CW * 2 * G), 128, np.uint8)
        for j, c in enumerate(cells[k:k + G * G]):
            grid[(j // G) * CH:(j // G + 1) * CH, (j % G) * CW * 2:(j % G + 1) * CW * 2] = c
        cv2.imwrite(str(out / ("%04d.webp" % (k // (G * G) + 1))), cv2.cvtColor(grid, cv2.COLOR_GRAY2BGR), [cv2.IMWRITE_WEBP_QUALITY, 101])
    (ROOT / "frames" / "motion.json").write_text(json.dumps({"n": n, "s": scale}, separators=(",", ":")))
    print(f"motion for {n} pictures in frames/v ({len(list(out.glob('*.webp')))} files)")


if __name__ == "__main__":
    main()
