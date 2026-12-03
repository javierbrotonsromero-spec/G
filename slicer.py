#!/usr/bin/env python3
"""GoldTextures slicer shorts: a gold ball falls onto a floating grid of thin
square cells and is cut into square sticks ("Gold Ball vs 10 Textures").

    python3 slicer.py shorts/ball_slicer.yaml               # full video + checks + .txt
    python3 slicer.py shorts/ball_slicer.yaml --plan        # physics plan per level (seconds)
    python3 slicer.py shorts/ball_slicer.yaml --still 6:40  # one frame (level 6, frame 40)

Physics
  * Cut: exact. The ball is split once into one piece per grid cell
    (ball ∩ cell column, Manifold boolean). While the ball is cutting, the part
    above the blade tops is drawn as one intact cap and the pieces below it
    are clipped at the blade tops, so the blades really go into the gold:
    no ghosting, no gaps above the grid.
  * Cutting resistance: force = K(% Soft) · (cut cross-section / max
    cross-section). The cross-section grows to the equator and then shrinks,
    so a hard ball stops near the top, a medium one stops deeper, and a
    soft one slows down and then speeds up once it is past the middle.
    No bounce: a stopped ball stays stopped.
  * Release: each stick comes loose when its top clears the bottom of the
    grid (outer sticks first) and keeps its velocity; from then on it is a
    Bullet rigid body (convex hull) that keeps falling straight down out of
    the shot (nothing is thrown sideways; with pieces.floor: true they land
    and pile up instead)."""
import argparse
import json
import math
import os
import subprocess
import sys
import time

import numpy as np

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
import shorts as S  # noqa: E402

SLICER_DEFAULTS = {
    "grid": {"pitch": 0.09, "blade": 0.012, "height": 0.14, "half": 0.72, "top": 1.35,
             "frame": 0.07, "trim": 0.004},
    "ball": {"radius": 0.45, "subdiv": 6, "jitter": 0.5},       # jitter: fraction of a cell
    "cut": {"drop_height": 0.25, "drop_speed": 1.6, "pass_from": 55,
            "stop_depth_min": 0.04, "stop_depth_max": 1.15, "stop_power": 1.5,
            "k_pass_max": 0.7, "k_pass_min": 0.1, "drag_stop": 3.0,
            "t_cut_hard": 1.2, "t_cut_soft": 0.6},
    "pieces": {"friction": [0.45, 0.8], "restitution": [0.25, 0.02], "damping": [0.05, 0.25],
               "min_volume": 2e-6, "floor": False},   # floor: False -> sticks keep falling out of shot
}

G_ACC = 9.81
SLOT_DRAG = 1.0


def load_cfg(path, sets):
    cfg = S.load_cfg(path, sets)
    out = S.deep_merge(SLICER_DEFAULTS, {k: cfg.get(k, {}) for k in SLICER_DEFAULTS})
    cfg.update(out)
    return cfg


def lerp(a, b, t):
    return a + (b - a) * t


# ====================================================================== kinematics
def _run(K, R, zt, fps, n, drop_h, v0, sub=24, C=0.0):
    dt = 1.0 / fps / sub
    zc, v = zt + R + drop_h, -v0
    Z, V, P = [], [], []
    for f in range(n):
        Z.append(zc)
        V.append(v)
        for _ in range(sub):
            h = zc - zt
            cutting = (zc - R) < zt < (zc + R)
            a = -G_ACC
            if cutting:
                r2 = max(0.0, R * R - h * h) / (R * R)
                if v < 0:
                    # blade resistance + cutting drag (the drag never drops below
                    # `slot_drag`: material sliding in the slots keeps braking)
                    a += K * r2 + C * max(r2, SLOT_DRAG) * (-v)
                elif K * r2 >= G_ACC:
                    a = 0.0                # static hold: a stopped ball does not creep
            v += a * dt
            if cutting and v > 0:
                v = 0.0                    # no bounce, a stopped ball stays put
            zc += v * dt
        P.append(zt - (zc - R))
    return np.array(Z), np.array(V)


def _funnel_fns(g):
    z0, k, Hb = g["top"], g["slope"], g["height"]
    return (lambda r: z0 + k * r), (lambda r: z0 + k * r - Hb)


def _engaged(zc, R, ztop, zbot, rho, dA):
    s = np.sqrt(np.maximum(R * R - rho * rho, 0.0))
    zt_, zb_ = ztop(rho), zbot(rho)
    cut = ((zc - s) < zt_) & (zt_ < (zc + s))          # blade tops inside the ball here
    inside = np.any(((zc - s) < zt_) & ((zc + s) > zb_))
    return float(dA[cut].sum()), bool(inside)


def _run_funnel(K, R, g, fps, n, drop_h, v0, C, sub=24):
    """Same model as _run, but the blade tops form a cone: the cut
    cross-section is where the cone surface lies inside the ball."""
    ztop, zbot = _funnel_fns(g)
    rho = np.linspace(0, R, 160)
    dA = 2 * rho * np.gradient(rho) / (R * R)
    zc0 = float(np.max(ztop(rho) + np.sqrt(R * R - rho * rho)))   # centre height at first touch
    dt = 1.0 / fps / sub
    zc, v = zc0 + drop_h, -v0
    Z, V, E = [], [], []
    for f in range(n):
        Z.append(zc)
        V.append(v)
        e_, _ = _engaged(zc, R, ztop, zbot, rho, dA)
        E.append(e_)
        for _ in range(sub):
            e_, inside = _engaged(zc, R, ztop, zbot, rho, dA)
            a = -G_ACC
            if inside and v < 0:
                a += K * e_ + C * max(e_, SLOT_DRAG) * (-v)
            elif inside and K * e_ >= G_ACC:
                a = 0.0                    # static hold
            v += a * dt
            if inside and v > 0:
                v = 0.0
            zc += v * dt
    return np.array(Z), np.array(V), np.array(E), zc0


def plan_funnel(cfg, pct):
    fps = cfg["render"]["fps"]
    tm, g, c = cfg["timing"], cfg["grid"], cfg["cut"]
    n = int(round((tm["lead"] + tm["step"]) * fps)) + 2
    R = cfg["ball"]["radius"]
    s = pct / 100.0
    sp = c["pass_from"] / 100.0
    _, zbot = _funnel_fns(g)
    run = lambda K, C, m=n: _run_funnel(K, R, g, fps, m, c["drop_height"], c["drop_speed"], C)
    if s >= sp:
        u = (s - sp) / max(1e-6, 1 - sp)
        K = G_ACC * lerp(c["k_pass_max"], c["k_pass_min"], u)
        t_cut = lerp(c["t_cut_hard"], c["t_cut_soft"], u)

        def cut_time(Cx):
            Z, _, _, zc0 = run(K, Cx, n + 60)
            k0 = int(np.argmax(Z < zc0))
            k1 = np.argmax(Z + R < zbot(0.0))
            return (k1 - k0) / fps if k1 > 0 else 99.0
        lo, hi = 0.0, 200.0
        for _ in range(30):
            C = 0.5 * (lo + hi)
            if cut_time(C) > t_cut:
                hi = C
            else:
                lo = C
        target = None
    else:
        C = c["drag_stop"]
        u = s / sp
        target = R * (c["stop_depth_min"] + (c["stop_depth_max"] - c["stop_depth_min"]) * u ** c["stop_power"])
        lo, hi = math.log(G_ACC * 1.0001), math.log(G_ACC * 5000)
        for _ in range(40):
            K = math.exp(0.5 * (lo + hi))
            Z, _, _, zc0 = run(K, C)
            if zc0 - Z[-1] > target:
                lo = math.log(K)
            else:
                hi = math.log(K)
        K = math.exp(hi)
    Z, V, E, zc0 = run(K, C)
    return {"pct": pct, "K_over_g": K / G_ACC, "z": Z, "v": V, "eng": E, "contact_z": zc0,
            "target_depth": target, "passes": target is None}


