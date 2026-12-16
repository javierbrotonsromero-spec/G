"""MasterCutter: corte ASMR de un objeto gigante con interior 3D real (60 fps).

python mastercutter.py configs/mc_granada.json [--preview] [--frames 1,200,500] [--paso N] [--escala 50 --muestras 16] [--salida dir]

- Objeto entero en el fotograma 0; el primer corte termina antes de 0,3 s.
- 3-4 cortes lentos y pesados, luego aceleran hasta ~6 cortes/s (35-40 en total).
- Cada rodaja es un corte plano real de todas las partes (piel con grosor, arilos,
  semillas, membranas, relleno). El resto que queda muestra la sección real.
- Las rodajas caen a la izquierda formando un montón; cámara fija; el último
  segundo se queda en el montón y el vídeo enlaza en bucle con el fotograma 0.
Exporta trabajo/<nombre>/eventos.json para el montaje (contador, textos, sonido).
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
from mathutils import Matrix, Vector
import escena

AQUI = os.path.dirname(os.path.abspath(__file__))


def ease_in(t):
    return t * t


def ease_io(t):
    return 4 * t ** 3 if t < 0.5 else 1 - (-2 * t + 2) ** 3 / 2


def plan_cortes(cfg):
    """Duraciones de cada corte: los primeros lentos, luego aceleran."""
    n = cfg.get("cortes", 38)
    lentos = cfg.get("duraciones_lentas", [0.34, 0.62, 0.58, 0.52])
    d_ini, d_min = cfg.get("dur_acelera", 0.42), cfg.get("dur_min", 1 / 6)
    resto = n - len(lentos)
    durs = list(lentos)
    for i in range(resto):
        u = i / max(1, resto - 1)
        durs.append(d_min + (d_ini - d_min) * (1 - u) ** 2.2)
    return durs[:n]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("config")
    ap.add_argument("--preview", action="store_true")
    ap.add_argument("--frames", default=None)
    ap.add_argument("--paso", type=int, default=1)
    ap.add_argument("--escala", type=int, default=None)
    ap.add_argument("--muestras", type=int, default=None)
    ap.add_argument("--salida", default=None)
    ap.add_argument("--solo-eventos", action="store_true")
    args = ap.parse_args()
    cfg = json.load(open(args.config))
    nombre = cfg["nombre"]
    base = os.path.join(AQUI, "trabajo", nombre)
    os.makedirs(os.path.join(base, "frames"), exist_ok=True)
    fps = cfg.get("fps", 60)
    rcfg = {"res": (1080, 1920), "scale": cfg.get("render_scale", 60), "samples": cfg.get("samples", 16), "fps": fps,
            "adaptive": cfg.get("adaptive", 0.04)}
    for k in ("cam", "target", "lens", "look", "view", "exposure", "cuchillo", "hdri", "hdri_rot", "hdri_fuerza", "madera", "key_factor"):
        if k in cfg:
            rcfg[k] = cfg[k]
    if args.preview:
        rcfg.update(scale=30, samples=6)
    if args.escala:
        rcfg.update(scale=args.escala, samples=args.muestras or rcfg["samples"])
    mod = importlib.import_module("frutas." + cfg["fruta"])
    S = escena.build_scene(rcfg, mod)
    sc = bpy.context.scene
    sc.render.fps = fps
    rnd = random.Random(cfg.get("seed", 1))
    partes, corona = mod.crear_partes(cfg)

    # ------------------------------------------------------------- cortes y piezas
    durs = plan_cortes(cfg)
    n = len(durs)
    xs = mod.cortes(n, *cfg.get("rango_cortes", [-0.88, 0.45]))       # de izquierda a derecha
    grosor = (xs[-1] - xs[0]) / (n - 1)
    tz = lambda o: o.matrix_world.translation.z
    # rodaja k = entre xs[k-1] y xs[k] (k=0: casquete izquierdo hasta xs[0])
    rodajas = []
    for k in range(n):
        a = xs[k - 1] if k > 0 else None
        b = xs[k]
        grupo = []
        for pt in partes:
            e = pt["eps"]
            o = escena.cortar_parte(pt["obj"], None if a is None else a + e, b - e, pt["relleno"], pt["mat_tapa"], f"r{k}_{pt['obj'].name}")
            if o is not None:
                grupo.append(o)
        rodajas.append(grupo)
    # restos: lo que queda a la derecha de cada corte (interior solo cerca de la cara visible)
    prof = cfg.get("prof_interior", 0.12)
    restos = []
    for k in range(n):
        a = xs[k]
        grupo = []
        for pt in partes:
            e = pt["eps"]
            b_lim = None if not pt["interior"] else a + prof
            o = escena.cortar_parte(pt["obj"], a + e, b_lim, pt["relleno"], pt["mat_tapa"], f"resto{k}_{pt['obj'].name}")
            if o is not None:
                grupo.append(o)
        restos.append(grupo)
    entera = [pt["obj"] for pt in partes if not pt["interior"]]          # solo la piel: el interior no se ve
    for pt in partes:
        if pt["interior"]:
            pt["obj"].hide_render = True; pt["obj"].hide_viewport = True

    # ------------------------------------------------------------- tiempos
    t0 = cfg.get("t_primer_contacto", 0.05)
    tiempos = []                       # (inicio bajada, fin bajada = corte completo, fin del ciclo)
    t = 0.0
    for k, d in enumerate(durs):
        if k == 0:
            tiempos.append((0.0, durs[0] * 0.85, durs[0]))
        else:
            tiempos.append((t, t + d * 0.55, t + d))
        t = tiempos[-1][2]
    fin_cortes = t
    total = fin_cortes + cfg.get("cola", 1.25)
    nframes = int(round(total * fps))
    sc.frame_start, sc.frame_end = 1, nframes
    F = lambda tt: 1 + tt * fps

    def vis(objs, visible, tt):
        for o in objs:
            o.hide_render = not visible
            o.keyframe_insert("hide_render", frame=int(round(F(tt))))

    tb = [ti[1] for ti in tiempos]
    vis(entera, True, 0); vis(entera, False, tb[0])
    for k in range(n):
        vis(restos[k], False, 0); vis(restos[k], True, tb[k])
        if k + 1 < n:
            vis(restos[k], False, tb[k + 1])
        vis(rodajas[k], False, 0); vis(rodajas[k], True, tb[k])
    # la corona va con el resto mientras exista
    corona_parent = None

    # ------------------------------------------------------------- cuchillo
    cu = S["cuchillo"]
    ztop = max((p.matrix_world @ v.co).z for p in entera for v in p.data.vertices)
    z_arriba = ztop + cfg.get("margen_cuchillo", 0.12)
    z_abajo = 0.004
    desliz = cfg.get("deslizamiento", 0.45)
    eventos = []

    def kk(tt, x, z, y):
        cu.location = (x, y, z); cu.keyframe_insert("location", frame=F(tt))

    for k, (ts, tbk, te) in enumerate(tiempos):
        x = xs[k]
        z_ini = z_arriba if k > 0 else ztop + 0.04          # fotograma 0: ya casi tocando
        pasos = 8
        for i in range(pasos + 1):
            u = i / pasos
            e = ease_in(u) if k > 0 else u ** 1.4
            kk(ts + u * (tbk - ts), x, z_ini + (z_abajo - z_ini) * e, desliz * (0.5 - u))
        if k == 0:
            eventos.append({"t": round(ts + (tbk - ts) * 0.05, 4), "tipo": "entra", "k": 0})
        else:
            frac = (z_arriba - ztop) / (z_arriba - z_abajo)
            eventos.append({"t": round(ts + (tbk - ts) * math.sqrt(frac), 4), "tipo": "entra", "k": k})
        eventos.append({"t": round(tbk, 4), "tipo": "golpe", "k": k})
        xn = xs[k + 1] if k + 1 < n else x + 0.25
        zf = z_arriba if k + 1 < n else z_arriba + 2.5
        for i in range(1, pasos + 1):
            u = i / pasos; e = ease_io(u)
            kk(tbk + 0.012 + u * (te - tbk - 0.012), x + (xn - x) * e, z_abajo + (zf - z_abajo) * e, desliz * (-0.5 + e))
    kk(total, xs[-1] + 0.25, z_arriba + 2.5, desliz * 0.5)

    # ------------------------------------------------------------- caída de las rodajas: abanico hacia la izquierda
    # Cada rodaja cae sobre las anteriores y, al caer, empuja a todas las previas
    # `abanico` hacia la izquierda: quedan escalonadas como cartas y ninguna
    # desaparece bajo las demás.
    ang_fin = math.radians(cfg.get("angulo", 82))
    caida = cfg.get("dur_caida", 0.32)
    abanico = cfg.get("abanico", 0.032)
    pivs, emps, claves = [], [], []
    for k in range(n):
        grupo = rodajas[k]
        xl = min((o.matrix_world @ v.co).x for o in grupo for v in o.data.vertices) if k == 0 else xs[k - 1]
        piv = Vector((xl, 0, 0))
        emp = bpy.data.objects.new(f"pivote{k}", None); sc.collection.objects.link(emp)
        emp.location = piv
        for o in grupo:
            o.parent = emp; o.matrix_parent_inverse = emp.matrix_world.inverted()
        pivs.append(piv); emps.append(emp); claves.append([])
    for k in range(n):
        lift = k * grosor / math.sin(ang_fin) * cfg.get("apilado", 0.55)
        ts = tb[k] + 0.006
        claves[k].append((ts, 0.0, 0.0, 0.0))
        pasos = 8
        for i in range(1, pasos + 1):
            u = i / pasos
            claves[k].append((ts + u * caida, -ang_fin * ease_in(u), 0.0, lift * math.sin(min(1, u * 1.5) * math.pi / 2)))
        claves[k] += [(ts + caida + 0.06, -ang_fin + math.radians(3), 0.0, lift), (ts + caida + 0.12, -ang_fin, 0.0, lift)]
        eventos.append({"t": round(ts + caida, 4), "tipo": "cae", "k": k})
        for j in range(k):                                    # empuja a las anteriores
            _, aj, dxj, dzj = claves[j][-1]
            claves[j].append((ts + caida * 0.75, aj, dxj, dzj))
            claves[j].append((ts + caida + 0.10, aj, dxj - abanico, dzj))
    for k in range(n):
        for (tt, ang, dx, dz) in sorted(claves[k]):
            emps[k].rotation_euler = (0, ang, 0); emps[k].location = pivs[k] + Vector((dx, 0, dz))
            emps[k].keyframe_insert("rotation_euler", frame=F(tt)); emps[k].keyframe_insert("location", frame=F(tt))

    # ------------------------------------------------------------- gotas de zumo (líquido translúcido)
    m, nt, b = escena.material_base("Zumo")
    escena.entrada(b, "Base Color").default_value = (*cfg.get("color_zumo", (0.5, 0.0, 0.03)), 1)
    escena.entrada(b, "Roughness").default_value = 0.02
    escena.entrada(b, "Transmission Weight").default_value = 0.85
    escena.entrada(b, "IOR").default_value = 1.34
    bpy.ops.mesh.primitive_uv_sphere_add(segments=12, ring_count=8, radius=1)
    gm = bpy.context.active_object.data; bpy.data.objects.remove(bpy.context.active_object)
    gm.materials.append(m)
    for p in gm.polygons:
        p.use_smooth = True
    g = 9.0
    for k in range(n):
        for j in range(cfg.get("gotas_por_corte", 1)):
            o = bpy.data.objects.new(f"gota{k}_{j}", gm); sc.collection.objects.link(o)
            r = 0.012 + 0.012 * rnd.random()
            p0 = Vector((xs[k], rnd.uniform(-0.5, 0.3), rnd.uniform(0.3, ztop * 0.8)))
            v = Vector((rnd.uniform(-1.4, 0.4), rnd.uniform(-1.6, -0.3), rnd.uniform(0.6, 2.2)))
            t_s = tb[k] - rnd.uniform(0, 0.05)
            o.scale = (0, 0, 0); o.location = p0; o.keyframe_insert("scale", frame=F(t_s) - 1); o.keyframe_insert("location", frame=F(t_s) - 1)
            tv = (v.z + math.sqrt(v.z ** 2 + 2 * g * (p0.z - r))) / g
            mm = max(2, int(tv * fps / 2))
            for i in range(mm + 1):
                tt = tv * i / mm
                o.location = p0 + v * tt + Vector((0, 0, -0.5 * g * tt * tt)); o.scale = (r, r, r * (1.2 if i < mm else 0.3))
                o.keyframe_insert("location", frame=F(t_s + tt)); o.keyframe_insert("scale", frame=F(t_s + tt))
            o.scale = (r * 1.8, r * 1.8, r * 0.25); o.keyframe_insert("scale", frame=F(t_s + tv) + 2)

    # la corona viaja con la rodaja que la contiene (x ~ 0) o con el resto
    cx = getattr(mod, "X_CORONA", 0.0)
    k_cor = None if cx is None else next((k for k in range(n) if (xs[k - 1] if k else -9) <= cx < xs[k]), None)
    if k_cor is not None:
        corona.parent = bpy.data.objects[f"pivote{k_cor}"]
        corona.matrix_parent_inverse = corona.parent.matrix_world.inverted()

    info = {"fps": fps, "frames": nframes, "duracion": nframes / fps, "cortes": n, "t_cortes": [round(x, 4) for x in tb],
            "fin_cortes": fin_cortes, "eventos": sorted(eventos, key=lambda e: e["t"]), "fruta": mod.NOMBRE}
    json.dump(info, open(os.path.join(base, "eventos.json"), "w"), indent=1)
    print(f"{nombre}: {nframes} fotogramas a {fps} fps ({nframes / fps:.2f} s), {n} cortes, fin cortes {fin_cortes:.2f} s")
    if args.solo_eventos:
        return
    sc.render.image_settings.file_format = "PNG"
    sc.render.use_overwrite = False
    sc.render.use_placeholder = True
    out = args.salida or os.path.join(base, "frames")
    if args.frames and "-" not in args.frames:
        for fr in (int(v) for v in args.frames.split(",")):
            sc.frame_set(fr); sc.render.filepath = os.path.join(out, f"{fr:04d}.png")
            bpy.ops.render.render(write_still=True)
        return
    sc.render.filepath = os.path.join(out, "")
    sc.frame_step = args.paso
    if args.frames:
        a, b = (int(v) for v in args.frames.split("-")); sc.frame_start, sc.frame_end = a, b
    bpy.ops.render.render(animation=True)


if __name__ == "__main__":
    main()
