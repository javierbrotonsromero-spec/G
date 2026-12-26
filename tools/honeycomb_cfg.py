"""Writes shorts/honeycomb_drip.yaml (#63): a honeycomb of hexagonal cells; the gold leaves as a bundle of sticks.
    python3 tools/honeycomb_cfg.py [rings] [cell_radius] [wall] [out.yaml]"""
import os, sys
import numpy as np, yaml
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from shorts import deep_merge


def cells(rings, r, wall):
    p = r * np.sqrt(3) + wall                      # centre distance; flats face the neighbours
    a = np.radians(np.arange(0, 360, 60))
    hexa = r * np.stack([np.cos(a), np.sin(a)], 1)
    e1, e2 = p * np.array([np.cos(np.pi / 6), 0.5]), p * np.array([0.0, 1.0])
    out = [hexa + i * e1 + j * e2 for i in range(-rings, rings + 1) for j in range(-rings, rings + 1) if abs(i + j) <= rings]
    assert max(np.hypot(*c.T).max() for c in out) <= 0.47, "wider than the ball"
    return [{"poly": [[round(float(x), 4), round(float(y), 4)] for x, y in c]} for c in out]


if __name__ == "__main__":
    a = sys.argv[1:] + [None] * 4
    rings, r, wall = int(a[0] or 1), float(a[1] or 0.134), float(a[2] or 0.046)
    base = yaml.safe_load(open(os.path.join(ROOT, "shorts/countdown.yaml")))
    for k in ("level_overrides", "burst"):
        base.pop(k)
    cfg = deep_merge(base, yaml.safe_load(open(os.path.join(ROOT, "shorts/honeycomb_base.yaml"))))
    cfg["stage"]["parts"] = cells(rings, r, wall)
    with open(a[3] or os.path.join(ROOT, "shorts/honeycomb_drip.yaml"), "w") as fh:
        fh.write("# #63: written by tools/honeycomb_cfg.py from honeycomb_base.yaml\n")
        yaml.safe_dump(cfg, fh, sort_keys=False, allow_unicode=True, width=1000)
