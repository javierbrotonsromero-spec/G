#!/usr/bin/env python3
"""ref/compare_XX.png: reference frame (left) next to our render (right).
    python3 tools/compare.py OUT.png RENDER.png [ref_time_s ...]"""
import subprocess, sys
from PIL import Image, ImageDraw
out, ren = sys.argv[1], sys.argv[2]
times = [float(t) for t in sys.argv[3:]] or [29.0]
H = 960
tiles = []
for t in times:
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(t), "-i", "ref/referencia.mp4", "-frames:v", "1",
                          "-f", "image2pipe", "-vcodec", "png", "-"], capture_output=True).stdout
    import io
    im = Image.open(io.BytesIO(raw)).convert("RGB")
    tiles.append(im.resize((int(im.width * H / im.height), H)))
r = Image.open(ren).convert("RGB")
tiles.append(r.resize((int(r.width * H / r.height), H)))
W = sum(t.width for t in tiles)
canvas = Image.new("RGB", (W, H + 30), "white")
x = 0
d = ImageDraw.Draw(canvas)
for i, t in enumerate(tiles):
    canvas.paste(t, (x, 30))
    d.text((x + 6, 8), "REFERENCIA" if i < len(tiles) - 1 else "GOLDTEXTURES (nuevo)", fill="black")
    x += t.width
canvas.save(out)
