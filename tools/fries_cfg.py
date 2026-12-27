"""Writes shorts/fries.yaml (#67): a french fry cutter, a 5 x 5 grid of square holes with thin walls."""
import os, sys
import numpy as np, yaml
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from shorts import deep_merge

h, p = 0.056, 0.135   # half side of a hole, pitch
base = yaml.safe_load(open(os.path.join(ROOT, "shorts/spaghetti.yaml")))
cfg = deep_merge(base, yaml.safe_load(open(os.path.join(ROOT, "shorts/fries_base.yaml"))))
C = [(i * p, j * p) for i in range(-2, 3) for j in range(-2, 3)]
assert np.hypot(2 * p + h, 2 * p + h) <= 0.47, "wider than the ball"
cfg["stage"]["parts"] = [{"poly": [[round(x + a * h, 4), round(y + b * h, 4)] for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]} for x, y in C]
with open(os.path.join(ROOT, "shorts/fries.yaml"), "w") as fh:
    fh.write("# #67: written by tools/fries_cfg.py from fries_base.yaml\n")
    yaml.safe_dump(cfg, fh, sort_keys=False, allow_unicode=True, width=1000)
