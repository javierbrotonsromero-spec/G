"""Miniatura del vídeo largo: render 3D dedicado + textos.

python miniatura.py [--frutas kiwi,sandia,naranja] [--salida salida/miniatura_largo.png] [--rapida]
Coloca las frutas cortadas por la mitad con la cara del corte hacia cámara,
rodajas tumbadas delante y el cuchillo clavado; después añade el título.
"""
import argparse
import importlib
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
from mathutils import Matrix, Vector
import escena

AQUI = os.path.dirname(os.path.abspath(__file__))


def mitad_hacia_camara(mod, cfg, x_corte_rel, pos, giro=0.0, escala=1.0):
    """Crea la fruta, la corta en x = x_corte_rel*LARGO y gira la mitad para que
    la cara del corte mire a -Y (cámara). Devuelve (objeto, fruta_entera)."""
    fr = mod.crear(cfg)
    xc = x_corte_rel * mod.LARGO
    m = escena.resto(fr, xc, nombre=f"mitad_{mod.NOMBRE}")
    m.matrix_world = Matrix.Translation(Vector(pos)) @ Matrix.Rotation(math.radians(-90 + giro), 4, "Z") @ Matrix.Scale(escala, 4) @ Matrix.Translation((-xc, 0, 0)) @ fr.matrix_world
    return m, fr, xc


def rodaja_tumbada(fr, x0, x1, pos, giro_z=0.0, incl=8.0):
    piezas = escena.rebanar(fr, [x0, x1])
    p = piezas[1]
    for q in (piezas[0], piezas[2]):
        bpy.data.objects.remove(q)
    xm = (x0 + x1) / 2
    zc = fr.matrix_world.translation.z
    R = Matrix.Rotation(math.radians(giro_z), 4, "Z") @ Matrix.Rotation(math.radians(-90 + incl), 4, "Y")
    p.matrix_world = Matrix.Translation(Vector(pos)) @ R @ Matrix.Translation((-xm, 0, -zc)) @ fr.matrix_world
    return p


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--frutas", default="kiwi,sandia,naranja")
    ap.add_argument("--salida", default=os.path.join(AQUI, "salida", "miniatura_largo.png"))
    ap.add_argument("--rapida", action="store_true")
    args = ap.parse_args()
    cfg = {"res": (1920, 1080), "scale": 50 if args.rapida else 100, "samples": 12 if args.rapida else 64,
           "cam": (0.0, -6.2, 2.5), "target": (0.0, 0.1, 0.62), "lens": 40, "exposure": -0.15}
    mods = [importlib.import_module("frutas." + f) for f in args.frutas.split(",")]
    principal = mods[len(mods) // 2]
    S = escena.build_scene(cfg, principal)
    # la fruta de build_scene se usa para las rodajas
    fr_main = S["fruta"]
    fr_main.hide_render = True
    xs = [-2.35, 0.0, 2.35]
    escalas = [0.82, 1.0, 0.82]
    for mod, x, esc, giro in zip(mods, xs, escalas, (14, 0, -14)):
        m, fr, xc = mitad_hacia_camara(mod, {"seed": 3}, 0.05 if mod is not principal else 0.0, (x, 0.35 if mod is not principal else 0.2, 0), giro, esc)
        m.location.z += 0.0
        fr.hide_render = True
        zmin = min((m.matrix_world @ v.co).z for v in m.data.vertices)
        m.location.z -= zmin
    # rodajas de la fruta principal tumbadas delante
    L = principal.LARGO
    for i, (pos, gz) in enumerate([((-0.95, -1.45, 0.0), 20), ((0.95, -1.5, 0.0), -15), ((0.0, -1.95, 0.05), 5)]):
        fr = principal.crear({"seed": 3}); fr.name = f"rod_src{i}"
        p = rodaja_tumbada(fr, L * (0.10 + 0.06 * i), L * (0.16 + 0.06 * i), pos, gz)
        zmin = min((p.matrix_world @ v.co).z for v in p.data.vertices)
        p.matrix_world = Matrix.Translation((0, 0, -zmin + 0.002)) @ p.matrix_world
        bpy.data.objects.remove(fr) if fr.name in bpy.data.objects else None
    # cuchillo clavado en la fruta principal, inclinado
    cu = S["cuchillo"]
    cu.location = (0.55, 0.75, 0.95)
    cu.rotation_euler = (math.radians(8), math.radians(-14), math.radians(-35))
    sc = bpy.context.scene
    sc.render.filepath = args.salida.replace(".png", "_3d.png")
    os.makedirs(os.path.dirname(args.salida), exist_ok=True)
    bpy.ops.render.render(write_still=True)
    print("render:", sc.render.filepath)


if __name__ == "__main__":
    main()
