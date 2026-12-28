"""Writes shorts/paw.yaml (#68): a paw print, one big pad and four toes."""
import os, sys
import numpy as np, yaml
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from shorts import deep_merge

t = np.linspace(0, 2 * np.pi, 72, endpoint=False)

def ellipse(cx, cy, rx, ry, deg):
    a = np.radians(deg)
    x, y = rx * np.cos(t), ry * np.sin(t)
    return np.stack([cx + x * np.cos(a) - y * np.sin(a), cy + x * np.sin(a) + y * np.cos(a)], 1)

# pad: rounded triangle with a soft dent at the bottom
r = 0.205 * (1 + 0.13 * np.cos(3 * (t - np.pi / 2)) - 0.10 * np.exp(-((t - 1.5 * np.pi) / 0.35) ** 2))
pad = np.stack([1.12 * r * np.cos(t), -0.175 + r * np.sin(t)], 1)
shapes = [pad] + [ellipse(s * x, y, rx, ry, -s * d) for s in (-1, 1) for x, y, rx, ry, d in ((0.115, 0.265, 0.082, 0.132, 6), (0.325, 0.095, 0.074, 0.120, 24))]
print("outer radius %.3f" % max(np.hypot(*p.T).max() for p in shapes))
assert max(np.hypot(*p.T).max() for p in shapes) <= 0.47, "wider than the ball"
base = yaml.safe_load(open(os.path.join(ROOT, "shorts/moon_star.yaml")))
cfg = deep_merge(base, yaml.safe_load(open(os.path.join(ROOT, "shorts/paw_base.yaml"))))
cfg["stage"]["parts"] = [{"poly": [[round(float(x), 4), round(float(y), 4)] for x, y in p]} for p in shapes]
with open(os.path.join(ROOT, "shorts/paw.yaml"), "w") as fh:
    fh.write("# #68: written by tools/paw_cfg.py from paw_base.yaml\n")
    yaml.safe_dump(cfg, fh, sort_keys=False, allow_unicode=True, width=1000)
