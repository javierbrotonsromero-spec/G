"""Writes shorts/moon_star.yaml (#66): a crescent moon with a five-pointed star between its horns."""
import os, sys
import numpy as np, yaml
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from shorts import deep_merge

base = yaml.safe_load(open(os.path.join(ROOT, "shorts/countdown.yaml")))
for k in ("level_overrides", "burst"):
    base.pop(k)
cfg = deep_merge(base, yaml.safe_load(open(os.path.join(ROOT, "shorts/moon_star_base.yaml"))))
rot = cfg["stage"]["shape_rot"]   # the star keeps a tip pointing away from the camera
c, R, r = np.array([0.225, 0.0]), 0.215, 0.105
a = np.radians(90 - rot + 36 * np.arange(10))
star = c + np.where(np.arange(10) % 2, r, R)[:, None] * np.stack([np.cos(a), np.sin(a)], 1)
assert np.hypot(*star.T).max() <= 0.47, "wider than the ball"
cfg["stage"]["parts"] = [
    {"c": [0.0, 0.0], "r": 0.455},
    {"c": [0.17, 0.0], "r": 0.355, "op": "sub"},
    {"poly": [[round(float(x), 4), round(float(y), 4)] for x, y in star]},
]
with open(os.path.join(ROOT, "shorts/moon_star.yaml"), "w") as fh:
    fh.write("# #66: written by tools/moon_star_cfg.py from moon_star_base.yaml\n")
    yaml.safe_dump(cfg, fh, sort_keys=False, allow_unicode=True, width=1000)
