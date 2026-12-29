#!/usr/bin/env python3
"""GoldTextures shorts generator: "Gold <Object> vs 10 Textures #N".

    python3 shorts.py shorts/ball_hole.yaml              # full video
    python3 shorts.py shorts/ball_hole.yaml --sim-only   # physics + checks only
    python3 shorts.py shorts/ball_hole.yaml --still 0:12 # level 0, sim frame 12 -> PNG
    python3 shorts.py shorts/x.yaml --set object.radius=0.45 --set seed=3

Pipeline: YAML -> plastic soft-metal simulation per % Soft level (cached in
work/<name>/) -> Blender/Cycles frames -> labels + SFX -> H.264 MP4 ->
automatic checks (hook, loop, settling, volume, ffprobe, texts) ->
review PNGs + .txt with title/description/hashtags/pinned comment."""
import argparse
import copy
import hashlib
import json
import math
import os
import subprocess
import sys
import time

import numpy as np
import yaml

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)

from bb.plastic import PlasticBody, softness_params  # noqa: E402
from bb.stages import OBJECTS, STAGES  # noqa: E402

DEFAULTS = {
    "name": "short",
    "series": "Gold Ball vs 10 Textures",
    "number": 1,
    "seed": 1,
    "stage": {"type": "hole"},
    "object": {"type": "ball"},
    "levels": [10, 20, 30, 40, 50, 60, 70, 80, 90, 100],
    "timing": {"step": 1.75, "lead": 0.2, "drop_height": 1.15, "drop_speed": 1.2,
               "substeps": 8, "iters": 3, "cage_cells": 15},
    "text": {"label": "{pct}% Soft", "question": "", "font": "Inter Black",
             "label_size": 0.064, "label_y": 0.145, "question_size": 0.030, "question_y": 0.088},
    "audio": True,
    "gold": {}, "concrete": {},
    "lighting": {}, "camera": {}, "render": {},
    "meta": {},
}


