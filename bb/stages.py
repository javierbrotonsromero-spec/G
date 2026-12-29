"""Obstacles ("stages") and gold objects for the GoldTextures shorts.

Each stage provides the same geometry twice: as a signed distance field for
the solver (numpy) and as Blender meshes (concrete + gold trims). Objects
provide a collision surface, an inside test (for the cage) and a dense
render surface.

stages:  hole   concrete block, countersunk hole with a gold rim
         ridge  concrete block with a rounded concrete ridge, gold apex
         gap    two concrete blocks with a gap between them
objects: ball   sphere
         bar    capsule lying along X"""
import math

import numpy as np

from .meshgen import icosphere, revolve_profile


# =========================================================== SDF primitives
def sd_box(P, c, h, r=0.0):
    q = np.abs(P - np.asarray(c)) - (np.asarray(h) - r)
    return np.linalg.norm(np.maximum(q, 0), axis=1) + np.minimum(q.max(1), 0) - r


def sd_poly2(p, V):
    """Exact 2D polygon SDF (iq), p: (n,2), V: (m,2) CCW or CW."""
    d = ((p - V[0]) ** 2).sum(1)
    s = np.ones(len(p))
    m = len(V)
    for i in range(m):
        j = (i - 1) % m
        e = V[j] - V[i]
        w = p - V[i]
        b = w - e * np.clip((w @ e) / (e @ e), 0, 1)[:, None]
        d = np.minimum(d, (b * b).sum(1))
        c1 = p[:, 1] >= V[i][1]
        c2 = p[:, 1] < V[j][1]
        c3 = e[0] * w[:, 1] > e[1] * w[:, 0]
        flip = (c1 & c2 & c3) | (~c1 & ~c2 & ~c3)
        s = np.where(flip, -s, s)
    return s * np.sqrt(d)


class World:
    def __init__(self, fns):
        self.fns = fns

    def sdf(self, P, t=0.0):
        # obstacles flagged `timed` move (e.g. spinning blades) and take the time
        return np.min([f(P, t) if getattr(f, "timed", False) else f(P) for f in self.fns], axis=0)

    def sdf_grad(self, P, t=0.0, eps=1e-3):
        d = self.sdf(P, t)
        g = np.empty_like(P)
        for k in range(3):
            o = np.zeros(3)
            o[k] = eps
            g[:, k] = self.sdf(P + o, t) - self.sdf(P - o, t)
        return d, g / np.maximum(np.linalg.norm(g, axis=1, keepdims=True), 1e-9)


# =========================================================== stages
class Stage:
    top = 1.2
    floor = 0.0          # z of the ground plane; None: floating obstacle, no ground

    def world(self):
        extra = [] if self.floor is None else [lambda P, z=self.floor: P[:, 2] - z]
        return World(self.sdfs() + extra)


class HoleStage(Stage):
    def __init__(self, hw=0.85, H=1.2, hole=0.15, sink=0.3, sink_depth=0.07, bevel=0.03, depth=0.2):
        self.hw, self.H, self.top, self.depth = hw, H, H, depth
        self.rh, self.rs, self.ds, self.bev = hole, sink, sink_depth, bevel

    def sdfs(self):
        hw, H = self.hw, self.H
        k = (self.rs - self.rh) / self.ds

        def f(P):
            d = sd_box(P, (0, 0, H / 2), (hw, hw, H / 2), self.bev)
            r = np.hypot(P[:, 0], P[:, 1])
            cut = (r - self.rh - k * np.maximum(0.0, P[:, 2] - (H - self.ds))) / math.sqrt(1 + k * k)
            # blind hole: closed `depth` below the top
            cut = np.maximum(cut, -(P[:, 2] - (H - self.depth)))
            return np.maximum(d, -cut)
        return [f]

    def build(self, g, mats):
        import bpy
        hw, H = self.hw, self.H
        body = _box_mesh(g, "Block", (0, 0, H / 2), (hw, hw, H / 2), mats["concrete"], self.bev)
        k = (self.rs - self.rh) / self.ds
        prof = [(0.0, H - self.depth), (self.rh, H - self.depth), (self.rh, H - self.ds), (self.rs, H),
                (self.rs + k * 0.2, H + 0.2), (0.0, H + 0.2)]
        cv, cf = revolve_profile(prof, 160)
        cut = g.mesh_object("Cutter", cv, cf, smooth=False)
        boo = body.modifiers.new("hole", "BOOLEAN")
        boo.operation = "DIFFERENCE"
        boo.object = cut
        g.bake(body)
        bpy.data.objects.remove(cut)
        _smooth_by_angle(body)
        # gold rim at the edge of the countersink + edge frame + top inlay
        _torus(g, "HoleRim", self.rs + 0.004, 0.011, H - 0.004, mats["trim"])
        _edge_frame(g, (0, 0, H / 2), (hw, hw, H / 2), 0.04, mats["trim"])
        _inlay(g, hw * 0.84, 0.11, H, mats["trim"])