def plan_level(cfg, pct):
    if cfg["grid"].get("shape") == "funnel":
        return plan_funnel(cfg, pct)
    """Ball centre height per frame (frame 0 = start of the level's sim)."""
    fps = cfg["render"]["fps"]
    tm = cfg["timing"]
    n = int(round((tm["lead"] + tm["step"]) * fps)) + 2
    R, zt = cfg["ball"]["radius"], cfg["grid"]["top"]
    c = cfg["cut"]
    s = pct / 100.0
    sp = c["pass_from"] / 100.0
    C = c["drag_stop"]                                 # 1/s, cutting drag
    if s >= sp:
        u = (s - sp) / max(1e-6, 1 - sp)
        K = G_ACC * lerp(c["k_pass_max"], c["k_pass_min"], u)
        # drag chosen (bisection) so the whole cut, from the first touch until
        # the top of the ball clears the grid, lasts t_cut seconds
        t_cut = lerp(c["t_cut_hard"], c["t_cut_soft"], u)
        zb = zt - cfg["grid"]["height"]

        def cut_time(Cx):
            Z, _ = _run(K, R, zt, fps, n + 60, c["drop_height"], c["drop_speed"], C=Cx)
            k0 = int(np.argmax(Z - R < zt))
            k1 = np.argmax(Z + R < zb)
            return (k1 - k0) / fps if k1 > 0 else 99.0
        lo, hi = 0.0, 200.0
        for _ in range(40):
            C = 0.5 * (lo + hi)
            if cut_time(C) > t_cut:
                hi = C
            else:
                lo = C
        target = None
    else:
        u = s / sp
        target = R * (c["stop_depth_min"] + (c["stop_depth_max"] - c["stop_depth_min"]) * u ** c["stop_power"])
        lo, hi = math.log(G_ACC * 1.0001), math.log(G_ACC * 5000)
        for _ in range(60):                # bisection on log K -> stop depth
            K = math.exp(0.5 * (lo + hi))
            Z, _ = _run(K, R, zt, fps, n, c["drop_height"], c["drop_speed"], C=C)
            depth = zt - (Z[-1] - R)
            if depth > target:
                lo = math.log(K)
            else:
                hi = math.log(K)
        K = math.exp(hi)
    Z, V = _run(K, R, zt, fps, n, c["drop_height"], c["drop_speed"], C=C)
    return {"pct": pct, "K_over_g": K / G_ACC, "z": Z, "v": V, "target_depth": target,
            "passes": target is None}


def level_offset(cfg, li):
    rng = np.random.default_rng(cfg["seed"] * 977 + li)
    j = cfg["ball"]["jitter"] * cfg["grid"]["pitch"] / 2
    return rng.uniform(-j, j, 2)


