"""Writes shorts/pizza.yaml (#69): a pizza cutter, a round opening split in eight wedges by thin spokes."""
import os, sys
import numpy as np, yaml
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from shorts import deep_merge

R, w, n = 0.43, 0.030, 8      # opening, spoke width, slices
base = yaml.safe_load(open(os.path.join(ROOT, "shorts/moon_star.yaml")))
cfg = deep_merge(base, yaml.safe_load(open(os.path.join(ROOT, "shorts/pizza_base.yaml"))))
parts = []
for k in range(n):
    a0, a1 = 2 * np.pi * k / n, 2 * np.pi * (k + 1) / n
    m, off = (a0 + a1) / 2, (w / 2) / np.sin(np.pi / n)
    tip = off * np.array([np.cos(m), np.sin(m)])
    d = np.arcsin(w / 2 / R)
    arc = np.linspace(a0 + d, a1 - d, 40)
    P = np.vstack([tip, np.stack([R * np.cos(arc), R * np.sin(arc)], 1)])
    parts.append({"poly": [[round(float(x), 4), round(float(y), 4)] for x, y in P]})
cfg["stage"]["parts"] = parts
with open(os.path.join(ROOT, "shorts/pizza.yaml"), "w") as fh:
    fh.write("# #69: written by tools/pizza_cfg.py from pizza_base.yaml\n")
    yaml.safe_dump(cfg, fh, sort_keys=False, allow_unicode=True, width=1000)