class RidgeStage(Stage):
    def __init__(self, hw=0.85, H=1.0, ridge_h=0.34, ridge_w=0.30, r=0.05, bevel=0.03):
        self.hw, self.H = hw, H
        self.rh, self.rw, self.r, self.bev = ridge_h, ridge_w, r, bevel
        self.top = H + ridge_h

    def _tri(self):
        H, rh, rw = self.H, self.rh - self.r, self.rw - self.r
        return np.array([[-rw, H - 0.05], [rw, H - 0.05], [0.0, H + rh]])

    def sdfs(self):
        hw, H = self.hw, self.H
        T = self._tri()

        def block(P):
            return sd_box(P, (0, 0, H / 2), (hw, hw, H / 2), self.bev)

        def ridge(P):   # runs along Y: its triangular profile faces the camera
            d2 = sd_poly2(P[:, [0, 2]], T) - self.r
            dy = np.abs(P[:, 1]) - (hw - 0.04)
            return np.maximum(d2, dy)
        return [block, ridge]

    def build(self, g, mats):
        hw, H = self.hw, self.H
        _box_mesh(g, "Block", (0, 0, H / 2), (hw, hw, H / 2), mats["concrete"], self.bev)
        _edge_frame(g, (0, 0, H / 2), (hw, hw, H / 2), 0.03, mats["trim"])
        # ridge: rounded triangular prism, built as a 2D offset profile
        T = self._tri()
        prof = _offset_poly(T, self.r, 24)
        ys = (-(hw - 0.04), hw - 0.04)
        n = len(prof)
        verts = [(x, y, z) for y in ys for (x, z) in prof]
        faces = [(i, n + i, n + (i + 1) % n, (i + 1) % n) for i in range(n)]
        faces.append(tuple(range(n)))
        faces.append(tuple(range(n, 2 * n))[::-1])
        ob = g.mesh_object("Ridge", verts, faces, mats["concrete"])
        _smooth_by_angle(ob, 40)
        # gold strip along the apex + gold ends
        apex = T[2] + np.array([0, self.r])
        ob = _cyl_x(g, "Apex", ys[0], ys[1], 0.0, apex[1] - 0.004, 0.022, mats["trim"])
        ob.rotation_euler = (0, 0, math.pi / 2)


class GapStage(Stage):
    def __init__(self, gap=0.5, block_w=0.55, depth=0.55, H=1.2, bevel=0.03):
        self.gap, self.bw, self.dp, self.H, self.bev = gap, block_w, depth, H, bevel
        self.top = H

    def _boxes(self):
        cx = self.gap / 2 + self.bw / 2
        return [((-cx, 0, self.H / 2), (self.bw / 2, self.dp, self.H / 2)),
                ((cx, 0, self.H / 2), (self.bw / 2, self.dp, self.H / 2))]

    def sdfs(self):
        return [(lambda P, c=c, h=h: sd_box(P, c, h, self.bev)) for c, h in self._boxes()]

    def build(self, g, mats):
        for i, (c, h) in enumerate(self._boxes()):
            _box_mesh(g, f"Block{i}", c, h, mats["concrete"], self.bev)
            _edge_frame(g, c, h, 0.03, mats["trim"])


class FunnelStage(Stage):
    """Floating funnel of concrete rings held by slanted struts. The object
    falls in from above; the softer it is, the deeper it squeezes, and the
    softest ones flow out through the bottom ring."""
    floor = None

    def __init__(self, z0=1.8, n=6, R_top=0.50, R_bot=0.27, pitch=0.13, tube=0.045,
                 struts=3, strut_r=0.028, phase=90.0):
        self.z0, self.n, self.pitch, self.tube = z0, n, pitch, tube
        self.R = [R_bot + (R_top - R_bot) * i / (n - 1) for i in range(n)]
        self.zs = [z0 + i * pitch for i in range(n)]
        self.top = self.zs[-1] + tube
        self.struts, self.strut_r, self.phase = struts, strut_r, phase

    def _strut_segments(self):
        out = []
        off = self.tube + self.strut_r * 0.6
        for k in range(self.struts):
            a = math.radians(self.phase) + 2 * math.pi * k / self.struts
            d = np.array([math.cos(a), math.sin(a), 0.0])
            p0 = d * (self.R[0] + off) + np.array([0, 0, self.zs[0] - 0.05])
            p1 = d * (self.R[-1] + off) + np.array([0, 0, self.zs[-1]])
            out.append((p0, p1))
        return out

    def sdfs(self):
        R, zs, tube = np.array(self.R), np.array(self.zs), self.tube

        def rings(P):
            q = np.hypot(P[:, 0], P[:, 1])[:, None] - R[None]
            return (np.sqrt(q * q + (P[:, 2:3] - zs[None]) ** 2) - tube).min(1)
        fns = [rings]
        for p0, p1 in self._strut_segments():
            def cap(P, a=p0, b=p1, r=self.strut_r):
                ba = b - a
                h = np.clip(((P - a) @ ba) / (ba @ ba), 0, 1)
                return np.linalg.norm(P - a - h[:, None] * ba, axis=1) - r
            fns.append(cap)
        return fns

    def build(self, g, mats):
        for i, (R, z) in enumerate(zip(self.R, self.zs)):
            _torus(g, f"Ring{i}", R, self.tube, z, mats["concrete"], seg=128, segm=24)
        for k, (p0, p1) in enumerate(self._strut_segments()):
            _capsule(g, f"Strut{k}", p0, p1, self.strut_r, mats["concrete"])