# ====================================================================== scene
def build_level(cfg, li, plan, log=print):
    """Fresh Blender scene for one level: studio, grid, ball cap, pieces with
    keyframed motion and a baked rigid-body cache. Returns (scene, info)."""
    import bpy
    from bb import goldlib as G
    from bb.meshgen import icosphere
    studio = G.Studio(cfg)
    scene = studio.scene
    gcfg, bcfg = cfg["grid"], cfg["ball"]
    R, zt, Hb = bcfg["radius"], gcfg["top"], gcfg["height"]
    zb = zt - Hb
    s = cfg["levels"][li] / 100.0
    gold = G.gold(cfg["gold"])
    gcut = G.gold(dict(cfg["gold"], **cfg.get("gold_cut", {})), "GoldCut")
    conc = G.concrete_hq(cfg["concrete_hq"]) if cfg.get("concrete_hq") is not None \
        else G.concrete(cfg["concrete"])
    trim = G.trim(cfg["gold"])
    _build_grid(G, gcfg, conc, trim)

    # helper boxes (not rendered)
    def box(name, c, h, mat=None):
        v = [(c[0] + sx * h[0], c[1] + sy * h[1], c[2] + sz * h[2])
             for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)]
        f = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
        ob = _obj(G, name, v, f, mat, smooth=False)
        ob.hide_render = True
        ob.display_type = "WIRE"
        return ob

    funnel = gcfg.get("shape") == "funnel"
    if funnel:
        # clipping surface = the cone of the blade tops (slightly inside)
        from bb.meshgen import revolve_profile
        z0, kk = gcfg["top"], gcfg["slope"]
        e = 0.003
        prof_a = [(0, z0 - e), (3.0, z0 + 3.0 * kk - e), (3.0, 60.0), (0, 60.0)]
        prof_b = [(0, -60.0), (3.0, -60.0), (3.0, z0 + 3.0 * kk - e), (0, z0 - e)]
        objs = []
        for nm, pr in (("AboveCut", prof_a), ("BelowCut", prof_b)):
            v_, f_ = revolve_profile(pr, 256)
            o_ = _obj(G, nm, v_, f_, None, smooth=False)
            o_.hide_render = True
            o_.display_type = "WIRE"
            objs.append(o_)
        above, below = objs
        _, zbot_fn = _funnel_fns(gcfg)
    else:
        zp = zt - 0.003                    # clipping plane, just inside the blade tops
        above = box("AboveCut", (0, 0, zp + 50), (50, 50, 50))
        below = box("BelowCut", (0, 0, zp - 50), (50, 50, 50))

    # ball mesh (object space, centred)
    sv, st = icosphere(bcfg["subdiv"])
    sv = np.asarray(sv) * R
    ball = _obj(G, "Ball", sv, st, gold)
    off = level_offset(cfg, li)
    # pieces = ball ∩ cell column (in ball space; cells shifted by -offset)
    p, b, half = gcfg["pitch"], gcfg["blade"], gcfg["half"]
    web = gcfg.get("shape") in ("web", "voronoi", "strips", "rotor")
    if web:
        wp = _poly_cells(gcfg)
        cells = [(0.0, 0.0)] * len(wp)
        poly, rc = wp[0], 0.0
    else:
        cells, poly, rc = _cells(gcfg)
    square = gcfg.get("shape", "square") not in ("hex", "web", "voronoi", "strips", "rotor")
    w = (p - b) / 2
    if square:
        col = box("Column", (0, 0, 0), (w, w, 2 * R), gcut)
    else:
        col = _prism(G, "Column", poly, -2 * R, 2 * R, gcut)
        col.hide_render = True
        col.display_type = "WIRE"
    mod = ball.modifiers.new("cut", "BOOLEAN")
    mod.operation = "INTERSECT"
    mod.solver = "MANIFOLD"
    mod.material_mode = "TRANSFER"
    mod.object = col
    pieces = []
    t0 = time.time()
    for ci, (gx, gy) in enumerate(cells):
        if True:
            cx, cy = gx - off[0], gy - off[1]
            if square:
                dx, dy = max(0.0, abs(cx) - w), max(0.0, abs(cy) - w)
                if dx * dx + dy * dy > (R - 0.003) ** 2:
                    continue
            elif web:
                P = np.asarray(wp[ci]) - off
                if _poly_dist(P) > R - 0.003:
                    continue
                bpy.data.objects.remove(col)
                col = _prism(G, "Column", [tuple(q) for q in P], -2 * R, 2 * R, gcut)
                col.hide_render = True
                mod.object = col
                cx = cy = 0.0
            elif math.hypot(cx, cy) > R + rc:
                continue
            col.location = (cx, cy, 0)
            dg = bpy.context.evaluated_depsgraph_get()
            me = bpy.data.meshes.new_from_object(ball.evaluated_get(dg))
            if len(me.vertices) < 4:
                bpy.data.meshes.remove(me)
                continue
            X = np.empty(len(me.vertices) * 3)
            me.vertices.foreach_get("co", X)
            X = X.reshape(-1, 3)
            vol = _mesh_volume(me, X)
            if vol < cfg["pieces"]["min_volume"]:
                bpy.data.meshes.remove(me)
                continue
            cen = X.mean(0)
            me.vertices.foreach_set("co", (X - cen).ravel())
            for poly in me.polygons:
                poly.use_smooth = poly.material_index == 0
            me.update()
            ob = bpy.data.objects.new(f"Piece_{ci:03d}", me)
            scene.collection.objects.link(ob)
            pieces.append({"ob": ob, "cen": cen, "top": float(X[:, 2].max()), "vol": vol,
                           "rho_min": math.hypot(max(0.0, abs(gx) - w), max(0.0, abs(gy) - w))})
    ball.modifiers.remove(mod)
    bpy.data.objects.remove(col)
    log(f"  level {li}: {len(pieces)} pieces ({time.time() - t0:.1f}s)")
    # the intact cap above the cut plane
    capm = ball.modifiers.new("cap", "BOOLEAN")
    capm.operation = "INTERSECT"
    capm.solver = "MANIFOLD"
    capm.material_mode = "TRANSFER"
    capm.object = above
    above.data.materials.append(gcut)

    fps = cfg["render"]["fps"]
    Z = plan["z"]
    nfr = len(Z)
    scene.frame_start, scene.frame_end = 1, nfr
    if cfg["pieces"].get("ballistic"):
        # a stick comes loose when its top clears the blade bottoms above it
        thr = (lambda pc_: zbot_fn(pc_["rho_min"])) if funnel else (lambda pc_: zb)
        return _ballistic(cfg, scene, ball, pieces, below, off, plan, thr, log)
    bpy.ops.rigidbody.world_add()
    rbw = scene.rigidbody_world
    rbw.substeps_per_frame = 20
    rbw.solver_iterations = 30
    rbw.point_cache.frame_start, rbw.point_cache.frame_end = 1, nfr
    rbw.collection = bpy.data.collections.new("RB")
    # floor
    if cfg["pieces"].get("floor", False):
        fl = box("FloorRB", (0, 0, 0), (20, 20, 0.5))
        fl.location = (0, 0, -0.5)         # Bullet's BOX shape is centred on the origin
        _rb(fl, "PASSIVE", shape="BOX")
    pc = cfg["pieces"]
    ball.location = (off[0], off[1], Z[0])
    for k in range(nfr):
        ball.location = (off[0], off[1], Z[k])
        ball.keyframe_insert("location", frame=k + 1)
    released = []
    for pc_ in pieces:
        ob = pc_["ob"]
        _rb(ob, "ACTIVE", shape="CONVEX_HULL", mass=19300.0 * pc_["vol"],
            friction=lerp(*pc["friction"], s), restitution=lerp(*pc["restitution"], s),
            damping=lerp(*pc["damping"], s))
        # mesh is clipped at the blade tops while it is still part of the ball
        m = ob.modifiers.new("clip", "BOOLEAN")
        m.operation = "INTERSECT"
        m.solver = "MANIFOLD"
        m.material_mode = "TRANSFER"
        m.object = below
        rel = None
        for k in range(nfr):
            if Z[k] + pc_["top"] < zb - 0.004:
                rel = k
                break
        # keyframes for the whole level (ignored by Bullet once released), linear
        # so the kinematic velocity at the hand-over is exactly the ball's
        for k in range(nfr):
            ob.location = (off[0] + pc_["cen"][0], off[1] + pc_["cen"][1], Z[k] + pc_["cen"][2])
            ob.keyframe_insert("location", frame=k + 1)
        for fc in S._fcurves(ob.animation_data.action):
            for kp in fc.keyframe_points:
                kp.interpolation = "LINEAR"
        ob.rigid_body.kinematic = True
        ob.rigid_body.keyframe_insert("kinematic", frame=1)
        if rel is not None:
            ob.rigid_body.keyframe_insert("kinematic", frame=rel)
            ob.rigid_body.kinematic = False
            ob.rigid_body.keyframe_insert("kinematic", frame=rel + 1)
            released.append(rel)
        pc_["release"] = rel
    t0 = time.time()
    with bpy.context.temp_override(scene=scene, point_cache=rbw.point_cache):
        bpy.ops.ptcache.bake(bake=True)
    # piece trajectories (for checks and sound)
    T = np.zeros((nfr, len(pieces), 3))
    for k in range(nfr):
        scene.frame_set(k + 1)
        for q, pc_ in enumerate(pieces):
            T[k, q] = pc_["ob"].matrix_world.translation
    log(f"  level {li}: rigid bodies baked ({time.time() - t0:.1f}s), {len(released)} released")
    return scene, {"traj": T, "release": [pc_["release"] for pc_ in pieces],
                   "volumes": [pc_["vol"] for pc_ in pieces], "offset": off.tolist()}


def _obj(G, name, v, f, mat=None, smooth=True):
    """mesh object with consistent outward normals (Manifold booleans need them)"""
    import bmesh
    ob = G.mesh_object(name, v, f, mat, smooth=smooth)
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(ob.data)
    bm.free()
    ob.data.update()
    return ob


