"""Writes shorts/spaghetti.yaml (#65): a pasta die, 37 round holes in a hexagonal pattern.
    python3 tools/spaghetti_cfg.py [rings] [hole_radius] [pitch]"""
import os, sys
import numpy as np, yaml
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from shorts import deep_merge

a = sys.argv[1:] + [None] * 3
rings, r, p = int(a[0] or 3), float(a[1] or 0.053), float(a[2] or 0.130)
e1, e2 = p * np.array([1.0, 0.0]), p * np.array([0.5, np.sqrt(3) / 2])
C = [i * e1 + j * e2 for i in range(-rings, rings + 1) for j in range(-rings, rings + 1) if abs(i + j) <= rings]
assert max(np.hypot(*c) for c in C) + r <= 0.47, "wider than the ball"
base = yaml.safe_load(open(os.path.join(ROOT, "shorts/countdown.yaml")))
for k in ("level_overrides", "burst"):
    base.pop(k)
cfg = deep_merge(base, yaml.safe_load(open(os.path.join(ROOT, "shorts/spaghetti_base.yaml"))))
cfg["stage"]["parts"] = [{"c": [round(float(x), 4), round(float(y), 4)], "r": r} for x, y in C]
with open(os.path.join(ROOT, "shorts/spaghetti.yaml"), "w") as fh:
    fh.write("# #65: written by tools/spaghetti_cfg.py from spaghetti_base.yaml\n")
    yaml.safe_dump(cfg, fh, sort_keys=False, allow_unicode=True, width=1000)
print(len(C), "holes")