class PlateStage(Stage):
    """Floating polygonal concrete slab (hexagon by default) with a countersunk
    hole right through it. Hard levels stay on top; soft ones squeeze through
    the hole and fall out of the bottom of the shot."""
    floor = None

    def __init__(self, zc=1.0, T=0.22, A=0.95, sides=6, rot=30.0, hole=0.26, sink=0.38,
                 sink_depth=0.07, bevel=0.025, lobes=0, lobe_amp=0.0, lobe_rot=0.0, lobe_shape="flower",
                 star=0.0, corner=0.0):
        self.zc, self.T, self.A, self.n, self.rot = zc, T, A, sides, rot
        # star > 0: star-shaped slab with `sides` points; inner corners at radius star*A
        self.star = star
        # corner > 0: regular polygon with corners rounded to this radius
        self.corner = corner
        # lobes > 0: flower-shaped hole, radius scaled by 1 + lobe_amp*cos(lobes*(theta - lobe_rot))
        self.lobes, self.lamp, self.lrot = lobes, lobe_amp, math.radians(lobe_rot)
        self.lshape = lobe_shape  # "flower" (cosine petals) or "star" (straight-edged points)
        self.rh, self.rs, self.ds, self.bev = hole, sink, sink_depth, bevel
        self.top = zc + T / 2

    def _poly(self):
        # regular polygon with inradius A
        Rc = self.A / math.cos(math.pi / self.n)
        a0 = math.radians(self.rot)
        if self.star:
            Ri = self.star * self.A
            return np.array([((Rc if i % 2 == 0 else Ri) * math.cos(a0 + math.pi * i / self.n),
                              (Rc if i % 2 == 0 else Ri) * math.sin(a0 + math.pi * i / self.n))
                             for i in range(2 * self.n)])
        if self.corner:
            rc, m = self.corner, 8
            dc = (self.A - rc) / math.cos(math.pi / self.n)
            pts = []
            for i in range(self.n):
                ai = a0 + 2 * math.pi * i / self.n
                for k in range(m + 1):
                    t = ai - math.pi / self.n + 2 * math.pi / self.n * k / m
                    pts.append((dc * math.cos(ai) + rc * math.cos(t), dc * math.sin(ai) + rc * math.sin(t)))
            return np.array(pts)
        return np.array([(Rc * math.cos(a0 + 2 * math.pi * i / self.n),
                          Rc * math.sin(a0 + 2 * math.pi * i / self.n)) for i in range(self.n)])

    def _scale(self, th):
        if not self.lobes:
            return 1.0
        if self.lshape == "star":
            u = np.mod(self.lobes * (th - self.lrot) / (2 * math.pi), 1.0)
            return 1.0 + self.lamp * (1.0 - 4.0 * np.abs(u - np.round(u)))
        return 1.0 + self.lamp * np.cos(self.lobes * (th - self.lrot))

    def sdfs(self):
        V = self._poly()
        zc, T, top = self.zc, self.T, self.top
        k = (self.rs - self.rh) / self.ds

        def f(P):
            dxy = sd_poly2(P[:, :2], V) + self.bev
            dz = np.abs(P[:, 2] - zc) - T / 2 + self.bev
            q = np.stack([np.maximum(dxy, 0), np.maximum(dz, 0)], 1)
            d = np.linalg.norm(q, axis=1) + np.minimum(np.maximum(dxy, dz), 0) - self.bev
            r = np.hypot(P[:, 0], P[:, 1])
            s = self._scale(np.arctan2(P[:, 1], P[:, 0]))
            smin = 1.0 - (self.lamp if self.lobes else 0.0)
            cut = (r / s - self.rh - k * np.maximum(0.0, P[:, 2] - (top - self.ds))) / math.sqrt(1 + k * k) * smin
            return np.maximum(d, -cut)
        return [f]

    def build(self, g, mats):
        import bpy
        V = self._poly()
        n, z0, z1 = len(V), self.zc - self.T / 2, self.top
        verts = [(x, y, z0) for x, y in V] + [(x, y, z1) for x, y in V]
        faces = [tuple(range(n - 1, -1, -1)), tuple(range(n, 2 * n))]
        faces += [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
        body = g.mesh_object("Plate", verts, faces, mats["concrete"], smooth=False)
        k = (self.rs - self.rh) / self.ds
        prof = [(0.0, z0 - 0.2), (self.rh, z0 - 0.2), (self.rh, z1 - self.ds), (self.rs, z1),
                (self.rs + k * 0.2, z1 + 0.2), (0.0, z1 + 0.2)]
        cv, cf = revolve_profile(prof, 240 if self.lobes else 160)
        if self.lobes:
            cv = [(x * self._scale(math.atan2(y, x)), y * self._scale(math.atan2(y, x)), z) for x, y, z in cv]
        cut = g.mesh_object("Cutter", cv, cf, smooth=False)
        boo = body.modifiers.new("hole", "BOOLEAN")
        boo.operation = "DIFFERENCE"
        boo.object = cut
        bev = body.modifiers.new("bev", "BEVEL")
        bev.width = self.bev
        bev.segments = 3
        bev.limit_method = "ANGLE"
        g.bake(body)
        bpy.data.objects.remove(cut)
        _smooth_by_angle(body)
        # gold rim on the hole and gold trims along the top edges
        if self.lobes:
            m = 120
            th = np.linspace(0, 2 * math.pi, m, endpoint=False)
            pts = [np.array([(self.rs + 0.004) * self._scale(a) * math.cos(a),
                             (self.rs + 0.004) * self._scale(a) * math.sin(a), z1 - 0.004]) for a in th]
            for i in range(m):
                _capsule(g, f"HoleRim{i}", pts[i], pts[(i + 1) % m], 0.011, mats["trim"], seg=12, rings=3)
        else:
            _torus(g, "HoleRim", self.rs + 0.004, 0.011, z1 - 0.004, mats["trim"])
        Vi = V * (1 - 0.035 / self.A)
        for i in range(n):
            a = np.array([*Vi[i], z1 + 0.002])
            b = np.array([*Vi[(i + 1) % n], z1 + 0.002])
            _capsule(g, f"Trim{i}", a, b, 0.012, mats["trim"])


class MoonPlateStage(PlateStage):
    """PlateStage whose hole is a moon: a disc of radius `hole` with a round bite
    (radius `bite`, centre `bite_off` from the middle, direction `bite_rot` deg)
    taken out of one side, so roughly three quarters of the disc stays open.
    The countersink follows the same outline (exact 2-D SDF offset)."""

    def __init__(self, bite=0.3, bite_off=0.42, bite_rot=0.0, hole_rim=True, chips=0, **kw):
        super().__init__(**kw)
        self.chips = chips
        self.hole_rim = hole_rim
        self.rb, self.bo, self.brot = bite, bite_off, math.radians(bite_rot)
        self.bc = np.array([bite_off * math.cos(self.brot), bite_off * math.sin(self.brot)])

    def d2(self, Q):
        """signed 2-D distance to the moon outline (negative inside the hole)"""
        a = np.hypot(Q[:, 0], Q[:, 1]) - self.rh
        b = self.rb - np.hypot(Q[:, 0] - self.bc[0], Q[:, 1] - self.bc[1])
        return np.maximum(a, b)

    def sdfs(self):
        V = self._poly()
        zc, T, top = self.zc, self.T, self.top
        k = (self.rs - self.rh) / self.ds

        def f(P):
            dxy = sd_poly2(P[:, :2], V) + self.bev
            dz = np.abs(P[:, 2] - zc) - T / 2 + self.bev
            q = np.stack([np.maximum(dxy, 0), np.maximum(dz, 0)], 1)
            d = np.linalg.norm(q, axis=1) + np.minimum(np.maximum(dxy, dz), 0) - self.bev
            cut = (self.d2(P[:, :2]) - k * np.maximum(0.0, P[:, 2] - (top - self.ds))) / math.sqrt(1 + k * k)
            return np.maximum(d, -cut)
        return [f]

    def _chips(self, g, V, z0, z1):
        """little broken bits along the outer edges only (the hole stays clean)"""
        from .meshgen import icosphere
        rng = np.random.default_rng(11)
        P, F = icosphere(2)
        vs, fs, n = [], [], 0
        L = len(V)
        for _ in range(int(self.chips)):
            u = rng.uniform(0, L)
            i = int(u)
            e = V[i] + (V[(i + 1) % L] - V[i]) * (u - i)
            r = 0.008 + 0.03 * rng.uniform() ** 3
            out = e / np.linalg.norm(e)
            z = z1 if rng.uniform() < 0.55 else z0
            c = np.array([*(e + out * r * rng.uniform(0.25, 0.6)), z + (1 if z == z1 else -1) * r * rng.uniform(0.2, 0.55)])
            Q = P * (1 + rng.uniform(-0.16, 0.16, (len(P), 1))) * r * np.array([1, 1, 0.8])
            a = math.atan2(out[1], out[0])
            Q = np.stack([Q[:, 0], Q[:, 1] * rng.uniform(1.0, 2.2), Q[:, 2]], 1)
            Q = np.stack([Q[:, 0] * math.cos(a) - Q[:, 1] * math.sin(a), Q[:, 0] * math.sin(a) + Q[:, 1] * math.cos(a), Q[:, 2]], 1)
            vs.append(Q + c)
            fs.append(F + n)
            n += len(P)
        return g.mesh_object("Chips", np.concatenate(vs), np.concatenate(fs), smooth=False)

    def _c0(self):
        return -self.bc / max(self.bo, 1e-6) * self.rh * 0.45

    def outline(self, off, m=240):
        """points of the moon outline grown by `off`, star-shaped around the side opposite the bite"""
        c0 = self._c0()
        th = np.linspace(0, 2 * math.pi, m, endpoint=False)
        D = np.stack([np.cos(th), np.sin(th)], 1)
        lo, hi = np.zeros(m), np.full(m, 3.0)
        for _ in range(50):
            mid = (lo + hi) / 2
            inside = self.d2(c0 + D * mid[:, None]) < off
            lo, hi = np.where(inside, mid, lo), np.where(inside, hi, mid)
        return c0, c0 + D * lo[:, None]

    def build(self, g, mats):
        import bpy
        V = self._poly()
        n, z0, z1 = len(V), self.zc - self.T / 2, self.top
        verts = [(x, y, z0) for x, y in V] + [(x, y, z1) for x, y in V]
        faces = [tuple(range(n - 1, -1, -1)), tuple(range(n, 2 * n))]
        faces += [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
        body = g.mesh_object("Plate", verts, faces, mats["concrete"], smooth=False)
        k = (self.rs - self.rh) / self.ds
        m = 240
        rings = [(0.0, z0 - 0.2), (0.0, z1 - self.ds), (self.rs - self.rh, z1),
                 (self.rs - self.rh + k * 0.2, z1 + 0.2)]
        c0 = None
        cv = []
        for off, z in rings:
            c0, pts = self.outline(off, m)
            cv += [(x, y, z) for x, y in pts]
        cv = [(c0[0], c0[1], z0 - 0.2)] + cv + [(c0[0], c0[1], z1 + 0.2)]
        L = len(rings)
        cf = [(0, 1 + (j + 1) % m, 1 + j) for j in range(m)]
        for r in range(L - 1):
            a, b = 1 + r * m, 1 + (r + 1) * m
            cf += [(a + j, a + (j + 1) % m, b + (j + 1) % m, b + j) for j in range(m)]
        top = len(cv) - 1
        a = 1 + (L - 1) * m
        cf += [(a + j, a + (j + 1) % m, top) for j in range(m)]
        ex = self.cutter(z0, z1) if hasattr(self, "cutter") else None
        if ex:
            cv, cf = ex
        cut = g.mesh_object("Cutter", cv, cf, smooth=False)
        boo = body.modifiers.new("hole", "BOOLEAN")
        boo.operation = "DIFFERENCE"
        boo.object = cut
        chips = self._chips(g, V, z0, z1) if self.chips else None
        if chips:
            bc = body.modifiers.new("chips", "BOOLEAN")
            bc.operation = "DIFFERENCE"
            bc.object = chips
            bc.use_self = True
        bev = body.modifiers.new("bev", "BEVEL")
        bev.width = 0.008 if ex else self.bev
        bev.segments = 3
        bev.limit_method = "ANGLE"
        g.bake(body)
        bpy.data.objects.remove(cut)
        if chips:
            bpy.data.objects.remove(chips)
        _smooth_by_angle(body)
        if self.chips:                   # no shading streaks across the big flat faces
            wn = body.modifiers.new("wn", "WEIGHTED_NORMAL")
            wn.keep_sharp = True
            wn.weight = 100
            g.bake(body)
        if self.hole_rim:
            _, rim = self.outline(self.rs - self.rh + 0.004, 160)
            for i in range(len(rim)):
                a = np.array([*rim[i], z1 - 0.004])
                b = np.array([*rim[(i + 1) % len(rim)], z1 - 0.004])
                _capsule(g, f"HoleRim{i}", a, b, 0.011, mats["trim"], seg=12, rings=3)
        if self.n >= 60 and not self.star:      # round slab: one true ring instead of rods
            _torus(g, "Trim", self.A - 0.05, 0.011, z1 + 0.001, mats["trim"], seg=360)
            return
        Vi = V * (1 - 0.035 / self.A)
        for i in range(n):
            a = np.array([*Vi[i], z1 + 0.002])
            b = np.array([*Vi[(i + 1) % n], z1 + 0.002])
            _capsule(g, f"Trim{i}", a, b, 0.012, mats["trim"])


class BladePlateStage(PlateStage):
    """PlateStage with steel blades spinning flat inside the hole, just under the
    countersink: hard levels rest on the spinning blades, soft ones get pressed
    into lobes between them and squeeze through the gaps."""

    def __init__(self, blades=3, blade_w=0.07, blade_t=0.035, blade_z=None, rps=0.9, hub=0.07, inner=0.0, **kw):
        super().__init__(**kw)
        self.nb, self.bw, self.bt, self.rps, self.hub, self.inner = blades, blade_w, blade_t, rps, hub, inner
        self.bz = self.top - self.ds - 0.03 if blade_z is None else blade_z
        self.rotor = None

    def angle(self, t):
        return 2 * math.pi * self.rps * t

    def sdfs(self):
        base = super().sdfs()
        r0 = self.inner
        L, w, th, bz, nb, hub = self.rh + 0.02 - r0, self.bw / 2, self.bt / 2, self.bz, self.nb, self.hub

        def blades(P, t=0.0):
            a = self.angle(t)
            x, y, z = P[:, 0], P[:, 1], P[:, 2] - bz
            d = np.full(len(P), 1e9)
            for i in range(nb):
                b = -(a + 2 * math.pi * i / nb)
                u = x * math.cos(b) - y * math.sin(b)
                v = x * math.sin(b) + y * math.cos(b)
                # rounded flat blade from the axis to the hole wall
                qx = np.abs(u - r0 - L / 2) - L / 2 + th
                qy = np.abs(v) - w + th
                qz = np.abs(z) - th + th * 0.999
                q = np.stack([np.maximum(qx, 0), np.maximum(qy, 0), np.maximum(qz, 0)], 1)
                d = np.minimum(d, np.linalg.norm(q, axis=1) + np.minimum(np.maximum(qx, np.maximum(qy, qz)), 0) - th)
            r = np.hypot(x, y)
            if hub <= 0:
                return d
            dh = np.maximum(r - hub, np.abs(z) - 1.6 * th)
            return np.minimum(d, dh)
        blades.timed = True
        return base + [blades]

    def build(self, g, mats):
        import bpy
        super().build(g, mats)
        st = bpy.data.materials.new("Steel")
        st.use_nodes = True
        bs = st.node_tree.nodes["Principled BSDF"]
        bs.inputs["Base Color"].default_value = (0.16, 0.17, 0.19, 1)
        bs.inputs["Metallic"].default_value = 1.0
        bs.inputs["Roughness"].default_value = 0.16
        r0 = self.inner
        L, w, th = self.rh + 0.02 - r0, self.bw / 2, self.bt / 2
        parts = []
        for i in range(self.nb):
            a = 2 * math.pi * i / self.nb
            bpy.ops.mesh.primitive_cube_add(size=1)
            b = bpy.context.object
            b.scale = (L, 2 * w, 2 * th)
            b.location = ((r0 + L / 2) * math.cos(a), (r0 + L / 2) * math.sin(a), self.bz)
            b.rotation_euler = (0, 0, a)
            bev = b.modifiers.new("bev", "BEVEL")
            bev.width = th * 0.9
            bev.segments = 4
            parts.append(b)
        if self.hub > 0:
            bpy.ops.mesh.primitive_cylinder_add(vertices=48, radius=self.hub, depth=3.2 * th, location=(0, 0, self.bz))
            parts.append(bpy.context.object)
        for o in parts:
            o.data.materials.clear()
            o.data.materials.append(st)
        bpy.ops.object.select_all(action="DESELECT")
        for o in parts:
            o.select_set(True)
        bpy.context.view_layer.objects.active = parts[-1]
        bpy.ops.object.convert(target="MESH")
        bpy.ops.object.join()
        rot = bpy.context.object
        rot.name = "Rotor"
        # pivot on the hole axis (joined mesh keeps world positions)
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
        bpy.context.scene.cursor.location = (0, 0, self.bz)
        bpy.ops.object.origin_set(type="ORIGIN_CURSOR")
        bpy.ops.object.shade_smooth()
        self.rotor = rot

    def update(self, t):
        if self.rotor is not None:
            self.rotor.rotation_euler = (0, 0, self.angle(t))


class KeyholePlateStage(MoonPlateStage):
    """PlateStage whose hole is a keyhole: a round head of radius `hole` centred `head_off`
    along +y, joined to a slot that widens from `slot_top` to `slot_bot` and reaches `slot_len`
    below the centre. Rotated by `key_rot` degrees."""

    def __init__(self, head_off=0.12, slot_top=0.22, slot_bot=0.36, slot_len=0.4, key_rot=0.0, **kw):
        super().__init__(**kw)
        self.ho = head_off
        a = math.radians(key_rot)
        self.R = np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]])
        self.trap = np.array([[-slot_top / 2, head_off], [-slot_bot / 2, -slot_len],
                              [slot_bot / 2, -slot_len], [slot_top / 2, head_off]])

    def d2(self, Q):
        q = Q @ self.R          # rotate into the keyhole frame
        a = np.hypot(q[:, 0], q[:, 1] - self.ho) - self.rh
        return np.minimum(a, sd_poly2(q, self.trap))

    def _c0(self):
        return self.R @ np.array([0.0, self.ho - 0.5 * self.rh])