def deep_merge(a, b):
    out = copy.deepcopy(a)
    for k, v in (b or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = deep_merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def load_cfg(path, sets):
    with open(path) as fh:
        cfg = deep_merge(DEFAULTS, yaml.safe_load(fh) or {})
    for it in sets or []:
        k, _, v = it.partition("=")
        d = cfg
        ks = k.split(".")
        for p in ks[:-1]:
            d = d.setdefault(p, {})
        d[ks[-1]] = yaml.safe_load(v)
    from bb.goldlib import STUDIO_DEFAULT
    for k in ("lighting", "camera", "render"):
        cfg[k] = deep_merge(STUDIO_DEFAULT[k], cfg[k])
    return cfg


def level_cfg(cfg, li):
    """cfg for one level: `level_overrides[li]` (e.g. a different hole per level) merged in"""
    ov = cfg.get("level_overrides")
    return deep_merge(cfg, ov[li]) if ov else cfg


def pct_eff(cfg, li):
    """softness actually simulated for level li (`fixed_pct` keeps it constant)"""
    return cfg.get("fixed_pct") or cfg["levels"][li]


def make(cfg):
    st = cfg["stage"].copy()
    ob = cfg["object"].copy()
    stage = STAGES[st.pop("type")](**st)
    obj = OBJECTS[ob.pop("type")](**ob)
    return stage, obj


# ====================================================================== sim
def sim_key(cfg, pct):
    keys = {k: cfg[k] for k in ("stage", "object", "timing", "seed")}
    # per-level playback durations only change the edit, not the simulation
    keys["timing"] = {k: v for k, v in keys["timing"].items() if k != "steps"}
    if cfg.get("physics"):
        keys["physics"] = cfg["physics"]
    keys["softness_scale"] = cfg.get("softness_scale", 1.0)
    keys["pct"] = pct
    keys["fps"] = cfg["render"]["fps"]
    if dough_cfg(cfg):
        keys["physics"] = dict(cfg["physics"], dough={k: v for k, v in dough_cfg(cfg).items() if k not in ("table", "extrude_from")})
        if pct >= dough_cfg(cfg).get("extrude_from", 101):
            with open(os.path.join(ROOT, "bb/extrude.py"), "rb") as fh:
                keys["extrude"] = hashlib.sha1(fh.read()).hexdigest()
        keys["mat"] = dough_params(cfg, pct)
        # only what the gold touches: the hole itself, not the looks of the slab
        st = make(cfg)[0]
        a = np.linspace(-0.6, 0.6, 61)
        Q = np.stack(np.meshgrid(a, a), -1).reshape(-1, 2)
        keys["stage"] = [round(st.zc, 5), round(st.T, 5), hashlib.sha1(np.round(st.d2(Q), 4).tobytes()).hexdigest()]
        if getattr(st, "solver", None):
            keys["solver"] = st.solver
        keys["timing"].pop("dip", None)
    if cfg["stage"]["type"] == "layerplate":
        with open(os.path.join(ROOT, "bb/layers.py"), "rb") as fh:
            keys["layers"] = hashlib.sha1(fh.read()).hexdigest()
    for f in ("bb/mpm.py",) if dough_cfg(cfg) else ("bb/plastic.py", "bb/stages.py"):
        with open(os.path.join(ROOT, f), "rb") as fh:
            keys[f] = hashlib.sha1(fh.read()).hexdigest()
    return hashlib.sha1(json.dumps(keys, sort_keys=True).encode()).hexdigest()[:10]


def rot(yaw, tilt):
    cy, sy, ct, s_t = math.cos(yaw), math.sin(yaw), math.cos(tilt), math.sin(tilt)
    Rz = np.array([[cy, -sy, 0], [sy, cy, 0], [0, 0, 1]])
    Rx = np.array([[1, 0, 0], [0, ct, -s_t], [0, s_t, ct]])
    return Rz @ Rx


def dough_cfg(cfg):
    return (cfg.get("physics") or {}).get("dough")


def dough_params(cfg, pct):
    """% Soft -> material (mu, sy, visc, coh), log-interpolated between the table rows"""
    t = sorted((float(k), v) for k, v in dough_cfg(cfg)["table"].items())
    x = [k for k, _ in t]
    return [float(np.exp(np.interp(pct, x, [math.log(max(v[i], 1e-3)) for _, v in t]))) for i in range(4)]


def pack_meshes(Vs, Ts, As=()):
    vo, to = np.cumsum([0] + [len(v) for v in Vs]), np.cumsum([0] + [len(t) for t in Ts])
    out = dict(V=np.concatenate(Vs), T=np.concatenate(Ts), vo=vo, to=to)
    if len(As):
        out["A"] = np.concatenate(As)      # rest xyz + velocity xyz per vertex
    return out


def unpack_meshes(d):
    n = len(d["vo"]) - 1
    d["render"] = [d["V"][d["vo"][i]:d["vo"][i + 1]] for i in range(n)]
    if "A" in d:
        d["attr"] = [d["A"][d["vo"][i]:d["vo"][i + 1]] for i in range(n)]
    d["tris"] = [d["T"][d["to"][i]:d["to"][i + 1]] for i in range(n)]
    return d


def simulate_dough(cfg, li, pct, path, log=print):
    """bb/mpm.py: the gold is remeshed every frame (render/tris are per-frame lists)"""
    from bb.meshgen import icosphere
    from bb.mpm import Dough
    p, tm, fps = dough_cfg(cfg), cfg["timing"], cfg["render"]["fps"]
    stage, obj = make(cfg)
    t0 = time.time()
    mu, sy, visc, coh = dough_params(cfg, pct)
    layers = hasattr(stage, "plates")      # several slabs, one above the other
    if layers:
        from bb.layers import LayerDough as Dough
    b = Dough(obj.R, p.get("dx", 0.026), mu, sy, visc=visc, coh=coh if coh > 0.01 else 0.0,
              plug=p.get("plug", 200.0) if coh > 0.01 else 0.0)
    b.place(stage.top + obj.R + tm["drop_height"], -tm["drop_speed"])
    if layers:
        b.set_floors([q.d2 for q in stage.plates], [q.zc for q in stage.plates], stage.T)
    else:
        b.set_slab(getattr(stage, "solve_d2", stage.d2), stage.zc, stage.T)
    gone = stage.bottom - 1.6 if layers else -1.6
    Vb, Tb = icosphere(6)
    Vb = (Vb * obj.R).astype(np.float32)
    n = int(round((tm["lead"] + tm["step"]) * fps))
    Vs, Ts, As, imp, zmax = [], [], [], [], []
    clean, snaps, above = pct >= p.get("extrude_from", 101), [], []
    for f in range(n):
        if clean:
            snaps.append((b.x.copy(), b.v.copy(), b.hit) if f == 0 or above[-1] > 0.75 else None)
            above.append(float((b.x[:, 2] > stage.top).mean()))
        if b.hit:
            V, T = b.skin(p.get("cell", 0.0125), p.get("blur", 1.6))
            As.append(np.concatenate(b.attrs(V), 1).astype(np.float16))
        else:                                   # still falling: a perfect sphere
            V, T = Vb + np.array([0, 0, b.x[:, 2].mean()], np.float32), Tb
            As.append(np.concatenate([Vb, np.tile(b.v.mean(0), (len(Vb), 1))], 1).astype(np.float16))
        Vs.append(V)
        Ts.append(T.astype(np.int32))
        zmax.append(float(np.percentile(b.x[:, 2], 99.9)))
        if zmax[-1] < gone:
            break
        imp.append(b.frame(fps, p.get("friction", 0.0)))
    if clean:
        Vs, Ts, As, zmax = extrude_frames(b, stage, obj, p, fps, n, snaps, above, Vs, Ts, As, zmax)
        imp = (imp + [0.0] * n)[:len(Vs) - 1]
    blows = {}
    if layers:                              # one row per floor; the edit uses the first blow on each
        F = np.array(imp + [np.zeros(len(stage.plates))])
        blows, imp = dict(floors=F), list(F.sum(1)[:-1])
    out = dict(pack_meshes(Vs, Ts, As), **blows, impacts=np.array(imp + [0.0]), zmax=np.array(zmax),
               nodes=np.array(len(b.x)), size=np.array(obj.size))
    np.savez(path, **out)
    log(f"  {pct:3d}% Soft: mu={mu:.0f} sy={sy:.0f} visc={visc:.0f} coh={coh:.1f}, {len(b.x)} particles, "
        f"{len(Vs)} frames in {time.time() - t0:.0f}s")
    return unpack_meshes(out)


def extrude_frames(b, stage, obj, p, fps, n, snaps, above, Vs, Ts, As, zmax):
    """replace the skins from the moment the gold enters the hole (bb/extrude.py)"""
    from bb.extrude import Extrusion
    above = above + [above[-1]] * (n - len(above))
    E = Extrusion(stage.d2, stage.top, obj.R, above, fps, p.get("cell", 0.0125), settle=p.get("settle", 0.0))
    k1 = int(np.argmax(E.w > 0))
    Vs, Ts, As, zmax = Vs[:k1], Ts[:k1], As[:k1], zmax[:k1]
    for k in range(k1, n):
        w = E.w[k]
        if w < 1:
            b.x, b.v = snaps[k][:2]
        # solved with other holes than the drawn ones: only what is still on the slab is used
        wt = b.w * (b.x[:, 2] > stage.top - 0.01) if getattr(stage, "solver", None) else b.w
        V, T = E.skin(k, b.x, b.pv, p.get("blur", 1.6), wt)
        a = b.attrs(V) if w < 1 else (None, None)
        As.append(np.concatenate(E.attrs(k, V, *a), 1).astype(np.float16))
        Vs.append(V); Ts.append(T)
        zmax.append(float(V[:, 2].max()))
        if zmax[-1] < -1.6:
            break
    return Vs, Ts, As, zmax


def simulate_level(cfg, li, pct, work, log=print):
    cfg = level_cfg(cfg, li)
    path = os.path.join(work, f"sim_{li:02d}_{pct:03d}_{sim_key(cfg, pct)}.npz" if cfg.get("level_overrides")
                        else f"sim_{pct:03d}_{sim_key(cfg, pct)}.npz")
    if os.path.exists(path):
        d = dict(np.load(path))
        return unpack_meshes(d) if "vo" in d else d
    if dough_cfg(cfg):
        return simulate_dough(cfg, li, pct, path, log)
    tm = cfg["timing"]
    fps = cfg["render"]["fps"]
    stage, obj = make(cfg)
    world = stage.world()
    sv, st, rv, rt, cv = obj.meshes()
    rng = np.random.default_rng(cfg["seed"] * 1000 + li)
    jitter = cfg.get("jitter", {"yaw": 6.0, "tilt": 3.0, "xy": 0.03})
    R = rot(math.radians(rng.uniform(-1, 1) * jitter["yaw"]), math.radians(rng.uniform(-1, 1) * jitter["tilt"]))
    off = rng.uniform(-1, 1, 2) * jitter["xy"]
    sv, rv, cv = sv @ R.T, rv @ R.T, cv @ R.T
    zmin = sv[:, 2].min()
    pos = (off[0], off[1], stage.top - zmin + tm["drop_height"])
    # cage spacing: ~cage_cells across the object, and at least 7 cells
    # across its thinnest part (so a bar can bend smoothly)
    h = min(obj.size / tm["cage_cells"], obj.thickness / 7.0)
    inside = (lambda P, R=R: obj.inside(P @ R))
    s_eff = pct / 100.0 * float(cfg.get("softness_scale", 1.0))
    body = PlasticBody(sv, st, inside, h, s_eff, render_verts=rv, contact_verts=cv,
                       position=pos, velocity=(0, 0, -tm["drop_speed"]))
    # obstacles the object can pass through: very soft levels keep flowing
    # for `flow_extra` s (x softness^flow_power) before the material sets
    ph = cfg.get("physics", {})
    if ph.get("flow_extra"):
        body.p["settle_delay"] += ph["flow_extra"] * s_eff ** ph.get("flow_power", 2.0)
    if ph.get("friction_scale"):
        body.p["friction"] *= ph["friction_scale"]
    if ph.get("visc"):
        body.p["visc"] = ph["visc"] * s_eff
    jl = ph.get("jelly")
    if jl:
        # soft jelly: springs back towards a rounded dome (little plastic flow),
        # never sags flat (stiffness floor) and wobbles longer before it sets
        q = body.p
        q["flow"] *= 1.0 - jl.get("memory", 0.6) * s_eff
        q["yield_"] = max(q["yield_"], jl.get("yield_min", 0.0) * s_eff)
        if jl.get("alpha_end"):
            from bb.plastic import _lerp_log
            q["alpha"] = _lerp_log(0.9, jl["alpha_end"], s_eff ** 2.0)
        q["alpha"] = max(q["alpha"], jl.get("alpha_min", 0.0))
        q["damping"] *= 1.0 - jl.get("less_damping", 0.5) * s_eff
        q["settle_delay"] += jl.get("wobble", 0.4) * s_eff ** 1.2
        q["settle_time"] += jl.get("wobble", 0.4) * 0.6 * s_eff
        q["sleep_after"] = int(q["sleep_after"] * (1 + 4 * s_eff))
        if jl.get("never_set"):
            # pure jelly: never adopts its squeezed shape, so after passing a
            # hole it springs back round instead of staying a tube
            q["settle_delay"] += 99.0
    if ph.get("min_damping"):
        # thick paste: more internal viscosity, no wrinkling while it flows
        body.p["damping"] = max(body.p["damping"], ph["min_damping"])
    sub = tm["substeps"]
    dt = 1.0 / fps / sub
    n = int(round((tm["lead"] + max([tm["step"]] + list(tm.get("steps") or []))) * fps))
    R_frames, S_frames, imp, vol = [], [], [], []
    reformed = False
    t0 = time.time()
    for f in range(n):
        R_frames.append(body.render_surface().astype(np.float32))
        S_frames.append(body.surface().astype(np.float32))
        vol.append(body.surface_volume())
        body.impact = 0.0
        for k in range(sub):
            body.step(dt, world, (f * sub + k) * dt, iters=tm["iters"] + int(round(2 * pct / 100)),
                      gravity=-9.81 * float(cfg.get("physics", {}).get("gravity_scale", 1.0)))
            if ph.get("straight"):
                # falls straight down: no sideways drift of the body as a whole
                body.v[:, :2] -= body.v[:, :2].mean(0)
                body.x[:, :2] -= body.x[:, :2].mean(0) - off
        imp.append(body.impact)
        if ph.get("reform") and not reformed and hasattr(stage, "zc") and \
                body.surface()[:, 2].mean() < stage.zc - stage.T / 2 + ph.get("reform_at", -0.5):
            # mostly through the hole: the jelly springs back to its round shape (pops
            # out of the hole) and falls
            reformed = True
            body.rest_now = body.rest0.copy()
            body.Q = body._cluster_offsets(body.rest_now)
            body._update_aqq()
            body.frozen = False
            body.t_hit = None
            body.p["flow"] = 0.0
            body.p["alpha"] = max(body.p["alpha"], ph["reform"])
    out = dict(render=np.stack(R_frames), surf=np.stack(S_frames), impacts=np.array(imp),
               volume=np.array(vol) / body.V0, tris=rt, stris=st, nodes=np.array(body.n),
               size=np.array(obj.size))
    np.savez_compressed(path, **out)
    log(f"  {pct:3d}% Soft: {body.n} cage nodes, {n} frames in {time.time() - t0:.0f}s")
    return out


def timeline(cfg):
    """List of (level index, sim frame) per video frame. The first level
    starts `lead` seconds into its fall; those skipped frames are played at
    the very end so the video loops seamlessly."""
    fps = cfg["render"]["fps"]
    lead = int(round(cfg["timing"]["lead"] * fps))
    steps = cfg["timing"].get("steps") or [cfg["timing"]["step"]] * len(cfg["levels"])
    tl = []
    for li in range(len(cfg["levels"])):
        # per-level duration: stuck levels cut fast, squeezing ones get time to drop out
        tl += [(li, lead + k) for k in range(int(round(steps[li] * fps)))]
    tl += [(0, k) for k in range(lead)]
    return tl


# ====================================================================== checks
def settle_metrics(sim, fps):
    """Frames from first impact until motion < 1% of size/frame for good,
    and number of oscillations (sign changes of the vertical centroid
    velocity after the impact)."""
    S = sim["surf"]
    size = float(sim["size"])
    disp = np.abs(np.diff(S, axis=0)).max(axis=(1, 2)) / size
    hit = np.nonzero(sim["impacts"] > 0.3)[0]
    if len(hit) == 0:
        return None
    h0 = int(hit[0])
    still = None
    for i in range(h0, len(disp)):
        if disp[i:].max() < 0.01:
            still = i
            break
    cz = S[:, :, 2].mean(1)
    vz = np.diff(cz)[h0:]
    vz = vz[np.abs(vz) > 0.002 * size]
    sg = np.sign(vz)
    osc = int(((sg[:-1] < 0) & (sg[1:] > 0)).sum()) if len(vz) > 1 else 0   # upward rebounds
    return {"impact_frame": h0, "frames_to_rest": None if still is None else still - h0,
            "oscillations": osc, "max_volume_change": float(np.abs(sim["volume"] - 1).max())}


def sim_report(cfg, sims):
    fps = cfg["render"]["fps"]
    rows = []
    for pct, s in zip(cfg["levels"], sims):
        if "zmax" in s:
            z = s["zmax"]
            hit = np.nonzero(s["impacts"] > 0.8)[0]
            out = np.nonzero(z < 0.85)[0]
            rows.append({"pct": pct, "nodes": int(s["nodes"]), "impact_frame": int(hit[0]) if len(hit) else None,
                         "clear_frame": int(out[0]) if len(out) else None})
            continue
        m = settle_metrics(s, fps) or {}
        m["pct"] = pct
        m["nodes"] = int(s["nodes"])
        m["final_height_ratio"] = float(np.ptp(s["surf"][-1][:, 2]) / np.ptp(s["surf"][0][:, 2]))
        rows.append(m)
    return rows


# ====================================================================== render
def render(cfg, sims, work, frames_sel=None, still=None, log=print):
    import bpy
    from bb import goldlib as G
    stage, obj = make(cfg)
    studio = G.Studio(cfg)
    conc = G.concrete_hq(cfg["concrete_hq"]) if cfg.get("concrete_hq") is not None \
        else G.concrete(cfg["concrete"])
    mats = {"gold": G.gold(cfg["gold"]), "concrete": conc,
            "trim": G.trim(cfg["gold"])}
    for i, c in enumerate(cfg["stage"].get("floors", ())):       # each floor in its own colour
        if c.get("tint"):
            mats[f"concrete{i}"] = G.concrete_hq(dict(cfg["concrete_hq"], tint=c["tint"]))
    before_stage = set(bpy.data.objects)
    if cfg.get("level_overrides"):
        # one stage per level; only the current level's stage is rendered
        stages, groups, worlds = [], [], []
        for li in range(len(cfg["levels"])):
            before = set(bpy.data.objects)
            st_li, _ = make(level_cfg(cfg, li))
            st_li.build(G, mats)
            stages.append(st_li)
            groups.append([o for o in bpy.data.objects if o not in before])
            worlds.append(st_li.world())
        stage = stages[0]
    else:
        stage.build(G, mats)
        groups = None
    slab_objs = [(o, o.location.z) for o in bpy.data.objects if o not in before_stage and o.parent is None]
    s0 = sims[0]
    dough = "zmax" in s0       # remeshed every frame
    tris = s0["tris"][0] if dough else s0["tris"]
    nv = len(s0["render"][0])
    me = bpy.data.meshes.new("GoldPiece")
    me.from_pydata([(0, 0, 0)] * nv, [], [tuple(map(int, t)) for t in tris])
    me.shade_smooth()
    me.materials.append(mats["gold"])
    ob = bpy.data.objects.new("GoldPiece", me)
    bpy.context.scene.collection.objects.link(ob)
    sub = ob.modifiers.new("sub", "SUBSURF")
    sub.levels = 0
    sub.render_levels = 0 if dough else 1
    scene = bpy.context.scene
    tl = timeline(cfg)

    has_vel = dough and "attr" in s0      # blur from per-vertex velocities, object stays put
    snow = Snow(G, cfg["snow"], len(tl), cfg["render"]["fps"]) if cfg.get("snow") else None
    burst = Burst(G, cfg["burst"], cfg["render"]["fps"], mats["gold"]) if cfg.get("burst") else None
    cam0, tgt0 = np.array(cfg["camera"]["location"], float), np.array(cfg["camera"]["target"], float)
    drift = float(cfg["camera"].get("drift", 0.0))

    def pose(f):
        """slab spring, snow and the slow camera orbit of video frame f"""
        li, k = tl[f]
        if snow:
            snow.update(f)
        if burst:
            burst.update(li, k)
        if cfg["timing"].get("dip"):
            d = slab_dip(cfg, sims[li], cfg["levels"][li], k)
            for o, z in slab_objs:
                o.location.z = z + d
            for i, fl in enumerate(getattr(stage, "floor_objs", ())):
                d = slab_dip(cfg, sims[li], cfg["levels"][li], k, i)
                for o, z in fl:
                    o.location.z = z + d
        if drift:
            a = math.radians(drift) * math.sin(2 * math.pi * f / len(tl))
            r = cam0 - tgt0
            r = np.array([r[0] * math.cos(a) - r[1] * math.sin(a), r[0] * math.sin(a) + r[1] * math.cos(a), r[2]])
            import mathutils
            studio.cam.location = tgt0 + r
            studio.cam.rotation_euler = mathutils.Vector(-r).to_track_quat("-Z", "Y").to_euler()

    def centroid(li, k):
        if has_vel:
            return np.zeros(3)
        return sims[li]["render"][min(k, len(sims[li]["render"]) - 1)].mean(0)

    # object location keyframes -> Cycles motion blur on the fall
    fps = cfg["render"]["fps"]
    rotor = getattr(stage, "rotor", None)
    for f, (li, k) in enumerate(tl):
        ob.location = tuple(map(float, centroid(li, k)))
        ob.keyframe_insert("location", frame=f)
        if rotor is not None:
            # spinning blades: keyframed so Cycles blurs them, angle = sim time
            stage.update(k / fps)
            rotor.keyframe_insert("rotation_euler", index=2, frame=f)
    # no blur across cuts: hold the location around each cut
    for o in [ob] + ([rotor] if rotor is not None else []):
        if not (o.animation_data and o.animation_data.action):
            continue
        for fc in _fcurves(o.animation_data.action):
            for kp in fc.keyframe_points:
                kp.interpolation = "CONSTANT" if _is_cut(tl, int(kp.co[0])) else "LINEAR"

    if groups is None:
        worlds = [stage.world()] * len(cfg["levels"])

    def show_level(li):
        if groups is None:
            return
        for gi, g in enumerate(groups):
            for o in g:
                o.hide_render = o.hide_viewport = gi != li
    smoother = None if dough else SurfaceCleanup(tris, nv)

    def set_mesh(li, k):
        show_level(li)
        if dough:
            late = k - (len(sims[li]["render"]) - 1)
            k = min(k, len(sims[li]["render"]) - 1)
            X, T = sims[li]["render"][k].astype(np.float64), sims[li]["tris"][k]
            fall = 0.0                   # the simulation stops once the gold is out: it goes on falling
            if late > 0 and sims[li]["zmax"][-1] < 0:
                fall = 9.81 * late / fps
                v0 = float(sims[li]["attr"][k][:, 5].astype(np.float32).mean()) if has_vel else -6.0
                X[:, 2] += v0 * late / fps - 0.5 * 9.81 * (late / fps) ** 2
            if len(T) != len(sims[li]["tris"][0]):
                X = SurfaceCleanup(T, len(X))(X, worlds[li], int(cfg["render"].get("cleanup", 14)), k / fps)
            me.clear_geometry()
            me.vertices.add(len(X))
            X = X - centroid(li, k)
            if "floors" not in sims[li]:
                X[:, 2] += slab_dip(cfg, sims[li], cfg["levels"][li], k)
            else:                        # gold resting on a floor dips with it, fading out below
                for i, q in enumerate(stage.plates):
                    w = np.clip(1 - np.abs(X[:, 2] - q.zc - 0.3) / 0.6, 0, 1)
                    X[:, 2] += w * slab_dip(cfg, sims[li], cfg["levels"][li], k, i)
            me.vertices.foreach_set("co", X.astype(np.float32).ravel())
            if has_vel:
                A = sims[li]["attr"][k].astype(np.float32)
                A[:, 5] -= fall
                for nm, v in (("rest", A[:, :3]), ("velocity", A[:, 3:])):
                    at = me.attributes.get(nm) or me.attributes.new(nm, "FLOAT_VECTOR", "POINT")
                    at.data.foreach_set("vector", v.ravel())
            me.loops.add(3 * len(T))
            me.loops.foreach_set("vertex_index", T.astype(np.int32).ravel())
            me.polygons.add(len(T))
            me.polygons.foreach_set("loop_start", np.arange(0, 3 * len(T), 3, dtype=np.int32))
            me.update(calc_edges=True)
            me.validate()
            me.shade_smooth()
            return
        X = sims[li]["render"][k].astype(np.float64)
        X = smoother(X, worlds[li], int(cfg["render"].get("cleanup", 10) + 34 * (pct_eff(cfg, li) / 100) ** 1.5), k / fps)
        X = X - X.mean(0)
        me.vertices.foreach_set("co", X.ravel())
        me.update()

    os.makedirs(os.path.join(work, "frames"), exist_ok=True)
    if still is not None:
        li, k = still
        f = next((i for i, x in enumerate(tl) if x == (li, k)), 0)
        scene.frame_set(f)
        pose(f)
        set_mesh(li, k)
        scene.render.use_motion_blur = bool(cfg["render"]["motion_blur"]) and (has_vel or not (
            _is_cut(tl, f) or (f > 0 and _is_cut(tl, f - 1))))
        out = os.path.join(work, f"still_{li}_{k}.png")
        scene.render.filepath = out
        t0 = time.time()
        bpy.ops.render.render(write_still=True)
        log(f"still -> {out} ({time.time() - t0:.0f}s)")
        return out
    sel = range(len(tl)) if frames_sel is None else frames_sel
    for f in sel:
        out = os.path.join(work, "frames", f"{f:04d}.png")
        if os.path.exists(out):
            continue
        li, k = tl[f]
        scene.frame_set(f)
        pose(f)
        set_mesh(li, k)
        # no motion blur on the frames touching a cut (it would smear the
        # object between two unrelated positions)
        scene.render.use_motion_blur = bool(cfg["render"]["motion_blur"]) and (has_vel or not (
            _is_cut(tl, f) or (f > 0 and _is_cut(tl, f - 1))))
        scene.render.filepath = out
        t0 = time.time()
        bpy.ops.render.render(write_still=True)
        log(f"frame {f + 1}/{len(tl)} ({time.time() - t0:.1f}s)")
    return None


class SurfaceCleanup:
    """Render-time skin cleanup (the "Corrective Smooth" step): Taubin
    smoothing alternated with projection out of the obstacles, so the
    contact line stays crisp and lattice-scale ripples disappear while the
    volume and the overall shape are kept."""

    def __init__(self, tris, n):
        e = np.concatenate([tris[:, [0, 1]], tris[:, [1, 2]], tris[:, [2, 0]]])
        e = np.unique(np.sort(e, 1), axis=0)
        self.e, self.n = e, n
        self.deg = np.bincount(e.ravel(), minlength=n).astype(float)

    def lap(self, X):
        a, b = self.e[:, 0], self.e[:, 1]
        S = np.zeros_like(X)
        for d in range(3):
            S[:, d] = np.bincount(a, X[b, d], self.n) + np.bincount(b, X[a, d], self.n)
        return S / self.deg[:, None] - X

    def __call__(self, X, world, iters, t=0.0):
        X = X.copy()
        for i in range(iters):
            X += 0.5 * self.lap(X)
            X -= 0.53 * self.lap(X)
            d = world.sdf(X, t)
            m = d < 0.004
            if m.any():
                dd, nn = world.sdf_grad(X[m], t)
                X[m] += (0.004 - dd)[:, None] * nn
        return X


def first_blow(imp):
    """frame of the first contact with one floor, or None"""
    h = np.nonzero(imp > 0.05)[0]
    return int(h[0]) if len(h) else None


def slab_dip(cfg, sim, pct, k, floor=None):
    """floating slab: sinks on the blow and springs back (metres; harder gold hits harder)"""
    amp = float(cfg["timing"].get("dip", 0.0))
    if not amp:
        return 0.0
    h = float(np.argmax(sim["impacts"] > 0.3)) if floor is None else first_blow(sim["floors"][:, floor])
    if h is None:
        return 0.0
    t = (k - h) / cfg["render"]["fps"]
    if t <= 0:
        return 0.0
    return -amp * (1.15 - 0.6 * pct / 100) * math.exp(-t / 0.17) * math.sin(2 * math.pi * 2.9 * t)


class Snow:
    """falling flakes as one mesh with a velocity attribute (real motion blur and depth of
    field); every flake falls a whole number of times during the video, so it loops"""

    def __init__(self, G, p, n_frames, fps):
        import bpy
        from bb.meshgen import icosphere
        rng = np.random.default_rng(int(p.get("seed", 3)))
        n = int(p.get("count", 420))
        self.N, self.fps = n_frames, fps
        self.H, self.z0 = float(p.get("height", 7.0)), float(p.get("bottom", -2.9))
        x0, x1, y0, y1 = p.get("box", [-2.6, 2.6, -2.2, 5.5])
        self.xy = np.stack([rng.uniform(x0, x1, n), rng.uniform(y0, y1, n)], 1)
        r = np.hypot(self.xy[:, 0], self.xy[:, 1])
        far = r < float(p.get("clear", 1.15))        # nothing falls through the slab
        self.xy[far] *= (float(p.get("clear", 1.15)) / np.maximum(r[far], 0.05))[:, None] * rng.uniform(1, 1.4, (far.sum(), 1))
        self.ph = rng.uniform(0, 1, n)
        T = n_frames / fps
        v = rng.uniform(*p.get("speed", [0.55, 1.2]), n)
        self.turns = np.where(v < 0, -1, 1) * np.maximum(1, np.round(np.abs(v) * T / self.H))   # speed < 0: bubbles rise
        self.sw, self.sa, self.sp = rng.integers(1, 5, n), rng.uniform(0.02, 0.12, n), rng.uniform(0, 6.28, n)
        rad = rng.uniform(*p.get("radius", [0.004, 0.013]), n)
        V, F = icosphere(2)
        self.k = len(V)
        self.off = (V[None] * rad[:, None, None] * rng.uniform(0.93, 1.07, (n, self.k, 1))).reshape(-1, 3)
        F = (F[None] + (np.arange(n) * self.k)[:, None, None]).reshape(-1, 3)
        m = bpy.data.materials.new("Snow")
        t = G._NT(m)
        o = t.n("ShaderNodeOutputMaterial", 300, 0)
        e = t.n("ShaderNodeEmission", 0, 0, Strength=float(p.get("strength", 1.1)))
        e.inputs["Color"].default_value = (*G.srgb(p.get("color", "#EEF4FF")), 1)
        t.l(e.outputs[0], o.inputs["Surface"])
        self.ob = G.mesh_object("Snow", self.off, F, m)
        cols = p.get("colors")                       # confetti: one material per colour
        if cols:
            for c in cols:
                mc = m.copy()
                next(x for x in mc.node_tree.nodes if x.type == "EMISSION").inputs["Color"].default_value = (*G.srgb(c), 1)
                self.ob.data.materials.append(mc)
            self.ob.data.polygons.foreach_set("material_index", np.repeat(rng.integers(1, len(cols) + 1, n), len(F) // n).astype(np.int32))
        self.ob.visible_glossy = bool(p.get("reflect", False))
        self.ob.visible_diffuse = self.ob.visible_shadow = False
        self.vel = self.ob.data.attributes.new("velocity", "FLOAT_VECTOR", "POINT")

    def pos(self, f):
        u = f / self.N
        z = self.z0 + self.H * ((self.ph - self.turns * u) % 1.0)
        a = 2 * math.pi * self.sw * u + self.sp
        return np.stack([self.xy[:, 0] + self.sa * np.sin(a), self.xy[:, 1] + self.sa * np.cos(a), z], 1)

    def update(self, f):
        P, Q = self.pos(f), self.pos(f + 0.01)
        v = (Q - P) * 100 * self.fps
        v[:, 2] = -self.turns * self.H / (self.N / self.fps)
        self.ob.data.vertices.foreach_set("co", (np.repeat(P, self.k, 0) + self.off).astype(np.float32).ravel())
        self.vel.data.foreach_set("vector", np.repeat(v, self.k, 0).astype(np.float32).ravel())
        self.ob.data.update()


class Burst:
    """fireworks of the finale: sparks that fly out, slow down, sink and burn out within
    `life` seconds, inside one level (so the video still loops)"""

    def __init__(self, G, p, fps, gold=None):
        import bpy
        from bb.meshgen import icosphere
        rng = np.random.default_rng(int(p.get("seed", 5)))
        self.level, self.fps, self.life = int(p["level"]), fps, float(p.get("life", 0.7))
        n, B = int(p.get("count", 150)), p["bursts"]            # [sim frame, x, y, z] each
        d = rng.standard_normal((len(B) * n, 3))
        d /= np.linalg.norm(d, axis=1)[:, None]
        self.v0 = d * float(p.get("speed", 3.2)) * rng.uniform(0.55, 1.0, (len(d), 1))
        self.t0 = np.repeat([b[0] / fps for b in B], n)
        self.c = np.repeat(np.array([b[1:] for b in B], float), n, 0)
        self.li = self.life * rng.uniform(0.7, 1.0, len(d))
        V, F = icosphere(2 if p.get("beads") else 1)
        self.k = len(V)
        self.off = V[None] * rng.uniform(*p.get("radius", [0.006, 0.012]), (len(d), 1, 1))
        F = (F[None] + (np.arange(len(d)) * self.k)[:, None, None]).reshape(-1, 3)
        self.ob = G.mesh_object("Burst", self.off.reshape(-1, 3), F, None)
        cols = p.get("colors", ["#FFD27A"])
        if p.get("beads"):                               # little balls of the same gold
            cols = ["gold"]
            self.ob.data.materials.append(gold)
        for c in cols if not p.get("beads") else []:
            m = bpy.data.materials.new("Spark")
            t = G._NT(m)
            o = t.n("ShaderNodeOutputMaterial", 300, 0)
            e = t.n("ShaderNodeEmission", 0, 0, Strength=float(p.get("strength", 6.0)))
            e.inputs["Color"].default_value = (*G.srgb(c), 1)
            t.l(e.outputs[0], o.inputs["Surface"])
            self.ob.data.materials.append(m)
        ci = np.repeat(np.arange(len(B)) % len(cols), n * (len(F) // len(d)))
        self.ob.data.polygons.foreach_set("material_index", ci.astype(np.int32))
        self.ob.visible_diffuse = self.ob.visible_shadow = False
        self.vel = self.ob.data.attributes.new("velocity", "FLOAT_VECTOR", "POINT")

    def update(self, li, k):
        t = k / self.fps - self.t0
        on = (li == self.level) & (t >= 0) & (t < self.li)
        self.ob.hide_render = not on.any()
        if not on.any():
            return
        t = np.clip(t, 0, None)[:, None]
        q = 4.5                                                    # air drag
        P = self.c + self.v0 * (1 - np.exp(-q * t)) / q - [0, 0, 1.0] * t * t
        v = self.v0 * np.exp(-q * t) - [0, 0, 2.0] * t
        s = np.where(on, np.clip(1 - (t[:, 0] / self.li), 0, 1) ** 0.6, 0.0)[:, None, None]
        self.ob.data.vertices.foreach_set("co", (P[:, None] + self.off * s).astype(np.float32).ravel())
        self.vel.data.foreach_set("vector", np.repeat(v, self.k, 0).astype(np.float32).ravel())
        self.ob.data.update()


def _fcurves(action):
    try:
        return list(action.fcurves)
    except AttributeError:  # layered actions (Blender 4.4+)
        out = []
        for layer in action.layers:
            for strip in layer.strips:
                for bag in strip.channelbags:
                    out += list(bag.fcurves)
        return out


def _is_cut(tl, f):
    return f + 1 < len(tl) and (tl[f + 1][0] != tl[f][0] or tl[f + 1][1] != tl[f][1] + 1)


# ====================================================================== post
def labels_for(cfg, tl):
    t = cfg["text"]
    ll = t.get("level_labels")
    return [(ll[li] if ll else t["label"].format(pct=cfg["levels"][li]), t["question"] if li == 0 else "")
            for li, k in tl]


class Overlay:
    def __init__(self, cfg, W, H):
        from PIL import ImageFont
        from bb.post import find_font
        t = cfg["text"]
        self.t, self.W, self.H = t, W, H
        path = find_font(t["font"])
        self.f1 = ImageFont.truetype(path, int(t["label_size"] * H))
        self.f2 = ImageFont.truetype(path, int(t["question_size"] * H))
        self.cache = {}

    def _text(self, lay, text, font, ycen, fill=(255, 255, 255, 255)):
        from PIL import Image, ImageDraw, ImageFilter
        W, H = self.W, self.H
        d = ImageDraw.Draw(lay)
        while True:  # shrink until the line fits inside the safe width
            px = font.size
            stroke = max(2, int(0.11 * px))
            bb = d.textbbox((0, 0), text, font=font, stroke_width=stroke)
            if bb[2] - bb[0] <= 0.74 * W or px <= 12:
                break
            font = font.font_variant(size=int(px * 0.93))
        x = (W - (bb[2] - bb[0])) / 2 - bb[0]
        y = ycen * H - (bb[3] - bb[1]) / 2 - bb[1]
        sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(sh).text((x, y + px * 0.06), text, font=font, fill=(25, 12, 18, 140),
                                stroke_width=stroke, stroke_fill=(25, 12, 18, 140))
        lay.alpha_composite(sh.filter(ImageFilter.GaussianBlur(px * 0.06)))
        d.text((x, y), text, font=font, fill=fill, stroke_width=stroke, stroke_fill=(40, 30, 34, 255))
        return (x + bb[0], y + bb[1], x + bb[2], y + bb[3])

    def layer(self, label, question):
        from PIL import Image
        key = (label, question)
        if key not in self.cache:
            lay = Image.new("RGBA", (self.W, self.H), (0, 0, 0, 0))
            boxes = [self._text(lay, label, self.f1, self.t["label_y"])]
            if question:
                boxes.append(self._text(lay, question, self.f2, self.t["question_y"], (255, 236, 170, 255)))
            self.cache[key] = (lay, boxes)
        return self.cache[key]


def synth_audio(cfg, sims, tl, path, sr=44100):
    import wave
    fps = cfg["render"]["fps"]
    n = int(len(tl) / fps * sr) + sr // 4
    out = np.zeros(n)
    rng = np.random.default_rng(5)
    for f, (li, k) in enumerate(tl):
        amp = float(sims[li]["impacts"][min(k, len(sims[li]["impacts"]) - 1)])
        if "zmax" in sims[li]:      # dough: one splat, at the first contact
            first = int(np.argmax(sims[li]["impacts"] > 0.3))
            amp = 3.8 if k == first else 0.0
            if "floors" in sims[li]:     # one splat per floor reached
                amp = 3.8 if k in [first_blow(r) for r in sims[li]["floors"].T] else 0.0
        if amp < 0.8:
            continue
        s = pct_eff(cfg, li) / 100
        a = min(1.0, amp / 5.0)
        t = np.arange(int(0.45 * sr)) / sr
        hard = sum(np.sin(2 * np.pi * fr * t) * np.exp(-t * dc) * w
                   for fr, dc, w in ((1650, 16, 0.5), (2900, 24, 0.3), (5100, 38, 0.15)))
        hard += np.sin(2 * np.pi * 95 * t) * np.exp(-t * 28) * 0.8
        noise = np.convolve(rng.standard_normal(len(t)), np.ones(90) / 90, "same")
        squish = noise * np.exp(-t * 11) * 7 + np.sin(2 * np.pi * (120 - 60 * t) * t) * np.exp(-t * 10) * 0.9
        sig = (1 - s) * hard + s * squish
        i = int(f / fps * sr)
        j = min(n, i + len(sig))
        out[i:j] += sig[:j - i] * a
    # soft tick on every cut
    for f in range(1, len(tl)):
        if tl[f][0] != tl[f - 1][0]:
            t = np.arange(int(0.05 * sr)) / sr
            i = int(f / fps * sr)
            out[i:i + len(t)] += np.sin(2 * np.pi * 1100 * t) * np.exp(-t * 80) * 0.12
    out = np.tanh(out / (np.abs(out).max() or 1) * 1.4) / np.tanh(1.4) * 0.85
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


def encode(cfg, sims, work, out_path):
    from PIL import Image
    W, H = cfg["render"]["resolution"]
    fps = cfg["render"]["fps"]
    tl = timeline(cfg)
    ov = Overlay(cfg, W, H)
    labs = labels_for(cfg, tl)
    audio = None
    if cfg["audio"]:
        audio = os.path.join(work, "sfx.wav")
        synth_audio(cfg, sims, tl, audio)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    cmd = ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
           "-r", str(fps), "-i", "-"]
    if audio:
        cmd += ["-i", audio]
    cmd += ["-c:v", "libx264", "-preset", "slow", "-crf", "17", "-pix_fmt", "yuv420p",
            "-profile:v", "high", "-movflags", "+faststart"]
    if audio:
        cmd += ["-c:a", "aac", "-b:a", "192k", "-shortest"]
    cmd.append(out_path)
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    boxes_all = []
    for f in range(len(tl)):
        im = Image.open(os.path.join(work, "frames", f"{f:04d}.png")).convert("RGB")
        if im.size != (W, H):
            im = im.resize((W, H), Image.LANCZOS)
        lay, boxes = ov.layer(*labs[f])
        age = next((j for j in range(6) if f - j > 0 and tl[f - j][0] != tl[f - j - 1][0]), None)
        if cfg["text"].get("pop") and age is not None and tl[f][0] > 0:
            # the new % lands with a small bounce
            z = (0.80, 1.07, 1.10, 1.05, 1.02, 0.995)[age]
            cy = cfg["text"]["label_y"] * H
            lay = lay.transform((W, H), Image.AFFINE, (1 / z, 0, W / 2 * (1 - 1 / z), 0, 1 / z, cy * (1 - 1 / z)),
                                resample=Image.BICUBIC)
        im = im.convert("RGBA")
        im.alpha_composite(lay)
        boxes_all.append(boxes)
        proc.stdin.write(im.convert("RGB").tobytes())
    proc.stdin.close()
    if proc.wait():
        raise RuntimeError("ffmpeg failed")
    return boxes_all


# ====================================================================== checks on the video
def video_checks(cfg, out_path, boxes, review_dir):
    from PIL import Image
    W, H = cfg["render"]["resolution"]
    fps = cfg["render"]["fps"]
    pr = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                         "stream=codec_name,width,height,r_frame_rate,nb_frames:format=duration",
                         "-of", "json", out_path], capture_output=True, text=True)
    info = json.loads(pr.stdout)
    st = info["streams"][0]
    dur = float(info["format"]["duration"])
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", out_path, "-f", "rawvideo", "-pix_fmt", "rgb24",
                          "-s", "270x480", "-"], capture_output=True).stdout
    fr = np.frombuffer(raw, np.uint8).reshape(-1, 480, 270, 3).astype(np.float32)
    hook = float(np.abs(fr[5] - fr[0]).mean())
    loop_mae = float(np.abs(fr[-1] - fr[0]).mean())
    typical = float(np.mean([np.abs(fr[i + 1] - fr[i]).mean() for i in range(len(fr) - 1)]))
    sim = 1.0 - loop_mae / 255.0
    # safe zone: text boxes must avoid the bottom 15% and the right 12%
    safe = all(b[3] < 0.85 * H and b[2] < 0.88 * W and b[0] > 0.04 * W for bx in boxes for b in bx)
    os.makedirs(review_dir, exist_ok=True)
    n = len(fr)
    for tag, f in (("f000_inicio", 0), ("f030_1s", fps), (f"f{n - 1:03d}_final", n - 1)):
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", out_path, "-vf", f"select=eq(n\\,{f})",
                        "-frames:v", "1", os.path.join(review_dir, f"{tag}.png")])
    return {"codec": st["codec_name"], "width": st["width"], "height": st["height"],
            "fps": st["r_frame_rate"], "duration_s": round(dur, 2),
            "ok_format": st["codec_name"] == "h264" and (st["width"], st["height"]) == (W, H)
            and 15 <= dur <= 22,
            "hook_diff_f0_f5": round(hook, 2), "hook_ok": hook > 3.0,
            "loop_mae_first_last": round(loop_mae, 2), "loop_similarity": round(sim, 4),
            "typical_frame_to_frame_mae": round(typical, 2), "text_in_safe_zone": safe}


