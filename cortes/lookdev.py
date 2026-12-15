"""Render fijo para revisar materiales y composición: python lookdev.py salida.png [corte_frac]"""
import math, sys, time, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
from mathutils import Vector, Matrix
import escena
from frutas import sandia as fruta_mod

out = sys.argv[1]; frac = float(sys.argv[2]) if len(sys.argv) > 2 else 0.5
cfg = {"res": (1080, 1920), "scale": int(os.environ.get("SCALE", 50)), "samples": int(os.environ.get("SAMPLES", 32))}
S = escena.build_scene(cfg, fruta_mod)
fruta = S["fruta"]
xs = fruta_mod.cortes(36)
piezas = escena.rebanar(fruta, xs)
n_caidas = int(len(piezas) * frac)
caidas = piezas[::-1][:n_caidas]          # de +X a -X
for k, o in enumerate(caidas):
    xb = max(v.co.x for v in o.data.vertices)
    piv = Vector((xb, 0, 0))
    th = math.radians(86 - 0.25 * k)
    lift = 0.045 * k
    R = Matrix.Translation(piv + Vector((0.035 * k * 0.0, 0, lift))) @ Matrix.Rotation(th, 4, "Y") @ Matrix.Translation(-piv)
    o.matrix_world = R @ o.matrix_world
# cuchillo en el siguiente corte, a media bajada
k = S["cuchillo"]; k.location = (xs[len(xs) - n_caidas - 1] if n_caidas < len(xs) else xs[0], 0.05, 0.9)
bpy.context.scene.frame_set(1)
bpy.context.scene.render.filepath = out
t = time.time(); bpy.ops.render.render(write_still=True); print("render", round(time.time() - t, 1), "s")
