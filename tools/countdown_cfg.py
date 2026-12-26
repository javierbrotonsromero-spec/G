"""Writes shorts/countdown.yaml (#62): each % Soft level falls on a different number, 10 down to 1.
The numbers are stencils: the islands of 10, 9, 8, 6 and 4 hang from thin concrete bridges."""
import copy, os, sys
import numpy as np, yaml
from fontTools.ttLib import TTFont
from fontTools.pens.recordingPen import DecomposingRecordingPen
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from bb.post import find_font

FONT = TTFont(find_font("Inter Black"))
GS, CMAP = FONT.getGlyphSet(), FONT.getBestCmap()
BR = 0.055                      # bridge width
RMAX = 0.465


def rings(ch):
    pen = DecomposingRecordingPen(GS); GS[CMAP[ord(ch)]].draw(pen)
    out, cur = [], []
    for op, a in pen.value:
        if op == "moveTo": cur = [a[0]]
        elif op == "lineTo": cur.append(a[0])
        elif op == "curveTo":
            p0, (p1, p2, p3) = np.array(cur[-1], float), map(lambda q: np.array(q, float), a)
            cur += [tuple((1-t)**3*p0+3*(1-t)**2*t*p1+3*(1-t)*t*t*p2+t**3*p3) for t in np.linspace(0, 1, 9)[1:]]
        elif op == "qCurveTo":
            pts = [np.array(q, float) for q in a]
            on = np.array(cur[-1], float)
            for i, c in enumerate(pts[:-1]):
                e = pts[-1] if i == len(pts) - 2 else (c + pts[i + 1]) / 2
                cur += [tuple((1-t)**2*on+2*(1-t)*t*c+t*t*e) for t in np.linspace(0, 1, 7)[1:]]
                on = e
        elif op in ("closePath", "endPath"):
            R = np.array(cur)
            if np.allclose(R[0], R[-1]): R = R[:-1]
            out.append(R)
    return out


def area(R):
    x, y = R.T
    return 0.5 * (x * np.roll(y, -1) - np.roll(x, -1) * y).sum()


def number(n):
    x, solid, holes = 0.0, [], []
    for ch in str(n):
        rs = rings(ch)
        big = max(rs, key=lambda r: abs(area(r)))
        x0 = x - min(r[:, 0].min() for r in rs)
        for r in rs:
            r = r + [x0, 0]
            (solid if area(r) * area(big) > 0 else holes).append(r)
        x = max(r[:, 0].max() for r in solid) + 0.10 * 2048 * 0.72
    P = np.concatenate(solid)
    c = (P.min(0) + P.max(0)) / 2
    k = RMAX / np.hypot(*(P - c).T).max()
    f = lambda r: (r - c) * k
    return [f(r) for r in solid], [f(r) for r in holes]


def parts(n):
    solid, holes = number(n)
    out = [{"poly": np.round(r, 4).tolist()} for r in solid]
    for h in holes:
        out.append({"poly": np.round(h, 4).tolist(), "op": "sub"})
        (x0, y0), (x1, y1) = h.min(0), h.max(0)
        x = (x0 + x1) / 2
        ym = (y0 + y1) / 2
        up = {10: [1, -1], 9: [1], 8: [1] if y0 > 0 else [-1], 6: [-1], 4: [-1]}[n]
        for s in up:
            a, b = sorted((ym, s * 0.7))
            if n == 4:                                   # out through the left diagonal
                u, v, o = np.array([-0.835, 0.55]), np.array([0.55, 0.835]) * BR / 2, np.array([x, ym - 0.03])
                out.append({"poly": np.round([o - v, o + v, o + v + u, o - v + u], 4).tolist(), "op": "sub"})
            else:
                out.append({"poly": [[round(x - BR/2, 4), a], [round(x + BR/2, 4), a], [round(x + BR/2, 4), b], [round(x - BR/2, 4), b]], "op": "sub"})
    for p in out: p["poly"] = [[float(u), float(v)] for u, v in p["poly"]]
    return out


if __name__ == "__main__":
    base = yaml.safe_load(open(os.path.join(ROOT, "shorts/new_year_27.yaml")))
    extra = yaml.safe_load(open(os.path.join(ROOT, "shorts/countdown_base.yaml")))
    from shorts import deep_merge
    cfg = deep_merge(base, extra)
    cfg["stage"]["parts"] = parts(10)
    cfg["level_overrides"] = [{"stage": {"parts": parts(10 - i)}} for i in range(10)]
    for i, o in (extra.get("tweaks") or {}).items():             # per-level physics / timing
        cfg["level_overrides"][int(i)].update(o)
    cfg.pop("tweaks", None)
    with open(os.path.join(ROOT, "shorts/countdown.yaml"), "w") as fh:
        fh.write("# #62: written by tools/countdown_cfg.py from countdown_base.yaml\n")
        yaml.safe_dump(cfg, fh, sort_keys=False, allow_unicode=True, width=1000)