def _ballistic(cfg, scene, ball, pieces, below, off, plan, thr, log):
    """No collisions at all: each piece moves with the ball until its top
    clears the grid, then falls freely and straight down with the velocity it
    had (nothing can be pushed sideways)."""
    fps = cfg["render"]["fps"]
    Z, V = plan["z"], plan["v"]
    nfr = len(Z)
    # softness you can see: on impact the ball jiggles like a firm jelly
    # (volume preserving, amplitude grows with softness, capped so it never
    # flattens), pivoting on the blade tops; loose pieces keep wobbling
    # in length as they fall.
    jc = cfg.get("jiggle", {})
    sft = plan["pct"] / 100.0
    R, zp = cfg["ball"]["radius"], cfg["grid"]["top"]
    amp = jc.get("amp", 0.0) * sft ** 0.8
    fq, tau = lerp(*jc.get("freq", [7.0, 4.0]), sft), lerp(*jc.get("decay", [0.12, 0.32]), sft)
    k0 = next((k for k in range(nfr) if Z[k] - R < zp), nfr)

    def sz_at(t):
        return 1.0 - amp * math.exp(-t / tau) * math.sin(2 * math.pi * fq * t) if t > 0 else 1.0

    def scl(sz):
        sx = 1.0 / math.sqrt(sz)
        return (sx, sx, sz)

    # spinning rotor: the cutter turns at `spin` rev/s; from contact on the
    # ball turns with it (gripped by the blades). Angle 0 at contact.
    om = 2 * math.pi * cfg["grid"].get("spin", 0.0)

    def phi(k):
        return om * max(0, k - k0) / fps

    if om:
        for ob in scene.objects:
            if ob.name.split(".")[0] in ("Grid", "GridTrim"):
                for k in range(nfr):
                    ob.rotation_euler = (0.0, 0.0, om * (k - k0) / fps)
                    ob.keyframe_insert("rotation_euler", frame=k + 1)
                for fc in S._fcurves(ob.animation_data.action):
                    for kp in fc.keyframe_points:
                        kp.interpolation = "LINEAR"

    for k in range(nfr):
        S_ = scl(sz_at((k - k0) / fps))
        ball.location = (off[0], off[1], zp + (Z[k] - zp) * S_[2])
        ball.scale = S_
        ball.rotation_euler = (0.0, 0.0, phi(k))
        ball.keyframe_insert("location", frame=k + 1)
        ball.keyframe_insert("scale", frame=k + 1)
        ball.keyframe_insert("rotation_euler", frame=k + 1)
    T = np.zeros((nfr, len(pieces), 3))
    rels = []
    for q, pc_ in enumerate(pieces):
        ob = pc_["ob"]
        m = ob.modifiers.new("clip", "BOOLEAN")
        m.operation = "INTERSECT"
        m.solver = "MANIFOLD"
        m.material_mode = "TRANSFER"
        m.object = below
        zb_ = thr(pc_)
        rel = next((k for k in range(nfr) if Z[k] + pc_["top"] < zb_ - 0.004), None)
        c = pc_["cen"]
        for k in range(nfr):
            if rel is None or k <= rel:
                S_ = scl(sz_at((k - k0) / fps))
                ph = phi(k)
                cx, cy = c[0] * S_[0], c[1] * S_[1]
                T[k, q] = (off[0] + cx * math.cos(ph) - cy * math.sin(ph),
                           off[1] + cx * math.sin(ph) + cy * math.cos(ph), zp + (Z[k] + c[2] - zp) * S_[2])
                Sr, Tr, phr = S_, T[k, q].copy(), ph
            else:
                t = (k - rel) / fps
                sz = 1.0 + (Sr[2] - 1.0) * math.exp(-t / tau) * math.cos(2 * math.pi * fq * 1.4 * t) \
                    + 0.5 * amp * math.exp(-t / tau) * math.sin(2 * math.pi * fq * 1.4 * t)
                S_ = scl(sz)
                T[k, q] = (Tr[0], Tr[1], Tr[2] + V[rel] * t - 0.5 * G_ACC * t * t)
            ob.location = tuple(T[k, q])
            ob.scale = S_
            ob.rotation_euler = (0.0, 0.0, phr)
            ob.keyframe_insert("location", frame=k + 1)
            ob.keyframe_insert("scale", frame=k + 1)
            ob.keyframe_insert("rotation_euler", frame=k + 1)
        for fc in S._fcurves(ob.animation_data.action):
            for kp in fc.keyframe_points:
                kp.interpolation = "LINEAR"
        pc_["release"] = rel
        rels.append(rel)
    log(f"  level: ballistic fall, {sum(r is not None for r in rels)} released")
    return scene, {"traj": T, "release": rels, "volumes": [pc_["vol"] for pc_ in pieces],
                   "offset": off.tolist()}


def _rb(ob, kind, shape, mass=1.0, friction=0.5, restitution=0.0, damping=0.05):
    import bpy
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)
    bpy.ops.rigidbody.object_add(type=kind)
    ob.select_set(False)
    r = ob.rigid_body
    r.collision_shape = shape
    r.mesh_source = "BASE"
    r.mass = max(1e-3, mass)
    r.friction = friction
    r.restitution = restitution
    r.linear_damping = damping
    r.angular_damping = damping * 2
    r.use_margin = True
    r.collision_margin = 0.001


def _mesh_volume(me, X):
    me.calc_loop_triangles()
    tri = np.empty(len(me.loop_triangles) * 3, int)
    me.loop_triangles.foreach_get("vertices", tri)
    tri = tri.reshape(-1, 3)
    a, b, c = X[tri[:, 0]], X[tri[:, 1]], X[tri[:, 2]]
    return float(abs(np.einsum("ij,ij->i", a, np.cross(b, c)).sum()) / 6.0)


def _cells(g):
    """Cell layout of the grid: (centres [(x, y)], interior polygon [(x, y)]
    around a centre, circumradius). square: n×n cells; hex: honeycomb with
    flat-to-flat distance `pitch` (cells fully inside the plate only)."""
    p, b, half = g["pitch"], g["blade"], g["half"]
    if g.get("shape", "square") == "hex":
        a = (p - b) / 2                     # inradius of the open cell
        rc = a / math.cos(math.pi / 6)      # circumradius
        poly = [(rc * math.cos(math.pi / 6 + k * math.pi / 3), rc * math.sin(math.pi / 6 + k * math.pi / 3))
                for k in range(6)]          # pointy-top hexagon
        dx, dy = p, p * math.sqrt(3) / 2
        cen = []
        m = int(half / dy) + 2
        for j in range(-m, m + 1):
            for i in range(-m - 1, m + 2):
                x, y = i * dx + (dx / 2 if j % 2 else 0.0), j * dy
                if abs(x) - a < half and abs(y) - rc < half:   # partial cells run into the frame
                    cen.append((x, y))
        return cen, poly, rc
    n = int(round(2 * half / p))
    w = (p - b) / 2
    cen = [(-half + p * (i + 0.5), -half + p * (j + 0.5)) for i in range(n) for j in range(n)]
    return cen, [(-w, -w), (w, -w), (w, w), (-w, w)], w * math.sqrt(2)


def _poly_cells(g):
    sh = g.get("shape")
    return (_voronoi_cells(g) if sh == "voronoi" else _strip_cells(g) if sh == "strips"
            else _rotor_cells(g) if sh == "rotor" else _web_cells(g))


