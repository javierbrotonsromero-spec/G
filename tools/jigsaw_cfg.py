"""Writes shorts/jigsaw.yaml (#72): four interlocking jigsaw pieces (2x2), thin walls between them."""
import os, sys
import numpy as np, yaml, contourpy
from scipy.ndimage import distance_transform_edt as edt
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from shorts import deep_merge

H, POW, GAP = 0.372, 4.5, 0.042       # half side, squareness, wall between pieces
KY, KO, KR = 0.195, 0.055, 0.078      # knob: place along the seam, centre offset, radius
TURN, STRETCH = np.radians(-12), np.array([0.82, 1.074])
N = 1001
g = np.linspace(-0.5, 0.5, N)
X, Y = np.meshgrid(g, g)

def knob(k):
    """knob of the seam number k (quarter turns)"""
    c = np.array([KO, KY])
    for _ in range(k):
        c = np.array([-c[1], c[0]])
    return np.hypot(X - c[0], Y - c[1]) < KR

# square with gently swollen sides: flat gold faces burn out white
square = (abs(X) ** POW + abs(Y) ** POW) < H ** POW
q = np.where(square, -edt(square), edt(~square)) / (N - 1)
quads = [(X < 0) & (Y > 0), (X < 0) & (Y < 0), (X > 0) & (Y < 0), (X > 0) & (Y > 0)]   # quarter turns from the upper left
shapes = []
for k in range(4):
    m = ((quads[k] & square) | knob(k)) & ~knob((k + 1) % 4)
    # walls only between pieces: keep the outer edge of the square where it is
    other = edt(~(square & ~m)) / (N - 1)
    f = np.minimum(np.where(m, other, -other) - GAP / 2, -q + 0.0)
    # round the corners a little (opening)
    o = f > 0
    o = edt(o) / (N - 1) > 0.012
    s = 0.012 - np.where(o, -edt(o), edt(~o)) / (N - 1)
    ln = max(contourpy.contour_generator(g, g, s).lines(0.0), key=len)
    # smooth and thin out
    for _ in range(12):
        ln = np.concatenate([ln[-2:-1], ln, ln[1:2]]) if np.allclose(ln[0], ln[-1]) else ln
        ln = (ln[:-2] + 2 * ln[1:-1] + ln[2:]) / 4
    d = np.r_[0, np.cumsum(np.hypot(*np.diff(ln, axis=0).T))]
    u = np.linspace(0, d[-1], 130)[:-1]
    shapes.append(np.stack([np.interp(u, d, ln[:, 0]), np.interp(u, d, ln[:, 1])], 1))
# turned a little and stretched away from the camera, so that it looks square from above at 3/4
c, s = np.cos(TURN), np.sin(TURN)
shapes = [(p @ np.array([[c, s], [-s, c]])) * STRETCH for p in shapes]
r = max(np.hypot(*p.T).max() for p in shapes)
print("outer radius %.3f" % r, [len(p) for p in shapes])
assert r <= 0.47, "wider than the ball"
if len(sys.argv) > 1:                 # quick look: jigsaw_cfg.py out.png
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (600, 600), "#43267A"); dr = ImageDraw.Draw(im)
    dr.ellipse([300 - 282, 18, 582, 582], outline="#ccaa44")
    for p in shapes: dr.polygon([(300 + 600 * x, 300 - 600 * y) for x, y in p], fill="#FBE6D6")
    im.save(sys.argv[1])
base = yaml.safe_load(open(os.path.join(ROOT, "shorts/moon_star.yaml")))
cfg = deep_merge(base, yaml.safe_load(open(os.path.join(ROOT, "shorts/jigsaw_base.yaml"))))
cfg["stage"]["parts"] = [{"poly": [[round(float(x), 4), round(float(y), 4)] for x, y in p]} for p in shapes]
with open(os.path.join(ROOT, "shorts/jigsaw.yaml"), "w") as fh:
    fh.write("# #72: written by tools/jigsaw_cfg.py from jigsaw_base.yaml\n")
    yaml.safe_dump(cfg, fh, sort_keys=False, allow_unicode=True, width=1000)