def object_coverage(cfg, sims):
    """Fraction of the frame covered by the gold object at video frame 0
    (projected silhouette, pinhole camera = the Blender camera)."""
    from PIL import Image, ImageDraw
    c = cfg["camera"]
    W, H = 540, 960
    li, k = timeline(cfg)[0]
    X = sims[li]["render"][k].astype(np.float64)
    T = sims[li]["tris"][k] if "zmax" in sims[li] else sims[li]["tris"]
    loc = np.array(c["location"], float)
    fwd = np.array(c["target"], float) - loc
    fwd /= np.linalg.norm(fwd)
    right = np.cross(fwd, [0, 0, 1])
    right /= np.linalg.norm(right)
    up = np.cross(right, fwd)
    d = X - loc
    z = d @ fwd
    fpx = c["focal_length"] / 36.0 * W
    u = W / 2 + fpx * (d @ right) / z
    v = H / 2 - fpx * (d @ up) / z - c.get("shift_y", 0) * W
    im = Image.new("L", (W, H), 0)
    dr = ImageDraw.Draw(im)
    for t in T[::2]:
        dr.polygon([(u[i], v[i]) for i in t], fill=255)
    for t in T[1::2]:
        dr.polygon([(u[i], v[i]) for i in t], fill=255)
    return float((np.asarray(im) > 0).mean())


