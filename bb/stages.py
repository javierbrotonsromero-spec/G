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
        return np.min([f(P) for f in self.fns], axis=0)

    def sdf_grad(self, P, t=0.0, eps=1e-3):
        d = self.sdf(P)
        g = np.empty_like(P)
        for k in range(3):
            o = np.zeros(3)
            o[k] = eps
            g[:, k] = self.sdf(P + o) - self.sdf(P - o)
        return d, g / np.maximum(np.linalg.norm(g, axis=1, keepdims=True), 1e-9)


# =========================================================== stages
class Stage:
    top = 1.2

    def world(self):
        return World(self.sdfs() + [lambda P: P[:, 2]])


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


STAGES = {"hole": HoleStage, "ridge": RidgeStage, "gap": GapStage}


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
