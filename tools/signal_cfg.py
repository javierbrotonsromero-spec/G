"""Writes shorts/signal.yaml (#71): the wireless signal symbol, a dot and three arcs, four separate cuts."""
import os, sys
import numpy as np, yaml
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from shorts import deep_merge

CY = -0.375                                  # centre of the arcs and of the dot
ARCS = [(0.180, 0.308), (0.356, 0.484), (0.532, 0.660)]
HALF = np.radians(41)                        # half opening of the arcs

def arc(r0, r1):
    """ring sector around +y with round ends"""
    rm, h = (r0 + r1) / 2, (r1 - r0) / 2
    a = np.linspace(-HALF, HALF, 40)
    b = np.linspace(0, np.pi, 14)[1:-1]
    out = np.stack([r1 * np.sin(a), r1 * np.cos(a)], 1)
    inn = np.stack([r0 * np.sin(a), r0 * np.cos(a)], 1)[::-1]
    def cap(s):
        n, tg = np.array([np.sin(s * HALF), np.cos(HALF)]), np.array([np.cos(HALF), -s * np.sin(HALF)]) * s
        return rm * n + h * (np.cos(b)[:, None] * n * s + np.sin(b)[:, None] * tg)
    return np.concatenate([out, cap(1), inn, cap(-1)]) + [0, CY]

t = np.linspace(0, 2 * np.pi, 48, endpoint=False)
shapes = [np.stack([0.085 * np.cos(t), CY + 0.085 * np.sin(t)], 1)] + [arc(*r) for r in ARCS]
r = max(np.hypot(*p.T).max() for p in shapes)
print("outer radius %.3f" % r)
assert r <= 0.47, "wider than the ball"
base = yaml.safe_load(open(os.path.join(ROOT, "shorts/moon_star.yaml")))
cfg = deep_merge(base, yaml.safe_load(open(os.path.join(ROOT, "shorts/signal_base.yaml"))))
cfg["stage"]["parts"] = [{"poly": [[round(float(x), 4), round(float(y), 4)] for x, y in p]} for p in shapes]
with open(os.path.join(ROOT, "shorts/signal.yaml"), "w") as fh:
    fh.write("# #71: written by tools/signal_cfg.py from signal_base.yaml\n")
    yaml.safe_dump(cfg, fh, sort_keys=False, allow_unicode=True, width=1000)