class ShapePlateStage(MoonPlateStage):
    """PlateStage whose hole is built from 2-D parts, applied in order:
    {c: [x, y], r: R, op: add|sub} discs and {poly: [[x, y], ...], op: add|sub} polygons,
    all multiplied by `scale` and rotated by `shape_rot` degrees. `centre` must see the
    whole outline (star-shaped hole)."""

    def __init__(self, parts=(), scale=1.0, shape_rot=0.0, centre=(0.0, 0.0), radial=True, solver=None, **kw):
        super().__init__(**kw)
        # what the dough solver sees when the real holes are too fine for its grid: "solid"
        # (hard gold cannot enter) or "slots" (gives the pace; the extrusion cuts the real holes)
        self.solver = solver
        self.radial = radial   # False: straight cut along the exact contour
        a = math.radians(shape_rot)
        self.R = np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]])
        self.parts = [dict(p) for p in parts]
        self.sc = scale
        self.cen = np.array(centre, float) * scale

    def d2(self, Q):
        q = (Q @ self.R) / self.sc
        d = None
        for p in self.parts:
            if "poly" in p:
                e = sd_poly2(q, np.array(p["poly"], float))
            else:
                e = np.hypot(q[:, 0] - p["c"][0], q[:, 1] - p["c"][1]) - p["r"]
            if d is None:
                d = e
            elif p.get("op", "add") == "sub":
                d = np.maximum(d, -e)
            else:
                d = np.minimum(d, e)
        return d * self.sc

    def solve_d2(self, Q):
        if self.solver == "solid":
            return np.full(len(Q), 0.2)
        if self.solver == "slots":
            return WirePlateStage(half=0.325, wires=4, gap=0.026, shape_rot=45, radial=False).d2(Q)
        return self.d2(Q)

    def contour(self, m=900, every=False):
        """dense outline of the hole, for any silhouette (not only star-shaped ones);
        every=True: the outlines of all the separate holes (e.g. two digits)"""
        import contourpy
        a = np.linspace(-0.75, 0.75, 601)
        X, Y = np.meshgrid(a, a)
        Z = self.d2(np.stack([X.ravel(), Y.ravel()], 1)).reshape(X.shape)
        ls = [l[:-1] for l in contourpy.contour_generator(X, Y, Z).lines(0.0) if len(l) > 20]
        ls.sort(key=len, reverse=True)
        return [self._tidy(l) for l in ls] if every else self._tidy(ls[0])

    @staticmethod
    def _tidy(L):
        if ((L[:, 0] * np.roll(L[:, 1], -1)) - (np.roll(L[:, 0], -1) * L[:, 1])).sum() < 0:
            L = L[::-1]
        # drop the points on straight runs, keep curves and corners
        while True:
            e0, e1 = L - np.roll(L, 1, 0), np.roll(L, -1, 0) - L
            dev = np.abs(e0[:, 0] * e1[:, 1] - e0[:, 1] * e1[:, 0]) / (np.linalg.norm(np.roll(L, -1, 0) - np.roll(L, 1, 0), axis=1) + 1e-9)
            drop = dev < 1.5e-4
            drop[1::2] = False
            if not drop.any():
                return L
            L = L[~drop]

    def cutter(self, z0, z1):
        if self.radial:
            return None
        v, f = [], []
        for L in self.contour(every=True):
            n, o = len(L), len(v)
            v += [(x, y, z0 - 0.2) for x, y in L] + [(x, y, z1 + 0.2) for x, y in L]
            f += [tuple(range(o + n - 1, o - 1, -1)), tuple(range(o + n, o + 2 * n))]
            f += [(o + i, o + (i + 1) % n, o + n + (i + 1) % n, o + n + i) for i in range(n)]
        return v, f

    def _c0(self):
        return self.R @ self.cen


