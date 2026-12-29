"""Writes shorts/course.yaml (#74): four stacked obstacles that squeeze, split, join and shape the gold."""
import os, sys
import numpy as np, yaml
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from shorts import deep_merge

t = np.linspace(0, 2 * np.pi, 160, endpoint=False)
rnd = lambda P: [[round(float(x), 4), round(float(y), 4)] for x, y in P]
circle = lambda r: rnd(np.stack([r * np.cos(t), r * np.sin(t)], 1))
box = lambda x0, x1, y0, y1: [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]
BAR = 0.047                                   # half width of the bar
gate = [{"poly": circle(0.405)}]
split = [{"poly": circle(0.43)}, {"poly": box(-BAR, BAR, -0.6, 0.6), "op": "sub"}]
join = [{"poly": circle(0.29)}]
h = np.stack([16 * np.sin(t) ** 3, 13 * np.cos(t) - 5 * np.cos(2 * t) - 2 * np.cos(3 * t) - np.cos(4 * t)], 1)
h = (h - [0, -2.5]) * 0.0205
heart = [{"poly": rnd(h)}]
TURN = np.arctan2(2.2, 6.37)                    # the bar and the heart face the camera
turn = lambda P: rnd(np.array(P) @ np.array([[np.cos(TURN), np.sin(TURN)], [-np.sin(TURN), np.cos(TURN)]]))
print("heart radius %.3f" % np.hypot(*h.T).max())
assert np.hypot(*h.T).max() <= 0.47, "wider than the ball"
cfg = deep_merge(yaml.safe_load(open(os.path.join(ROOT, "shorts/tower.yaml"))), yaml.safe_load(open(os.path.join(ROOT, "shorts/course_base.yaml"))))
for part in (split[1], heart[0]):
    part["poly"] = turn(part["poly"])
cfg["stage"]["floors"] = [{"parts": p, "tint": c} for p, c in zip([gate, split, join, heart], ['#7CC242', '#1FA39A', '#5B4BC4', '#E23A5C'])]
with open(os.path.join(ROOT, "shorts/course.yaml"), "w") as fh:
    fh.write("# #74: written by tools/course_cfg.py from course_base.yaml\n")
    yaml.safe_dump(cfg, fh, sort_keys=False, allow_unicode=True, width=1000)