def text_checks(meta, max_tags=3):
    import re
    issues = []
    for k, v in meta.items():
        if not isinstance(v, str):
            continue
        if "  " in v:
            issues.append(f"{k}: doble espacio")
        if v != v.strip():
            issues.append(f"{k}: espacios al inicio/fin")
        if re.search(r"texturity", v, re.I):
            issues.append(f"{k}: menciona Texturity")
        if re.search(r"#reels", v, re.I):
            issues.append(f"{k}: #reels")
    t = meta["title"]
    if re.search(r"#[A-Za-z]", t):
        issues.append("title: contiene hashtag")
    if any(w.isupper() and len(w) > 3 for w in re.findall(r"[A-Za-z]+", t)):
        issues.append("title: palabra en mayúsculas")
    if not meta["description"].rstrip().endswith("?"):
        issues.append("description: no termina en pregunta")
    if not meta["pinned_comment"].rstrip().rstrip("👇 ").endswith("?"):
        issues.append("pinned_comment: no es pregunta")
    tags = meta["hashtags"].split()
    if not 2 <= len(tags) <= max_tags:
        issues.append(f"hashtags: deben ser 2-{max_tags}")
    if any(not re.fullmatch(r"#[a-z0-9]+", t) for t in tags):
        issues.append("hashtags: formato (#minusculas, sin espacios)")
    if len(set(tags)) != len(tags):
        issues.append("hashtags: repetidos")
    return issues