class WirePlateStage(ShapePlateStage):
    """Slab with one square opening (half side `half`) crossed by `wires` tight steel wires,
    like an egg slicer: the gold only passes between them and leaves cut into slices.
    The slab shows the whole opening; the gold meets the slots (gap `gap` under every wire)."""

    def __init__(self, half=0.32, wires=5, gap=0.024, wire_r=0.009, **kw):
        kw.pop("parts", None)
        p = (2 * half + gap) / (wires + 1)          # pitch of the slices
        x = -half + p * np.arange(wires + 1)
        w = p - gap
        slots = [{"poly": [[a, -half], [a + w, -half], [a + w, half], [a, half]]} for a in x]
        super().__init__(parts=slots, **kw)
        assert math.hypot(half, half) <= 0.47, "wider than the ball"
        self.half, self.wr = half, wire_r
        self.wx = [float(a - gap / 2) for a in x[1:]]

    def cutter(self, z0, z1):
        h = self.half
        L = (np.array([[-h, -h], [h, -h], [h, h], [-h, h]]) @ self.R.T).tolist()
        v = [(x, y, z0 - 0.2) for x, y in L] + [(x, y, z1 + 0.2) for x, y in L]
        return v, [(3, 2, 1, 0), (4, 5, 6, 7)] + [(i, (i + 1) % 4, 4 + (i + 1) % 4, 4 + i) for i in range(4)]

    def build(self, g, mats):
        super().build(g, mats)
        steel = g.gold({"color": "#5E6670", "edge": "#C8CED6", "roughness": 0.2, "wear": 0}, "Wire")
        z, h = self.top - self.wr - 0.004, self.half + 0.03     # the ends run into the concrete
        for i, x in enumerate(self.wx):
            a, b = np.array([[x, -h], [x, h]]) @ self.R.T
            _capsule(g, f"Wire{i}", np.array([*a, z]), np.array([*b, z]), self.wr, steel)


