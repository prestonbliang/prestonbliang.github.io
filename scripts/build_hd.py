#!/usr/bin/env python3
"""Make one share of the sharp 1080p film pictures (frames/h/) with the Real-ESRGAN compact upscaler.

  python3 scripts/build_hd.py JOINED.mp4 WEIGHTS.pth SHARE SHARES OUT_DIR

The film's pictures are split into SHARES equal parts so several machines can work at once; this makes
part SHARE (counting from 0). Each output file holds four pictures in a 2x2 grid (3840x2160), named like
the files in frames/d/. The AI picture is mixed with a plain enlargement so fine texture is kept.
"""
import os, subprocess, sys, tempfile, time
import numpy as np, torch, torch.nn as nn, torch.nn.functional as F
from PIL import Image

PER, W, H, MIX, QUALITY = 4, 1920, 1080, 0.7, 60


class SRVGGNetCompact(nn.Module):  # the network of realesr-general-x4v3
    def __init__(s, nf=64, nc=32, up=4):
        super().__init__(); s.up = up
        b = [nn.Conv2d(3, nf, 3, 1, 1), nn.PReLU(num_parameters=nf)]
        for _ in range(nc):
            b += [nn.Conv2d(nf, nf, 3, 1, 1), nn.PReLU(num_parameters=nf)]
        b += [nn.Conv2d(nf, 3 * up * up, 3, 1, 1)]
        s.body = nn.ModuleList(b); s.upsampler = nn.PixelShuffle(up)

    def forward(s, x):
        o = x
        for m in s.body:
            o = m(o)
        return s.upsampler(o) + F.interpolate(x, scale_factor=s.up, mode="nearest")


def main():
    joined, weights, share, shares, out = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), sys.argv[5]
    count = int(subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0",
                                "-show_entries", "stream=nb_read_frames", "-of", "csv=p=0", joined],
                               check=True, capture_output=True, text=True).stdout.strip().split(",")[0])
    files = count // PER
    per_share = -(-files // shares)
    q0, q1 = share * per_share, min(files, (share + 1) * per_share)
    os.makedirs(out, exist_ok=True)
    if q0 >= q1:
        return
    torch.set_num_threads(os.cpu_count() or 2)
    net = SRVGGNetCompact(); sd = torch.load(weights, map_location="cpu", weights_only=True)
    net.load_state_dict(sd.get("params", sd)); net.eval()
    with tempfile.TemporaryDirectory() as tmp:
        a, b = q0 * PER, q1 * PER - 1
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", joined, "-vf", f"select='between(n\\,{a}\\,{b})'",
                        "-fps_mode", "passthrough", "-start_number", str(a), os.path.join(tmp, "%05d.png")], check=True)
        t0 = time.time()
        with torch.inference_mode():
            for q in range(q0, q1):
                grid = Image.new("RGB", (W * 2, H * 2))
                for j in range(PER):
                    src = Image.open(os.path.join(tmp, "%05d.png" % (q * PER + j))).convert("RGB")
                    x = torch.from_numpy(np.asarray(src, dtype=np.float32) / 255.).permute(2, 0, 1)[None]
                    y = F.interpolate(net(x).clamp_(0, 1), size=(H, W), mode="area")
                    ai = Image.fromarray((y[0].permute(1, 2, 0).numpy() * 255 + .5).astype(np.uint8))
                    pic = Image.blend(src.resize((W, H), Image.LANCZOS), ai, MIX)
                    grid.paste(pic, ((j % 2) * W, (j // 2) * H))
                grid.save(os.path.join(out, "%04d.webp" % (q + 1)), quality=QUALITY, method=4)
                print(f"file {q + 1} ({q - q0 + 1}/{q1 - q0}) {time.time() - t0:.0f}s", flush=True)


main()
