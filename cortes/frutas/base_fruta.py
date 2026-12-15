"""Utilidades compartidas por las frutas alargadas en X (se cortan en planos x = cte)."""
import math
import random
import bpy
from mathutils import Vector, noise
from escena import nodo


def radial(nt, at, largo, radio, loc=(-1400, 300)):
    """Nodo con la distancia normalizada al eje X (0 centro, 1 piel) usando pos0."""
    sep = nodo(nt, "ShaderNodeSeparateXYZ", loc); nt.links.new(at.outputs["Vector"], sep.inputs[0])
    comb = nodo(nt, "ShaderNodeCombineXYZ", (loc[0] + 150, loc[1]))
    nt.links.new(sep.outputs[1], comb.inputs[1]); nt.links.new(sep.outputs[2], comb.inputs[2])
    fx = nodo(nt, "ShaderNodeMath", (loc[0] + 150, loc[1] - 150), operation="DIVIDE"); fx.inputs[1].default_value = largo
    nt.links.new(sep.outputs[0], fx.inputs[0])
    sq = nodo(nt, "ShaderNodeMath", (loc[0] + 300, loc[1] - 150), operation="POWER"); sq.inputs[1].default_value = 2
    nt.links.new(fx.outputs[0], sq.inputs[0])
    one = nodo(nt, "ShaderNodeMath", (loc[0] + 450, loc[1] - 150), operation="SUBTRACT"); one.inputs[0].default_value = 1.0
    nt.links.new(sq.outputs[0], one.inputs[1])
    sqr = nodo(nt, "ShaderNodeMath", (loc[0] + 600, loc[1] - 150), operation="SQRT"); nt.links.new(one.outputs[0], sqr.inputs[0])
    rr = nodo(nt, "ShaderNodeMath", (loc[0] + 750, loc[1] - 150), operation="MULTIPLY"); rr.inputs[1].default_value = radio
    nt.links.new(sqr.outputs[0], rr.inputs[0])
    ln = nodo(nt, "ShaderNodeVectorMath", (loc[0] + 300, loc[1]), operation="LENGTH"); nt.links.new(comb.outputs[0], ln.inputs[0])
    d = nodo(nt, "ShaderNodeMath", (loc[0] + 900, loc[1]), operation="DIVIDE")
    nt.links.new(ln.outputs["Value"], d.inputs[0]); nt.links.new(rr.outputs[0], d.inputs[1])
    return d, sep


def angulo(nt, sep, loc=(-1200, -900)):
    """Ángulo alrededor del eje X (radianes, -pi..pi)."""
    a = nodo(nt, "ShaderNodeMath", loc, operation="ARCTAN2")
    nt.links.new(sep.outputs[2], a.inputs[0]); nt.links.new(sep.outputs[1], a.inputs[1])
    return a


def crear_elipsoide(cfg, largo, radio, mat_piel, mat_interior, bulto=0.025, aplanar=0.62, puntas=1.0):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=160, ring_count=96, radius=1.0)
    o = bpy.context.active_object; o.name = "Fruta"
    me = o.data
    rnd = random.Random(cfg.get("seed", 5))
    off = Vector((rnd.random() * 10, rnd.random() * 10, rnd.random() * 10))
    for v in me.vertices:
        p = v.co.copy()
        q = Vector((p.z, p.x, p.y))
        b = 1 + bulto * noise.noise(q * 1.3 + off) + bulto * 0.25 * noise.noise(q * 5 + off)
        x = q.x * largo * b
        r = radio * b * (1 - (1 - puntas) * abs(q.x) ** 3)
        y, z = q.y * r, q.z * r
        if z < -aplanar * radio:
            z = -aplanar * radio + (z + aplanar * radio) * 0.35
        v.co = Vector((x, y, z))
    at = me.attributes.new("pos0", "FLOAT_VECTOR", "POINT")
    for i, v in enumerate(me.vertices):
        at.data[i].vector = v.co
    for p in me.polygons:
        p.use_smooth = True
    me.materials.append(mat_piel()); me.materials.append(mat_interior())
    zmin = min(v.co.z for v in me.vertices)
    o.location = (0, 0, -zmin)
    return o


def cortes_rango(largo, n, a=-0.40, b=0.86):
    a, b = largo * a, largo * b
    return [a + i * (b - a) / (n - 1) for i in range(n)]