class LayerPlateStage:
    """Several slabs hanging one above the other, each with its own hole. `floors`: list of
    ShapePlateStage settings (parts, A, sides, rot...), the first one on top; `gap` between
    slab centres. The gold is solved by bb/layers.py."""
    solver = None

    def __init__(self, floors, gap=1.0, zc=1.0, **kw):
        self.plates = [ShapePlateStage(**{**kw, **{k: v for k, v in f.items() if k != "tint"}, "zc": zc - gap * i}) for i, f in enumerate(floors)]
        self.zc, self.T, self.top = zc, self.plates[0].T, self.plates[0].top
        self.bottom = self.plates[-1].zc - self.T / 2

    def d2(self, Q):
        """all the holes at once (only for the simulation key)"""
        return np.concatenate([p.d2(Q) for p in self.plates] + [np.array([p.zc for p in self.plates])])

    def world(self):
        return self.plates[0].world()

    def build(self, g, mats):
        import bpy
        self.floor_objs = []
        for i, p in enumerate(self.plates):
            before = set(bpy.data.objects)
            p.build(g, {**mats, "concrete": mats.get(f"concrete{i}", mats["concrete"])})
            self.floor_objs.append([(o, o.location.z) for o in bpy.data.objects if o not in before])


STAGES = {"layerplate": LayerPlateStage, "wireplate": WirePlateStage, "plate": PlateStage, "moonplate": MoonPlateStage,
    "keyholeplate": KeyholePlateStage, "shapeplate": ShapePlateStage, "bladeplate": BladePlateStage, "hole": HoleStage, "ridge": RidgeStage, "gap": GapStage, "funnel": FunnelStage}


