"""Construye la escena, anima los cortes y renderiza la secuencia de fotogramas.

python animar.py configs/sandia.json  [--preview] [--frames a-b]
Genera trabajo/<nombre>/frames/####.png y trabajo/<nombre>/eventos.json
(tiempos de cada corte, golpe en la tabla y caída, para el sonido y el texto).
"""
import argparse
import importlib
import json
import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
from mathutils import Vector, Matrix
import escena


def ease_in(t):
    return t * t


def ease_io(t):
    return 4 * t ** 3 if t < 0.5 else 1 - (-2 * t + 2) ** 3 / 2


def mat_zumo(color):
    m, nt, b = escena.material_base("Zumo")
    escena.entrada(b, "Base Color").default_value = (*color, 1)
    escena.entrada(b, "Roughness").default_value = 0.02
    escena.entrada(b, "Transmission Weight").default_value = 0.9
    escena.entrada(b, "IOR").default_value = 1.34
    return m


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("config")
    ap.add_argument("--preview", action="store_true", help="baja resolución y pocas muestras")
    ap.add_argument("--frames", default=None, help="rango a-b (1-based)")
    ap.add_argument("--solo-eventos", action="store_true")
    ap.add_argument("--paso", type=int, default=1, help="renderizar 1 de cada N fotogramas")
    ap.add_argument("--salida", default=None)
    ap.add_argument("--escala", type=int, default=None)
    ap.add_argument("--muestras", type=int, default=None)
    args = ap.parse_args()
    cfg = json.load(open(args.config))
    nombre = cfg["nombre"]
    base = os.path.join(os.path.dirname(os.path.abspath(__file__)), "trabajo", nombre)
    os.makedirs(os.path.join(base, "frames"), exist_ok=True)
    fps = cfg.get("fps", 30)
    rcfg = {"res": (1080, 1920), "scale": cfg.get("render_scale", 67), "samples": cfg.get("samples", 14),
            "fps": fps, "adaptive": cfg.get("adaptive", 0.04)}
    for k in ("cam", "target", "lens", "key", "look", "view", "exposure", "cuchillo", "hdri", "hdri_rot", "hdri_fuerza", "madera", "key_factor"):
        if k in cfg:
            rcfg[k] = cfg[k]
    if args.preview:
        rcfg.update(scale=34, samples=6)
    if args.escala:
        rcfg.update(scale=args.escala, samples=args.muestras or rcfg["samples"])
    fruta_mod = importlib.import_module("frutas." + cfg["fruta"])
    S = escena.build_scene(rcfg, fruta_mod)
    sc = bpy.context.scene
    rnd = random.Random(cfg.get("seed", 1))

    # ---------------------------------------------------------- rebanar
    n = cfg.get("cortes", 36)
    xs = fruta_mod.cortes(n)
    fruta = S["fruta"]
    piezas = escena.rebanar(fruta, xs)                    # de -X a +X (n+1 piezas)
    # restos: lo que queda sin cortar en cada momento (sin juntas visibles)
    restos = [escena.resto(fruta, xs[j], nombre=f"resto{j}") for j in range(n)]
    fruta.name = "entera"
    ztop = max((p.matrix_world @ v.co).z for p in piezas for v in p.data.vertices)

    # ---------------------------------------------------------- tiempos de los cortes
    t = cfg.get("inicio", 0.25)
    d0, dmin, k_acel = cfg.get("dur_inicial", 0.5), cfg.get("dur_min", 0.17), cfg.get("aceleracion", 0.915)
    cortes = []                                            # (t_inicio, duración, x)
    for k in range(n):
        d = max(dmin, d0 * k_acel ** k)
        cortes.append((t, d, xs[n - 1 - k]))
        t += d
    fin_cortes = t
    total = fin_cortes + cfg.get("cola", 3.0)
    sc.frame_start, sc.frame_end = 1, int(round(total * fps))
    F = lambda tt: 1 + tt * fps

    # ---------------------------------------------------------- cuchillo
    cu = S["cuchillo"]
    z_arriba = ztop + cfg.get("margen_cuchillo", 0.35)
    z_abajo = 0.006
    y_cu = 0.0
    eventos = []

    desliz = cfg.get("deslizamiento", 0.35)          # el cuchillo corta deslizando hacia la punta

    def key_knife(tt, x, z, y=None):
        cu.location = (x, y_cu if y is None else y, z)
        cu.keyframe_insert("location", frame=F(tt))

    x_ini = cortes[0][2]
    key_knife(0, x_ini + 0.05, z_arriba + 0.6)
    for k, (t0, d, x) in enumerate(cortes):
        fb = 0.5                                           # fracción de bajada
        pasos = 6
        for i in range(pasos + 1):                         # bajada (acelera)
            u = i / pasos
            key_knife(t0 + u * d * fb, x, z_arriba + (z_abajo - z_arriba) * ease_in(u), desliz * (0.5 - u))
        tb = t0 + d * fb
        t_entra = t0 + d * fb * math.sqrt((z_arriba - ztop) / (z_arriba - z_abajo))
        eventos.append({"t": round(t_entra, 4), "tipo": "entra", "k": k})
        eventos.append({"t": round(tb, 4), "tipo": "golpe", "k": k})
        xn = cortes[k + 1][2] if k + 1 < n else x - 0.05
        zf = z_arriba if k + 1 < n else z_arriba + 1.6
        for i in range(1, pasos + 1):                      # subida y desplazamiento
            u = i / pasos
            e = ease_io(u)
            key_knife(tb + 0.02 + u * (d * (1 - fb) - 0.02), x + (xn - x) * e, z_abajo + (zf - z_abajo) * e, desliz * (-0.5 + e))

    # ---------------------------------------------------------- visibilidad: entera -> restos -> rodajas
    def vis(o, visible, tt):
        o.hide_render = not visible; o.hide_viewport = not visible
        o.keyframe_insert("hide_render", frame=int(round(F(tt))))
    tbs = [c[0] + c[1] * 0.5 for c in cortes]
    vis(fruta, True, 0); vis(fruta, False, tbs[0])
    for k in range(n):
        j = n - 1 - k                                      # tras el corte k queda restos[j]
        r = restos[j]
        vis(r, False, 0); vis(r, True, tbs[k])
        if k + 1 < n:
            vis(r, False, tbs[k + 1])
    piezas[0].hide_render = True; piezas[0].hide_viewport = True
    for k in range(n):
        pz = piezas[n - k]
        vis(pz, False, 0); vis(pz, True, tbs[k])

    # ---------------------------------------------------------- caída de las rodajas (fila de dominó)
    # Cada rodaja cae hacia +X girando sobre su arista inferior derecha y queda
    # apoyada en la anterior. La fila se separa D entre bases (D > grosor), así
    # que cada rodaja nueva empuja la fila (D - grosor) hacia la derecha.
    caida = cfg.get("dur_caida", 0.36)
    grosor = abs(xs[1] - xs[0])
    D = cfg.get("separacion", grosor * 1.45)
    phi = math.degrees(math.acos(min(1.0, grosor / D)))       # inclinación de equilibrio
    empuje = D - grosor
    emps, pivs, ts_list = [], [], []
    for k, (t0, d, x) in enumerate(cortes):
        idx = n - k
        pz = piezas[idx]
        xr = max((pz.matrix_world @ v.co).x for v in pz.data.vertices) if idx == n else xs[idx]
        piv = Vector((xr, 0, 0))
        emp = bpy.data.objects.new(f"piv{k}", None); sc.collection.objects.link(emp)
        emp.location = piv
        pz.parent = emp
        pz.matrix_parent_inverse = emp.matrix_world.inverted()
        emps.append(emp); pivs.append(piv); ts_list.append(t0 + d * 0.5 + 0.01)
    desplaz = [0.0] * n                     # desplazamiento acumulado de cada rodaja
    claves = {k: [] for k in range(n)}      # (t, ang, dx)
    for k in range(n):
        ts = ts_list[k]
        ang_final = phi + (88 - phi) * math.exp(-k / 1.6)
        claves[k].append((ts, 0.0, 0.0))
        pasos = 8
        for i in range(1, pasos + 1):
            u = i / pasos
            claves[k].append((ts + u * caida, ang_final * ease_in(u), 0.0))
        claves[k].append((ts + caida + 0.07, ang_final - 4.0, 0.0))
        claves[k].append((ts + caida + 0.14, ang_final, 0.0))
        eventos.append({"t": round(ts + caida, 4), "tipo": "cae", "k": k})
        # al caer, empuja a todas las anteriores
        for j in range(k):
            ang_j = claves[j][-1][1]
            dx0 = claves[j][-1][2]
            claves[j].append((ts + caida * 0.7, ang_j, dx0))
            claves[j].append((ts + caida + 0.12, ang_j, dx0 + empuje))
    for k in range(n):
        emp = emps[k]
        for (tt, ang, dx) in sorted(claves[k]):
            emp.rotation_euler = (0, math.radians(ang), 0)
            emp.location = pivs[k] + Vector((dx, 0, 0))
            emp.keyframe_insert("rotation_euler", frame=F(tt)); emp.keyframe_insert("location", frame=F(tt))
    fila_fin = pivs[-1].x + (n - 1) * empuje + 1.6

    # ---------------------------------------------------------- gotas de zumo
    zumo = mat_zumo(tuple(cfg.get("color_zumo", (0.55, 0.0, 0.02))))
    bpy.ops.mesh.primitive_uv_sphere_add(segments=12, ring_count=8, radius=1)
    gota_me = bpy.context.active_object.data; bpy.data.objects.remove(bpy.context.active_object)
    gota_me.materials.append(zumo)
    for p in gota_me.polygons:
        p.use_smooth = True
    g = cfg.get("gravedad", 9.0)
    for k, (t0, d, x) in enumerate(cortes):
        tb = t0 + d * 0.5
        for j in range(cfg.get("gotas_por_corte", 2)):
            o = bpy.data.objects.new(f"gota{k}_{j}", gota_me); sc.collection.objects.link(o)
            r = 0.010 + 0.012 * rnd.random()
            p0 = Vector((x + rnd.uniform(-0.03, 0.03), rnd.uniform(-0.45, 0.2), rnd.uniform(0.25, ztop * 0.8)))
            v = Vector((rnd.uniform(-0.6, 1.4), rnd.uniform(-1.8, -0.4), rnd.uniform(0.8, 2.6)))
            t_sale = tb - rnd.uniform(0.0, d * 0.25)
            o.scale = (0, 0, 0); o.location = p0; o.keyframe_insert("scale", frame=F(t_sale) - 1); o.keyframe_insert("location", frame=F(t_sale) - 1)
            # vuelo hasta tocar la mesa
            disc = v.z ** 2 + 2 * g * (p0.z - r)
            tv = (v.z + math.sqrt(disc)) / g
            m = max(2, int(tv * fps))
            for i in range(m + 1):
                tt = tv * i / m
                o.location = p0 + v * tt + Vector((0, 0, -0.5 * g * tt * tt))
                o.scale = (r, r, r * (1.25 if i < m else 0.35))
                o.keyframe_insert("location", frame=F(t_sale + tt)); o.keyframe_insert("scale", frame=F(t_sale + tt))
            o.scale = (r * 1.8, r * 1.8, r * 0.25); o.keyframe_insert("scale", frame=F(t_sale + tv) + 2)
            eventos.append({"t": round(t_sale + tv, 4), "tipo": "gota", "k": k})

    # ---------------------------------------------------------- cámara: sigue la fila y se acerca
    cam = S["cam"]
    c0 = Vector(cfg.get("cam", (3.0, -5.2, 3.0))); o0 = Vector(cfg.get("target", (0.45, 0, 0.6)))
    o1 = Vector(((cortes[-1][2] - 1.0 + fila_fin) / 2, 0, o0.z))
    c1 = o1 + (c0 - o0) * cfg.get("alejar_final", 1.3)
    for i in range(0, 41):
        u = i / 40
        tt = u * total
        e = ease_io(min(1.0, tt / (fin_cortes + 0.6)))
        loc = c0 + (c1 - c0) * e; tgt = o0 + (o1 - o0) * e
        cam.location = loc
        cam.rotation_euler = (tgt - loc).to_track_quat("-Z", "Y").to_euler()
        cam.keyframe_insert("location", frame=F(tt)); cam.keyframe_insert("rotation_euler", frame=F(tt))
        cam.data.dof.focus_distance = (tgt - loc).length; cam.data.dof.keyframe_insert("focus_distance", frame=F(tt))
    cam.data.lens = cfg.get("lens0", 38); cam.data.keyframe_insert("lens", frame=1)
    cam.data.lens = cfg.get("lens1", 40); cam.data.keyframe_insert("lens", frame=sc.frame_end)

    for ob in list(bpy.data.objects):
        ad = ob.animation_data
        if ad and ad.action:
            try:
                for fc in ad.action.fcurves:
                    for kp in fc.keyframe_points:
                        kp.interpolation = "LINEAR"
            except Exception:
                pass

    info = {"fps": fps, "frames": sc.frame_end, "duracion": sc.frame_end / fps, "cortes": n,
            "t_cortes": [round(c[0] + c[1] * 0.5, 4) for c in cortes], "fin_cortes": fin_cortes,
            "eventos": sorted(eventos, key=lambda e: e["t"]), "fruta": fruta_mod.NOMBRE}
    json.dump(info, open(os.path.join(base, "eventos.json"), "w"), indent=1)
    print(f"{nombre}: {sc.frame_end} fotogramas, {n} cortes, fin cortes {fin_cortes:.2f}s")
    if args.solo_eventos:
        return

    sc.render.image_settings.file_format = "PNG"
    sc.render.use_overwrite = False
    sc.render.use_placeholder = True
    sc.render.filepath = args.salida or os.path.join(base, "frames", "")
    sc.frame_step = args.paso
    if args.frames and "-" not in args.frames:
        for fr in (int(v) for v in args.frames.split(",")):
            sc.frame_set(fr); sc.render.filepath = os.path.join(args.salida or os.path.join(base, "frames"), f"{fr:04d}.png")
            bpy.ops.render.render(write_still=True)
        return
    if args.frames:
        a, b = (int(v) for v in args.frames.split("-"))
        sc.frame_start, sc.frame_end = a, b
    bpy.ops.render.render(animation=True)


if __name__ == "__main__":
    main()
