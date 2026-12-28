"""Writes shorts/butterfly.yaml (#70): a butterfly, four wings and a slim body, five separate cuts."""
import os, sys
import numpy as np, yaml
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from shorts import deep_merge

t = np.linspace(0, 2 * np.pi, 80, endpoint=False)

def wing(tip, deg, L, W, p, s):
    """drop with its narrow end at `tip`, opening towards `deg`; p > 1 narrows the tip"""
    a = np.radians(deg)
    u, v = L * (1 - np.cos(t)) / 2, W * np.sin(t) * np.sin(t / 2) ** p
    x, y = tip[0] + u * np.cos(a) - v * np.sin(a), tip[1] + u * np.sin(a) + v * np.cos(a)
    return np.stack([s * x, y], 1)

shapes = [wing((0.070, 0.030), 48, 0.395, 0.185, 1.0, s) for s in (-1, 1)]
shapes += [wing((0.070, -0.060), -55, 0.345, 0.150, 1.0, s) for s in (-1, 1)]
shapes.append(np.stack([0.036 * np.cos(t), 0.250 * np.sin(t)], 1))
r = max(np.hypot(*p.T).max() for p in shapes)
print("outer radius %.3f" % r)
assert r <= 0.47, "wider than the ball"
base = yaml.safe_load(open(os.path.join(ROOT, "shorts/moon_star.yaml")))
cfg = deep_merge(base, yaml.safe_load(open(os.path.join(ROOT, "shorts/butterfly_base.yaml"))))
cfg["stage"]["parts"] = [{"poly": [[round(float(x), 4), round(float(y), 4)] for x, y in p]} for p in shapes]
with open(os.path.join(ROOT, "shorts/butterfly.yaml"), "w") as fh:
    fh.write("# #70: written by tools/butterfly_cfg.py from butterfly_base.yaml\n")
    yaml.safe_dump(cfg, fh, sort_keys=False, allow_unicode=True, width=1000)