def write_txt(cfg, path):
    m = cfg["meta"]
    meta = {"title": m.get("title") or f"{cfg['series']} #{cfg['number']}", "description": m["description"],
            "hashtags": m["hashtags"], "pinned_comment": m["pinned_comment"]}
    with open(path, "w") as fh:
        fh.write(f"TITLE:\n{meta['title']}\n\nDESCRIPTION:\n{meta['description']}\n{meta['hashtags']}\n\n"
                 f"HASHTAGS:\n{meta['hashtags']}\n\nPINNED COMMENT:\n{meta['pinned_comment']}\n")
    return meta, text_checks(meta, m.get("max_hashtags", 3))


# ====================================================================== main
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("config")
    ap.add_argument("--set", action="append")
    ap.add_argument("--sim-only", action="store_true")
    ap.add_argument("--still", help="level:simframe -> single PNG")
    ap.add_argument("--frames", help="a:b render range")
    ap.add_argument("--no-encode", action="store_true")
    args = ap.parse_args()
    cfg = load_cfg(args.config, args.set)
    work = os.path.join(ROOT, "work", cfg["name"])
    os.makedirs(work, exist_ok=True)
    print(f"== {cfg['name']}: simulating {len(cfg['levels'])} levels")
    sims = []
    for li, pct in enumerate(cfg["levels"]):
        sims.append(simulate_level(cfg, li, pct_eff(cfg, li), work))
    rep = {"sim": sim_report(cfg, sims), "frame0_object_coverage": round(object_coverage(cfg, sims), 3),
           "params": {p: softness_params(p / 100) for p in cfg["levels"]}}
    if args.sim_only:
        print(json.dumps(rep["sim"], indent=1))
        print("coverage", rep["frame0_object_coverage"])
        return
    if args.still:
        li, k = map(int, args.still.split(":"))
        render(cfg, sims, work, still=(li, k))
        return
    sel = None
    if args.frames:
        a, _, b = args.frames.partition(":")
        sel = range(int(a or 0), int(b) if b else len(timeline(cfg)))
    render(cfg, sims, work, frames_sel=sel)
    if args.no_encode or args.frames:
        return
    out_dir = os.path.join(ROOT, "videos", cfg["name"])
    os.makedirs(out_dir, exist_ok=True)
    out = os.path.join(out_dir, f"{cfg['name']}.mp4")
    boxes = encode(cfg, sims, work, out)
    rep["video"] = video_checks(cfg, out, boxes, os.path.join(out_dir, "review"))
    meta, issues = write_txt(cfg, os.path.join(out_dir, f"{cfg['name']}.txt"))
    rep["text_issues"] = issues
    with open(os.path.join(out_dir, "checks.json"), "w") as fh:
        json.dump(rep, fh, indent=1, default=float)
    print(json.dumps({k: rep[k] for k in ("video", "frame0_object_coverage", "text_issues")}, indent=1))
    print("->", out)


if __name__ == "__main__":
    main()
