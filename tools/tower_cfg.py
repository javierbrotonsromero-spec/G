"""Writes shorts/tower.yaml (#73): four stacked slabs, the hole shrinks and changes shape on every floor."""
import os, sys
import numpy as np, yaml
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from shorts import deep_merge

t = np.linspace(0, 2 * np.pi, 160, endpoint=False)

def polar(r, turn=0.0):
    return [[round(float(a), 4), round(float(b), 4)] for a, b in zip(r * np.cos(t + turn), r * np.sin(t + turn))]

square = (abs(np.cos(t)) ** 7 + abs(np.sin(t)) ** 7) ** (-1 / 7)
SHAPES = [
    polar(0.405 * np.ones_like(t)),                          # circle
    polar(0.315 * square, np.pi / 4),                       # square, a corner towards the camera
    polar(0.315 * (1 + 0.15 * np.cos(5 * t)), np.pi / 2),   # flower
    polar(0.27 * (1 + 0.36 * np.cos(5 * t) + 0.07 * np.cos(10 * t)), np.pi / 2),   # star
]
TINTS = ['#1E9E6A', '#2482E0', '#7A3FC0', '#EE3B4E']       # easy to hard
for p in SHAPES:
    r = np.hypot(*np.array(p).T).max()
    print("outer radius %.3f" % r)
    assert r <= 0.47, "wider than the ball"
base = yaml.safe_load(open(os.path.join(ROOT, "shorts/moon_star.yaml")))
base.pop("level_overrides")
for k in ("parts", "shape_rot", "centre", "scale"):
    base["stage"].pop(k)
cfg = deep_merge(base, yaml.safe_load(open(os.path.join(ROOT, "shorts/tower_base.yaml"))))
cfg["stage"]["floors"] = [{"parts": [{"poly": p}], "tint": c} for p, c in zip(SHAPES, TINTS)]
with open(os.path.join(ROOT, "shorts/tower.yaml"), "w") as fh:
    fh.write("# #73: written by tools/tower_cfg.py from tower_base.yaml\n")
    yaml.safe_dump(cfg, fh, sort_keys=False, allow_unicode=True, width=1000)