# =========================================================== objects
class Ball:
    def __init__(self, radius=0.5):
        self.R = radius
        self.size = self.thickness = 2 * radius

    def meshes(self):
        sv, st = icosphere(4)
        rv, rt = icosphere(5)
        cv, _ = icosphere(4)
        return sv * self.R, st, rv * self.R, rt, cv * self.R

    def inside(self, P):
        return np.linalg.norm(P, axis=1) < self.R


class Bar:
    """Capsule along X: radius r, total length L."""

    def __init__(self, radius=0.2, length=1.5):
        self.r, self.L = radius, length
        self.size = length
        self.thickness = 2 * radius

    def _mesh(self, seg, rings_cap, rings_body):
        r, hl = self.r, self.L / 2 - self.r
        prof = []
        for i in range(rings_cap + 1):
            a = -math.pi / 2 + math.pi / 2 * i / rings_cap
            prof.append((r * math.cos(a), -hl + r * math.sin(a)))
        for i in range(1, rings_body):
            prof.append((r, -hl + 2 * hl * i / rings_body))
        for i in range(rings_cap + 1):
            a = math.pi / 2 * i / rings_cap
            prof.append((r * math.cos(a), hl + r * math.sin(a)))
        prof[0] = (0.0, prof[0][1])
        prof[-1] = (0.0, prof[-1][1])
        v, f = revolve_profile(prof, seg)
        v = v[:, [2, 0, 1]]   # Z axis -> X axis
        return v, f

    def meshes(self):
        sv, st = self._mesh(48, 10, 40)
        rv, rt = self._mesh(128, 24, 110)
        return sv, st, rv, rt, sv

    def inside(self, P):
        hl = self.L / 2 - self.r
        x = np.clip(P[:, 0], -hl, hl)
        return np.hypot(P[:, 0] - x, np.hypot(P[:, 1], P[:, 2])) < self.r


OBJECTS = {"ball": Ball, "bar": Bar}


# =========================================================== blender helpers
def _smooth_by_angle(ob, deg=35):
    ob.data.shade_smooth()
    try:
        ob.data.set_sharp_from_angle(angle=math.radians(deg))
    except AttributeError:
        pass


def _box_mesh(g, name, c, h, mat, bevel):
    v = [(c[0] + sx * h[0], c[1] + sy * h[1], c[2] + sz * h[2])
         for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)]
    f = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    ob = g.mesh_object(name, v, f, mat, smooth=False)
    bv = ob.modifiers.new("bevel", "BEVEL")
    bv.width = bevel
    bv.segments = 4
    bv.limit_method = "NONE"
    g.bake(ob)
    # a little geometry for pointiness-based cavity darkening
    sub = ob.modifiers.new("sub", "SUBSURF")
    sub.subdivision_type = "SIMPLE"
    sub.levels = sub.render_levels = 2
    g.bake(ob)
    _smooth_by_angle(ob)
    return ob


