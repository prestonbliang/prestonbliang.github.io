#!/usr/bin/env python3
"""Smooth the joins between clips in a folder of numbered film pictures (00001.png ...).

  python3 scripts/smooth_joins.py FRAMES_DIR JOIN [JOIN ...]

Each JOIN is the number of the first picture of a clip. Where the two clips don't meet exactly
(a clip that stops short of the next one's framing, say), the pictures either side of the join
are replaced by in-betweens made from the motion between them, so the camera move carries on
instead of popping. Joins that already match are left alone.
"""
import os, sys
import cv2
import numpy as np

HALF = 6          # pictures replaced on each side of a join
THRESHOLD = 2.2   # how much bigger than the usual frame-to-frame change a join must be to count as a jump


def load(d, i):
    return cv2.imread(os.path.join(d, "%05d.png" % i), cv2.IMREAD_COLOR)


def change(a, b):
    sa, sb = cv2.resize(a, (256, 144)), cv2.resize(b, (256, 144))
    return float(np.abs(sa.astype(np.int16) - sb.astype(np.int16)).mean())


def flow(a, b):
    ga, gb = cv2.cvtColor(a, cv2.COLOR_BGR2GRAY), cv2.cvtColor(b, cv2.COLOR_BGR2GRAY)
    return cv2.calcOpticalFlowFarneback(ga, gb, None, 0.5, 5, 41, 5, 7, 1.5, cv2.OPTFLOW_FARNEBACK_GAUSSIAN)


def warp(img, fl, t):
    h, w = fl.shape[:2]
    gx, gy = np.meshgrid(np.arange(w, dtype=np.float32), np.arange(h, dtype=np.float32))
    return cv2.remap(img, gx + fl[..., 0] * t, gy + fl[..., 1] * t, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)


def similarity(a, b):
    """2x3 similarity transform mapping picture a's pixels onto picture b's, from matched features."""
    orb = cv2.ORB_create(4000)
    ka, da = orb.detectAndCompute(cv2.cvtColor(a, cv2.COLOR_BGR2GRAY), None)
    kb, db = orb.detectAndCompute(cv2.cvtColor(b, cv2.COLOR_BGR2GRAY), None)
    if da is None or db is None:
        return None
    m = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True).match(da, db)
    if len(m) < 30:
        return None
    pa = np.float32([ka[x.queryIdx].pt for x in m]); pb = np.float32([kb[x.trainIdx].pt for x in m])
    M, inl = cv2.estimateAffinePartial2D(pa, pb, method=cv2.RANSAC, ransacReprojThreshold=4)
    return M if M is not None and inl.sum() >= 25 else None


def lerp_sim(M, t):
    """Similarity transform a fraction t of the way from identity to M (scale, turn and shift each eased evenly)."""
    s = np.hypot(M[0, 0], M[1, 0]); r = np.arctan2(M[1, 0], M[0, 0])
    st, rt = s ** t, r * t
    A = np.array([[st * np.cos(rt), -st * np.sin(rt)], [st * np.sin(rt), st * np.cos(rt)]])
    # keep the centre of the picture moving in a straight line
    h, w = 720, 1280
    c = np.array([w / 2, h / 2]); cM = M[:, :2] @ c + M[:, 2]
    tgt = c + (cM - c) * t
    return np.hstack([A, (tgt - A @ c)[:, None]])


def smooth(d, j, last):
    a_i, b_i = j - 1 - HALF, j + HALF
    if a_i < 1 or b_i > last:
        return False
    before = [change(load(d, i), load(d, i + 1)) for i in range(a_i, j - 1)]
    typical = max(1.0, float(np.median(before)))
    jump = change(load(d, j - 1), load(d, j))
    if jump < THRESHOLD * typical:
        print(f"join at {j}: fine ({jump:.1f} vs usual {typical:.1f})")
        return False
    A, B = load(d, a_i), load(d, b_i)
    h, w = B.shape[:2]
    M = similarity(A, B)
    if M is None:
        M = np.float32([[1, 0, 0], [0, 1, 0]])
    # A lined up onto B's framing, and where it has picture
    A2 = cv2.warpAffine(A, M, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    mask = cv2.warpAffine(np.ones((h, w), np.float32), M, (w, h), flags=cv2.INTER_LINEAR, borderValue=0)
    mask = cv2.erode(mask, np.ones((9, 9), np.uint8))[..., None]
    fab, fba = flow(B, A2), flow(A2, B)   # what is left after lining up: small, so the motion method copes
    n = b_i - a_i
    for k in range(1, n):
        t = k / n
        e = t                            # steady speed between the moves either side
        ca, cb = warp(A2, fab, e), warp(B, fba, 1 - e)
        wa = (1 - e) * mask
        C = (ca.astype(np.float32) * wa + cb.astype(np.float32) * (1 - wa))
        G = lerp_sim(M, 1 - e)             # framing glides from A's (G = M) to B's (G = identity)
        out = cv2.warpAffine(C, G, (w, h), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REPLICATE)
        cv2.imwrite(os.path.join(d, "%05d.png" % (a_i + k)), np.clip(out, 0, 255).astype(np.uint8))
    s = np.hypot(M[0, 0], M[1, 0])
    print(f"join at {j}: smoothed ({jump:.1f} vs usual {typical:.1f}; framing scale {s:.2f}, shift {M[0,2]:.0f},{M[1,2]:.0f})")
    return True


def main():
    d = sys.argv[1]
    last = len([f for f in os.listdir(d) if f.endswith(".png")])
    for j in map(int, sys.argv[2:]):
        smooth(d, j, last)


if __name__ == "__main__":
    main()