def _rotor_cells(g):
    """Rotor cutter: a hub ring and `blades` curved (spiral) blades, theta =
    theta_j + twist * r, running out past the rim. One polygon per cell."""
    b, half = g["blade"], g["half"]
    nb, tw = int(g.get("blades", 8)), g.get("twist", 1.2)
    hub = g.get("hub", 0.07)
    polys = [_circle(hub - b / 2, 64)]
    r1 = half + 0.1
    rs = np.linspace(hub + b / 2, r1, 40)
    for j in range(nb):
        t0, t1 = 2 * math.pi * j / nb, 2 * math.pi * (j + 1) / nb
        pts = []
        for r in rs:                                  # blade j side, outward
            a = t0 + tw * r + math.asin(min(0.99, b / 2 / r))
            pts.append((r * math.cos(a), r * math.sin(a)))
        for r in rs[::-1]:                            # blade j+1 side, inward
            a = t1 + tw * r - math.asin(min(0.99, b / 2 / r))
            pts.append((r * math.cos(a), r * math.sin(a)))
        polys.append(pts)
    return polys


def _poly_dist(P):
    """distance from the origin to a polygon (0 if inside)"""
    P = np.asarray(P, float)
    Q = np.roll(P, -1, 0)
    cr = P[:, 0] * Q[:, 1] - P[:, 1] * Q[:, 0]
    if np.all(cr >= 0) or np.all(cr <= 0):
        return 0.0
    d = Q - P
    t = np.clip(-(P * d).sum(1) / np.maximum((d * d).sum(1), 1e-12), 0, 1)
    C = P + d * t[:, None]
    return float(np.hypot(C[:, 0], C[:, 1]).min())


def _strip_cells(g):
    """Egg-slicer cutter: parallel blades every `pitch` at angle `angle` (deg);
    each open strip is a long rectangle (the plate outline trims them)."""
    p, b = g["pitch"], g["blade"]
    th = math.radians(g.get("angle", 0.0))
    u, v = np.array([math.cos(th), math.sin(th)]), np.array([-math.sin(th), math.cos(th)])
    L, ph = 3.0, g.get("phase", 0.5) * p
    out = []
    for j in range(-int(L / p), int(L / p) + 1):
        a, c = j * p + ph + b / 2, (j + 1) * p + ph - b / 2
        out.append([tuple(map(float, q)) for q in (-L * u + a * v, L * u + a * v, L * u + c * v, -L * u + c * v)])
    return out


def _offset_poly(P, d):
    """mitred outward offset of a CCW polygon (convex or star-shaped)"""
    P = np.asarray(P, float)
    n = len(P)
    out = []
    for i in range(n):
        a, b, c = P[i - 1], P[i], P[(i + 1) % n]
        e1, e2 = (b - a) / np.linalg.norm(b - a), (c - b) / np.linalg.norm(c - b)
        n1, n2 = np.array([e1[1], -e1[0]]), np.array([e2[1], -e2[0]])
        m = n1 + n2
        out.append(tuple(map(float, b + m * (d / (1.0 + n1 @ n2)))))
    return out


def _outline(g, d=0.0):
    """plate outline offset by d: circle of radius `half`, or a regular
    polygon (`outline: triangle|square|pentagon`) with inradius `half`"""
    if g.get("outline") == "star":
        n, ri, ro = int(g.get("points", 6)), g["half"], g.get("outer", 1.6 * g["half"])
        rot = math.radians(g.get("outline_rot", 90.0))
        P = [((ro if k % 2 == 0 else ri) * math.cos(rot + math.pi * k / n),
              (ro if k % 2 == 0 else ri) * math.sin(rot + math.pi * k / n)) for k in range(2 * n)]
        return _offset_poly(P, d)
    if g.get("outline") == "flower":
        n, amp = int(g.get("points", 5)), g.get("lobe", 0.28)
        rot = math.radians(g.get("outline_rot", -90.0))
        P = []
        for k in range(240):
            t = 2 * math.pi * k / 240
            r = g["half"] + amp * (0.5 + 0.5 * math.cos(n * (t - rot))) ** 1.5
            P.append((r * math.cos(t), r * math.sin(t)))
        return _offset_poly(P, d)
    nv = {"triangle": 3, "square": 4, "pentagon": 5, "hexagon": 6}.get(g.get("outline", "circle"))
    if nv is None:
        return _circle(g["half"] + d)
    r = (g["half"] + d) / math.cos(math.pi / nv)
    rot = math.radians(g.get("outline_rot", -90.0))
    return [(r * math.cos(rot + 2 * math.pi * k / nv), r * math.sin(rot + 2 * math.pi * k / nv)) for k in range(nv)]