def _edge_frame(g, c, h, t, mat):
    """Thin gold profiles along all 12 edges of a box (slightly proud)."""
    e = t * 0.12
    v = [(c[0] + sx * (h[0] + e), c[1] + sy * (h[1] + e), c[2] + sz * (h[2] + e * (sz > 0)) - (t if sz < 0 else 0))
         for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)]
    f = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    ob = g.mesh_object("Frame", v, f, mat, smooth=False)
    wf = ob.modifiers.new("wire", "WIREFRAME")
    wf.thickness = t
    wf.use_even_offset = True
    wf.use_replace = True
    bv = ob.modifiers.new("bevel", "BEVEL")
    bv.width = t * 0.3
    bv.segments = 3
    g.bake(ob)
    _smooth_by_angle(ob, 40)
    return ob


def _inlay(g, o, w, z, mat, th=0.006):
    outer = [(-o, -o), (o, -o), (o, o), (-o, o)]
    inner = [(-o + w, -o + w), (o - w, -o + w), (o - w, o - w), (-o + w, o - w)]
    verts = []
    for zz in (z - 0.003, z + th):
        verts += [(x, y, zz) for x, y in outer] + [(x, y, zz) for x, y in inner]
    faces = []
    for i in range(4):
        j = (i + 1) % 4
        ob_, ib_, ot_, it_ = 0, 4, 8, 12
        faces += [(ot_ + i, ot_ + j, it_ + j, it_ + i), (ob_ + i, ib_ + i, ib_ + j, ob_ + j),
                  (ob_ + i, ob_ + j, ot_ + j, ot_ + i), (ib_ + i, it_ + i, it_ + j, ib_ + j)]
    ob = g.mesh_object("Inlay", verts, faces, mat, smooth=False)
    bv = ob.modifiers.new("bevel", "BEVEL")
    bv.width = 0.002
    bv.segments = 2
    return ob


def _torus(g, name, R, r, z, mat, seg=160, segm=20):
    v, f = [], []
    for i in range(seg):
        a = 2 * math.pi * i / seg
        for j in range(segm):
            b = 2 * math.pi * j / segm
            v.append(((R + r * math.cos(b)) * math.cos(a), (R + r * math.cos(b)) * math.sin(a), z + r * math.sin(b)))
    for i in range(seg):
        for j in range(segm):
            a0, a1 = i * segm, ((i + 1) % seg) * segm
            f.append((a0 + j, a1 + j, a1 + (j + 1) % segm, a0 + (j + 1) % segm))
    return g.mesh_object(name, v, f, mat)


def _capsule(g, name, p0, p1, r, mat, seg=24, rings=6):
    p0, p1 = np.asarray(p0, float), np.asarray(p1, float)
    ax = p1 - p0
    L = np.linalg.norm(ax)
    w = ax / L
    u = np.cross(w, [0, 0, 1.0] if abs(w[2]) < 0.9 else [1.0, 0, 0])
    u /= np.linalg.norm(u)
    v = np.cross(w, u)
    prof = []                                  # (radius, axial) from bottom pole to top pole
    for i in range(rings + 1):
        b = -math.pi / 2 + math.pi / 2 * i / rings
        prof.append((r * math.cos(b), r * math.sin(b)))
    for i in range(rings + 1):
        b = math.pi / 2 * i / rings
        prof.append((r * math.cos(b), L + r * math.sin(b)))
    V, F = [], []
    for (rr, aa) in prof:
        for j in range(seg):
            t = 2 * math.pi * j / seg
            P = p0 + w * aa + rr * (math.cos(t) * u + math.sin(t) * v)
            V.append(tuple(P))
    for i in range(len(prof) - 1):
        for j in range(seg):
            a, b = i * seg + j, i * seg + (j + 1) % seg
            F.append((a, b, b + seg, a + seg))
    return g.mesh_object(name, V, F, mat)


def _cyl_x(g, name, x0, x1, y, z, r, mat, seg=32):
    v = []
    for x in (x0, x1):
        for j in range(seg):
            b = 2 * math.pi * j / seg
            v.append((x, y + r * math.cos(b), z + r * math.sin(b)))
    f = [(j, (j + 1) % seg, seg + (j + 1) % seg, seg + j) for j in range(seg)]
    f.append(tuple(range(seg))[::-1])
    f.append(tuple(range(seg, 2 * seg)))
    ob = g.mesh_object(name, v, f, mat)
    bv = ob.modifiers.new("bevel", "BEVEL")
    bv.width = 0.006
    bv.segments = 3
    bv.limit_method = "ANGLE"
    return ob


def _offset_poly(T, r, arc):
    """Outline of a triangle offset by r (rounded corners), CCW."""
    T = np.asarray(T, float)
    # ensure CCW
    a, b = T[1] - T[0], T[2] - T[0]
    if a[0] * b[1] - a[1] * b[0] < 0:
        T = T[::-1]
    out = []
    m = len(T)
    for i in range(m):
        p, a, b = T[i], T[i - 1], T[(i + 1) % m]
        n1 = np.array([(p - a)[1], -(p - a)[0]], float)
        n1 /= np.linalg.norm(n1)
        n2 = np.array([(b - p)[1], -(b - p)[0]], float)
        n2 /= np.linalg.norm(n2)
        a1, a2 = math.atan2(n1[1], n1[0]), math.atan2(n2[1], n2[0])
        if a2 < a1:
            a2 += 2 * math.pi
        for k in range(arc + 1):
            t = a1 + (a2 - a1) * k / arc
            out.append((p[0] + r * math.cos(t), p[1] + r * math.sin(t)))
    return out