def _voronoi_cells(g):
    """Cracked-stone cutter: relaxed (blue-noise) Voronoi cells of mean size
    ~`pitch` over the round plate, each shrunk by half a blade. Deterministic
    from `vseed`. Returns one polygon (absolute x, y) per cell."""
    p, b, half = g["pitch"], g["blade"], g["half"]
    rng = np.random.default_rng(int(g.get("vseed", 7)))
    R = half + 1.5 * p
    dmin = g.get("spacing", 0.85) * p
    pts = []
    for _ in range(200000):                       # dart throwing
        q = rng.uniform(-R, R, 2)
        if q @ q > R * R:
            continue
        if pts and np.min(np.sum((np.asarray(pts) - q) ** 2, 1)) < dmin * dmin:
            continue
        pts.append(q)
    P = np.asarray(pts)

    def clip(poly, n, c):                          # keep n·x <= c
        out = []
        for i in range(len(poly)):
            a, bb = poly[i], poly[(i + 1) % len(poly)]
            da, db = n @ a - c, n @ bb - c
            if da <= 0:
                out.append(a)
            if da * db < 0:
                out.append(a + (bb - a) * (da / (da - db)))
        return out

    def cells(P, shrink):
        res = []
        for i, s in enumerate(P):
            poly = [s + np.array(v) * 3 * p for v in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
            d = P - s
            near = np.where((np.sum(d * d, 1) < (3 * p) ** 2) & (np.arange(len(P)) != i))[0]
            for j in near:
                L = np.linalg.norm(d[j])
                n = d[j] / L
                poly = clip(poly, n, n @ s + L / 2 - shrink)
                if len(poly) < 3:
                    break
            res.append(poly)
        return res

    for _ in range(int(g.get("relax", 3))):        # Lloyd relaxation (interior seeds)
        C = cells(P, 0.0)
        for i, poly in enumerate(C):
            if np.hypot(*P[i]) < half and len(poly) >= 3:
                P[i] = np.mean(poly, 0)
    out = []
    for poly in cells(P, b / 2):
        if len(poly) < 3:
            continue
        A = np.asarray(poly)
        if np.hypot(A[:, 0], A[:, 1]).min() > half:
            continue
        out.append([tuple(map(float, v)) for v in A])
    return out


def _web_cells(g):
    """Spider-web cutter: a solid hub, concentric ring blades every `pitch`
    and `spokes` radial blades. Returns one polygon (absolute x, y) per cell."""
    pr, b, half = g["pitch"], g["blade"], g["half"]
    ns, ph = int(g.get("spokes", 10)), math.radians(g.get("phase", 0.0))
    hub = g.get("hub", pr)
    polys = [[((hub - b / 2) * math.cos(2 * math.pi * k / 64), (hub - b / 2) * math.sin(2 * math.pi * k / 64))
              for k in range(64)]]
    r = hub
    while r + b < half:
        ri, ro = r + b / 2, min(r + pr, half) - b / 2
        for j in range(ns):
            t0, t1 = ph + 2 * math.pi * j / ns, ph + 2 * math.pi * (j + 1) / ns
            pts = []
            for rr, rev in ((ro, False), (ri, True)):
                d = math.asin(min(0.99, (b / 2) / rr))
                a0, a1 = t0 + d, t1 - d
                nseg = max(3, int((a1 - a0) * rr / 0.008))
                arc = [(rr * math.cos(a0 + (a1 - a0) * q / nseg), rr * math.sin(a0 + (a1 - a0) * q / nseg))
                       for q in range(nseg + 1)]
                pts += arc[::-1] if rev else arc
            polys.append(pts)
        r += pr
    return polys


def _circle(r, n=192):
    return [(r * math.cos(2 * math.pi * k / n), r * math.sin(2 * math.pi * k / n)) for k in range(n)]


def _prism(G, name, poly, z0, z1, mat=None, at=(0.0, 0.0)):
    m = len(poly)
    v = [(at[0] + x, at[1] + y, z) for z in (z0, z1) for (x, y) in poly]
    f = [tuple(range(m))[::-1], tuple(range(m, 2 * m))]
    f += [(k, (k + 1) % m, m + (k + 1) % m, m + k) for k in range(m)]
    return _obj(G, name, v, f, mat, smooth=False)


def _revolve_loop(loop, n=256):
    """closed (r, z) loop (not touching the axis) revolved around Z"""
    m = len(loop)
    V = [(r * math.cos(2 * math.pi * j / n), r * math.sin(2 * math.pi * j / n), z)
         for j in range(n) for (r, z) in loop]
    F = [(j * m + i, j * m + (i + 1) % m, ((j + 1) % n) * m + (i + 1) % m, ((j + 1) % n) * m + i)
         for j in range(n) for i in range(m)]
    return V, F


def _build_funnel(G, g, conc, trim):
    """Conical sieve: square-slit blades whose tops (gold) and bottoms follow
    a cone, inside a concrete rim with a gold inlay."""
    import bpy
    from bb.meshgen import revolve_profile
    ztop, zbot = _funnel_fns(g)
    Rr, t, fw = g["half"], g["trim"], g["frame"]
    cells, poly, _ = _cells(g)
    V, F = [], []
    m = len(poly)
    for (cx, cy) in cells:
        o = len(V)
        V += [(cx + x, cy + y, z) for z in (zbot(0) - 1, ztop(Rr) + 1) for (x, y) in poly]
        F += [tuple(o + k for k in range(m))[::-1], tuple(o + m + k for k in range(m))]
        F += [(o + k, o + (k + 1) % m, o + m + (k + 1) % m, o + m + k) for k in range(m)]
    hole = _obj(G, "Holes", V, F, None, smooth=False)
    for name, prof, mat in (
            ("Grid", [(0, zbot(0)), (Rr, zbot(Rr)), (Rr, ztop(Rr) - t), (0, ztop(0) - t)], conc),
            ("GridTrim", [(0, ztop(0) - t), (Rr, ztop(Rr) - t), (Rr, ztop(Rr)), (0, ztop(0))], trim)):
        v_, f_ = revolve_profile(prof, 256)
        ob = _obj(G, name, v_, f_, mat, smooth=False)
        md = ob.modifiers.new("holes", "BOOLEAN")
        md.operation = "DIFFERENCE"
        md.solver = "MANIFOLD"
        md.object = hole
        G.bake(ob)
        bv = ob.modifiers.new("bevel", "BEVEL")
        bv.width = 0.0015
        bv.segments = 2
        bv.limit_method = "ANGLE"
    bpy.data.objects.remove(hole)
    # rim: concrete ring around the cone, flaring like a funnel lip
    lip = [(Rr - 0.0005, zbot(Rr) - 0.03), (Rr + fw * 0.6, zbot(Rr) - 0.03),
           (Rr + fw, ztop(Rr) + 0.012), (Rr - 0.0005, ztop(Rr) + 0.012)]
    v_, f_ = _revolve_loop(lip)
    rim = _obj(G, "Frame", v_, f_, conc, smooth=False)
    bv = rim.modifiers.new("bevel", "BEVEL")
    bv.width = 0.006
    bv.segments = 3
    bv.limit_method = "ANGLE"
    a, c = _circle(Rr + fw * 0.35), _circle(Rr + fw * 0.65)
    n = len(a)
    zz = ztop(Rr) + 0.0125
    v = [(x, y, zz) for x, y in c] + [(x, y, zz) for x, y in a]
    f = [(k, (k + 1) % n, n + (k + 1) % n, n + k) for k in range(n)]
    _obj(G, "FrameInlay", v, f, trim, smooth=False)


def _build_web(G, g, conc, trim):
    """Round plate cut by the web cells, gold layer on the blade tops, round
    concrete frame with a gold inlay ring."""
    import bpy
    half, Hb, zt, t, fw = g["half"], g["height"], g["top"], g["trim"], g["frame"]
    V, F = [], []
    for P in _poly_cells(g):
        m, o = len(P), len(V)
        V += [(x, y, z) for z in (zt - Hb - 1, zt + 1) for (x, y) in P]
        F += [tuple(o + k for k in range(m))[::-1], tuple(o + m + k for k in range(m))]
        F += [(o + k, o + (k + 1) % m, o + m + (k + 1) % m, o + m + k) for k in range(m)]
    hole = _obj(G, "Holes", V, F, None, smooth=False)
    for name, z0, z1, mat in (("Grid", zt - Hb, zt - t, conc), ("GridTrim", zt - t, zt, trim)):
        ob = _prism(G, name, _outline(g), z0, z1, mat)
        m = ob.modifiers.new("holes", "BOOLEAN")
        m.operation = "DIFFERENCE"
        m.solver = "MANIFOLD"
        m.object = hole
        G.bake(ob)
        bv = ob.modifiers.new("bevel", "BEVEL")
        bv.width = 0.0015
        bv.segments = 2
        bv.limit_method = "ANGLE"
    bpy.data.objects.remove(hole)
    fo = g.get("frame_outline")
    outer = _prism(G, "Frame", _outline(dict(g, outline=fo, outline_rot=g.get("frame_rot", 0.0)), fw) if fo
                   else _outline(g, fw), zt - Hb - 0.01, zt + 0.012, conc)
    inner = _prism(G, "FrameHole", _outline(g, -0.0005), zt - Hb - 1, zt + 1)
    m = outer.modifiers.new("hole", "BOOLEAN")
    m.operation = "DIFFERENCE"
    m.solver = "MANIFOLD"
    m.object = inner
    G.bake(outer)
    bpy.data.objects.remove(inner)
    bv = outer.modifiers.new("bevel", "BEVEL")
    bv.width = 0.006
    bv.segments = 3
    bv.limit_method = "ANGLE"
    a, c = _outline(g, fw * 0.35), _outline(g, fw * 0.65)
    n = len(a)
    v = [(x, y, zt + 0.0125) for x, y in c] + [(x, y, zt + 0.0125) for x, y in a]
    f = [(k, (k + 1) % n, n + (k + 1) % n, n + k) for k in range(n)]
    _obj(G, "FrameInlay", v, f, trim, smooth=False)


def _build_grid(G, g, conc, trim):
    """Square-cell grid: one concrete plate with n×n square holes, a thin gold
    layer on the blade tops, and a concrete frame with a gold inlay."""
    import bpy
    p, b, half, Hb, zt = g["pitch"], g["blade"], g["half"], g["height"], g["top"]
    n = int(round(2 * half / p))
    w = (p - b) / 2

    def slab(name, z0, z1, mat, hw=half):
        v = [(sx * hw, sy * hw, z) for z in (z0, z1) for sx in (-1, 1) for sy in (-1, 1)]
        f = [(0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5)]
        return _obj(G, name, v, f, mat, smooth=False)

    # all cell holes as one mesh
    if g.get("shape") in ("web", "voronoi", "strips", "rotor"):
        return _build_web(G, g, conc, trim)
    if g.get("shape") == "funnel":
        return _build_funnel(G, g, conc, trim)
    cells, poly, _ = _cells(g)
    V, F = [], []
    m = len(poly)
    for (cx, cy) in cells:
        o = len(V)
        V += [(cx + x, cy + y, z) for z in (zt - Hb - 1, zt + 1) for (x, y) in poly]
        F += [tuple(o + k for k in range(m))[::-1], tuple(o + m + k for k in range(m))]
        F += [(o + k, o + (k + 1) % m, o + m + (k + 1) % m, o + m + k) for k in range(m)]
    holes = _obj(G, "Holes", V, F, None, smooth=False)
    t = g["trim"]
    for name, z0, z1, mat in (("Grid", zt - Hb, zt - t, conc), ("GridTrim", zt - t, zt, trim)):
        ob = slab(name, z0, z1, mat)
        m = ob.modifiers.new("holes", "BOOLEAN")
        m.operation = "DIFFERENCE"
        m.solver = "MANIFOLD"
        m.object = holes
        G.bake(ob)
        bv = ob.modifiers.new("bevel", "BEVEL")
        bv.width = 0.0015
        bv.segments = 2
        bv.limit_method = "ANGLE"
    bpy.data.objects.remove(holes)
    # frame
    fw = g["frame"]
    outer = slab("Frame", zt - Hb - 0.01, zt + 0.012, conc, half + fw)
    inner = slab("FrameHole", zt - Hb - 1, zt + 1, None, half - 0.0005)
    m = outer.modifiers.new("hole", "BOOLEAN")
    m.operation = "DIFFERENCE"
    m.solver = "MANIFOLD"
    m.object = inner
    G.bake(outer)
    bpy.data.objects.remove(inner)
    bv = outer.modifiers.new("bevel", "BEVEL")
    bv.width = 0.006
    bv.segments = 3
    bv.limit_method = "ANGLE"
    # gold inlay on the frame top
    a, c = half + fw * 0.35, half + fw * 0.65
    v = [(-c, -c, 0), (c, -c, 0), (c, c, 0), (-c, c, 0), (-a, -a, 0), (a, -a, 0), (a, a, 0), (-a, a, 0)]
    zz = zt + 0.0125
    v = [(x, y, zz) for x, y, _ in v]
    f = [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    _obj(G, "FrameInlay", v, f, trim, smooth=False)


# ====================================================================== sound
def synth_audio(cfg, plans, infos, tl, path, sr=44100):
    import wave
    fps = cfg["render"]["fps"]
    n = int(len(tl) / fps * sr) + sr // 4
    out = np.zeros(n)
    rng = np.random.default_rng(11)
    R, zt = cfg["ball"]["radius"], cfg["grid"]["top"]
    hf = rng.standard_normal(n)
    hf = hf - np.convolve(hf, np.ones(6) / 6, "same")          # bright "shhk" noise
    env = np.zeros(n)
    for f, (li, k) in enumerate(tl):
        pl, inf = plans[li], infos[li]
        s = cfg["levels"][li] / 100
        z, v = pl["z"], pl["v"]
        k1 = min(k + 1, len(z) - 1)
        h = z[k] - zt
        cutting = abs(h) < R and v[k] < -0.02
        if "eng" in pl:
            cutting = pl["eng"][k] > 0 and v[k] < -0.02
            h = R * math.sqrt(max(0.0, 1 - pl["eng"][k]))
        i0, i1 = int(f / fps * sr), int((f + 1) / fps * sr)
        if cutting:
            r2 = max(0.0, R * R - h * h) / (R * R)
            env[i0:i1] += min(1.0, abs(v[k]) / 2.0) * (0.3 + 0.7 * r2) * 0.35
        # first touch of the blades: metallic tick
        touch = (z[k - 1] - R) >= zt > (z[k] - R) if "eng" not in pl else \
            (k > 0 and pl["eng"][k - 1] == 0 and pl["eng"][k] > 0)
        if k > 0 and touch:
            _clink(out, i0, sr, rng, 0.9, 2400 + 900 * (1 - s), 1.0 - 0.4 * s)
        # sticks landing on the floor / on each other
        T = inf["traj"]
        if len(T) and k1 < len(T) and k > 0:
            vz0 = (T[k, :, 2] - T[k - 1, :, 2]) * fps
            vz1 = (T[k1, :, 2] - T[k, :, 2]) * fps
            hit = np.where((vz0 < -1.0) & (vz1 - vz0 > 1.0))[0]
            for q in hit[:6]:
                a = min(1.0, (vz1[q] - vz0[q]) / 5.0) * 0.5
                _clink(out, i0 + int(rng.uniform(0, sr / fps)), sr, rng, a,
                       rng.uniform(2800, 5200) * (1 - 0.35 * s), 1.0 - 0.5 * s)
    env = np.convolve(env, np.ones(400) / 400, "same")
    out += hf * env
    # soft tick on every cut between levels
    for f in range(1, len(tl)):
        if tl[f][0] != tl[f - 1][0]:
            t = np.arange(int(0.05 * sr)) / sr
            i = int(f / fps * sr)
            out[i:i + len(t)] += np.sin(2 * np.pi * 1100 * t) * np.exp(-t * 80) * 0.1
    out = np.tanh(out / (np.abs(out).max() or 1) * 1.5) / np.tanh(1.5) * 0.85
    mu = cfg.get("music", {})
    if mu.get("enabled", False):
        # original relaxing music (synthesized here, no copyright), kept low under the SFX
        from bb.music import ambient
        bg = ambient(n / sr, seed=int(mu.get("seed", cfg["seed"])), bpm=float(mu.get("bpm", 72)))
        bg = np.pad(bg, (0, max(0, n - len(bg))))[:n]
        out = out * float(mu.get("sfx_level", 0.75)) + bg * float(mu.get("level", 0.14))
        out = np.clip(out, -0.98, 0.98)
    pcm = (np.stack([out, out], 1) * 32767).astype(np.int16)
    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())


def _clink(out, i, sr, rng, amp, f0, bright):
    t = np.arange(int(0.35 * sr)) / sr
    sig = sum(np.sin(2 * np.pi * f0 * r * t + rng.uniform(0, 6)) * np.exp(-t * d / max(0.3, bright)) * wgt
              for r, d, wgt in ((1.0, 18, 0.6), (2.76, 30, 0.3 * bright), (5.4, 45, 0.15 * bright)))
    j = min(len(out), i + len(sig))
    if i < len(out):
        out[i:j] += sig[:j - i] * amp


# ====================================================================== checks
def physics_checks(cfg, plans, infos):
    fps = cfg["render"]["fps"]
    R, zt = cfg["ball"]["radius"], cfg["grid"]["top"]
    out = []
    for pl, inf in zip(plans, infos):
        z, v = pl["z"], pl["v"]
        contact = next((k for k in range(len(z)) if (z[k] < pl["contact_z"] if "contact_z" in pl
                                                      else z[k] - R < zt)), None)
        rest = next((k for k in range(len(z)) if contact is not None and k > contact
                     and np.all(np.abs(v[k:]) < 1e-3)), None)
        T = inf["traj"]
        rel = [r for r in inf["release"] if r is not None]
        lat = 0.0                                  # sideways speed after release only
        for q, r in enumerate(inf["release"]):
            if r is not None and r + 2 < len(T):
                d = np.diff(T[r + 1:, q, :2], axis=0)
                lat = max(lat, float(np.hypot(d[:, 0], d[:, 1]).max() * fps))
        out.append({"pct": pl["pct"], "passes": pl["passes"], "K_over_g": round(pl["K_over_g"], 3),
                    "impact_frame": contact,
                    "frames_contact_to_rest": None if rest is None else rest - contact,
                    "cut_depth_final": round(float((pl["contact_z"] - z[-1]) if "contact_z" in pl
                                                   else zt - (z[-1] - R)), 3),
                    "pieces": len(inf["release"]), "released": len(rel),
                    "first_release_frame": min(rel) if rel else None,
                    "pieces_max_sideways_speed_mps": round(lat, 3)})
    return out


def object_coverage(cfg):
    c = cfg["camera"]
    li, k = S.timeline(cfg)[0]
    pl = plan_level(cfg, cfg["levels"][li])
    off = level_offset(cfg, li)
    P = np.array([off[0], off[1], pl["z"][k]])
    loc = np.array(c["location"], float)
    d = P - loc
    fwd = np.array(c["target"], float) - loc
    fwd /= np.linalg.norm(fwd)
    zc = d @ fwd
    W, H = 1080, 1920
    fpx = c["focal_length"] / 36.0 * W
    r_px = fpx * cfg["ball"]["radius"] / zc
    right = np.cross(fwd, [0, 0, 1])
    right /= np.linalg.norm(right)
    up = np.cross(right, fwd)
    v = H / 2 - fpx * (d @ up) / zc
    # visible part of the disc (clipped at the top edge of the frame)
    ys = np.linspace(v - r_px, v + r_px, 400)
    wv = 2 * np.sqrt(np.maximum(0, r_px ** 2 - (ys - v) ** 2))
    vis = wv[(ys >= 0) & (ys <= H)].sum() * (ys[1] - ys[0])
    return float(vis / (W * H))


# ====================================================================== main
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("config")
    ap.add_argument("--set", action="append")
    ap.add_argument("--plan", action="store_true")
    ap.add_argument("--still", help="level:frame -> single PNG")
    ap.add_argument("--txt-only", action="store_true", help="rewrite the .txt and its text checks")
    args = ap.parse_args()
    cfg = load_cfg(args.config, args.set)
    work = os.path.join(ROOT, "work", cfg["name"])
    os.makedirs(os.path.join(work, "frames"), exist_ok=True)
    if args.txt_only:
        out_dir = os.path.join(ROOT, "videos", cfg["name"])
        meta, issues = S.write_txt(cfg, os.path.join(out_dir, cfg["name"] + ".txt"))
        ck = os.path.join(out_dir, "checks.json")
        if os.path.exists(ck):
            with open(ck) as fh:
                rep = json.load(fh)
            rep["text_issues"] = issues
            with open(ck, "w") as fh:
                json.dump(rep, fh, indent=1)
        print(open(os.path.join(out_dir, cfg["name"] + ".txt")).read(), "issues:", issues)
        return
    plans = [plan_level(cfg, p) for p in cfg["levels"]]
    if args.plan:
        R, zt = cfg["ball"]["radius"], cfg["grid"]["top"]
        for pl in plans:
            d = pl["contact_z"] - pl["z"][-1] if "contact_z" in pl else zt - (pl["z"][-1] - R)
            print(pl["pct"], "pass" if pl["passes"] else "stop", f"K/g={pl['K_over_g']:.2f}",
                  f"depth={d:.3f}", f"z_end={pl['z'][-1]:.2f}")
        return
    import bpy
    tl = S.timeline(cfg)
    if args.still:
        li, k = map(int, args.still.split(":"))
        scene, _ = build_level(cfg, li, plans[li])
        scene.frame_set(k + 1)
        out = os.path.join(work, f"still_{li}_{k}.png")
        scene.render.filepath = out
        bpy.ops.render.render(write_still=True)
        print("still ->", out)
        return
    infos = []
    info_dir = os.path.join(work, "levels")
    os.makedirs(info_dir, exist_ok=True)
    for li in range(len(cfg["levels"])):
        frames = [(f, k) for f, (l2, k) in enumerate(tl) if l2 == li]
        need = [(f, k) for f, k in frames if not os.path.exists(os.path.join(work, "frames", f"{f:04d}.png"))]
        ipath = os.path.join(info_dir, f"level_{li:02d}.npz")
        if not need and os.path.exists(ipath):
            d = np.load(ipath, allow_pickle=True)
            infos.append({"traj": d["traj"], "release": list(d["release"]), "volumes": list(d["volumes"])})
            continue
        scene, info = build_level(cfg, li, plans[li])
        np.savez(ipath, traj=info["traj"], release=np.array(info["release"], dtype=object),
                 volumes=np.array(info["volumes"]))
        infos.append(info)
        for f, k in need:
            scene.frame_set(k + 1)
            scene.render.filepath = os.path.join(work, "frames", f"{f:04d}.png")
            t0 = time.time()
            bpy.ops.render.render(write_still=True)
            print(f"frame {f + 1}/{len(tl)} (level {li}, {time.time() - t0:.1f}s)", flush=True)
    # sound + encode (reuses the shorts encoder with this video's sound)
    S.synth_audio = lambda c, sims, t, path: synth_audio(c, plans, infos, t, path)
    out_dir = os.path.join(ROOT, "videos", cfg["name"])
    os.makedirs(out_dir, exist_ok=True)
    mp4 = os.path.join(out_dir, cfg["name"] + ".mp4")
    boxes = S.encode(cfg, [None] * len(cfg["levels"]), work, mp4)
    rep = {"physics": physics_checks(cfg, plans, infos),
           "frame0_object_coverage": round(object_coverage(cfg), 3),
           "video": S.video_checks(cfg, mp4, boxes, os.path.join(out_dir, "review"))}
    meta, issues = S.write_txt(cfg, os.path.join(out_dir, cfg["name"] + ".txt"))
    rep["text_issues"] = issues
    with open(os.path.join(out_dir, "checks.json"), "w") as fh:
        json.dump(rep, fh, indent=1)
    print(json.dumps(rep, indent=1))


if __name__ == "__main__":
    main()
