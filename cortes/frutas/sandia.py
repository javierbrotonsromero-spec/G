"""Sandía gigante: corteza verde oscuro con rayas claras; al cortar, anillo
verde, capa blanca y pulpa roja jugosa con semillas negras en anillo."""
import math
import random
import bpy
from mathutils import Vector, noise
from escena import material_base, nodo, entrada

NOMBRE = "Watermelon"
LARGO = 1.38            # semieje X (a lo largo del cual se corta)
RADIO = 0.86            # semiejes Y, Z


def _radial(nt, at, loc=(-1400, 300)):
    """Distancia normalizada al eje X (0 centro, 1 piel) a partir de pos0."""
    sep = nodo(nt, "ShaderNodeSeparateXYZ", loc); nt.links.new(at.outputs["Vector"], sep.inputs[0])
    comb = nodo(nt, "ShaderNodeCombineXYZ", (loc[0] + 150, loc[1]))
    nt.links.new(sep.outputs[1], comb.inputs[1]); nt.links.new(sep.outputs[2], comb.inputs[2])
    # factor de forma: cerca de las puntas el radio es menor
    fx = nodo(nt, "ShaderNodeMath", (loc[0] + 150, loc[1] - 150), operation="DIVIDE"); fx.inputs[1].default_value = LARGO
    nt.links.new(sep.outputs[0], fx.inputs[0])
    sq = nodo(nt, "ShaderNodeMath", (loc[0] + 300, loc[1] - 150), operation="POWER"); sq.inputs[1].default_value = 2
    nt.links.new(fx.outputs[0], sq.inputs[0])
    one = nodo(nt, "ShaderNodeMath", (loc[0] + 450, loc[1] - 150), operation="SUBTRACT"); one.inputs[0].default_value = 1.0
    nt.links.new(sq.outputs[0], one.inputs[1])
    sqr = nodo(nt, "ShaderNodeMath", (loc[0] + 600, loc[1] - 150), operation="SQRT"); nt.links.new(one.outputs[0], sqr.inputs[0])
    rr = nodo(nt, "ShaderNodeMath", (loc[0] + 750, loc[1] - 150), operation="MULTIPLY"); rr.inputs[1].default_value = RADIO
    nt.links.new(sqr.outputs[0], rr.inputs[0])
    ln = nodo(nt, "ShaderNodeVectorMath", (loc[0] + 300, loc[1]), operation="LENGTH"); nt.links.new(comb.outputs[0], ln.inputs[0])
    d = nodo(nt, "ShaderNodeMath", (loc[0] + 900, loc[1]), operation="DIVIDE"); d.use_clamp = False
    nt.links.new(ln.outputs["Value"], d.inputs[0]); nt.links.new(rr.outputs[0], d.inputs[1])
    return d


def mat_piel():
    m, nt, b = material_base("SandiaPiel")
    at = nodo(nt, "ShaderNodeAttribute", (-1500, 0)); at.attribute_name = "pos0"
    # rayas: dependen del ángulo alrededor del eje X, onduladas
    sep = nodo(nt, "ShaderNodeSeparateXYZ", (-1300, 0)); nt.links.new(at.outputs["Vector"], sep.inputs[0])
    ang = nodo(nt, "ShaderNodeMath", (-1100, 0), operation="ARCTAN2")
    nt.links.new(sep.outputs[2], ang.inputs[0]); nt.links.new(sep.outputs[1], ang.inputs[1])
    nz = nodo(nt, "ShaderNodeTexNoise", (-1100, -250)); nz.inputs["Scale"].default_value = 3.5; nz.inputs["Detail"].default_value = 6
    nt.links.new(at.outputs["Vector"], nz.inputs[0])
    warp = nodo(nt, "ShaderNodeMath", (-900, -100), operation="MULTIPLY_ADD"); warp.inputs[1].default_value = 0.9
    nt.links.new(nz.outputs["Fac"], warp.inputs[0]); nt.links.new(ang.outputs[0], warp.inputs[2])
    stripes = nodo(nt, "ShaderNodeMath", (-700, -100), operation="MULTIPLY"); stripes.inputs[1].default_value = 8.0
    nt.links.new(warp.outputs[0], stripes.inputs[0])
    sn = nodo(nt, "ShaderNodeMath", (-550, -100), operation="SINE"); nt.links.new(stripes.outputs[0], sn.inputs[0])
    mr = nodo(nt, "ShaderNodeMapRange", (-400, -100)); mr.inputs[1].default_value = 0.15; mr.inputs[2].default_value = 0.55
    nt.links.new(sn.outputs[0], mr.inputs[0])
    det = nodo(nt, "ShaderNodeTexNoise", (-700, -400)); det.inputs["Scale"].default_value = 25; det.inputs["Detail"].default_value = 8
    nt.links.new(at.outputs["Vector"], det.inputs[0])
    mix = nodo(nt, "ShaderNodeMix", (-200, 0)); mix.data_type = "RGBA"
    nt.links.new(mr.outputs[0], mix.inputs["Factor"])
    mix.inputs[6].default_value = (0.20, 0.42, 0.12, 1); mix.inputs[7].default_value = (0.025, 0.11, 0.03, 1)
    mul = nodo(nt, "ShaderNodeMix", (0, 0)); mul.data_type = "RGBA"; mul.blend_type = "OVERLAY"; mul.inputs["Factor"].default_value = 0.35
    nt.links.new(mix.outputs[2], mul.inputs[6]); nt.links.new(det.outputs["Color"], mul.inputs[7])
    nt.links.new(mul.outputs[2], entrada(b, "Base Color"))
    entrada(b, "Roughness").default_value = 0.32
    entrada(b, "Coat Weight").default_value = 0.35; entrada(b, "Coat Roughness").default_value = 0.18
    fine = nodo(nt, "ShaderNodeTexNoise", (-200, -400)); fine.inputs["Scale"].default_value = 140; fine.inputs["Detail"].default_value = 3
    nt.links.new(at.outputs["Vector"], fine.inputs[0])
    bump = nodo(nt, "ShaderNodeBump", (300, -400)); bump.inputs["Strength"].default_value = 0.06
    nt.links.new(fine.outputs["Fac"], bump.inputs["Height"]); nt.links.new(bump.outputs[0], entrada(b, "Normal"))
    return m


def mat_interior():
    m, nt, b = material_base("SandiaInterior")
    at = nodo(nt, "ShaderNodeAttribute", (-1700, 0)); at.attribute_name = "pos0"
    d = _radial(nt, at)
    # pulpa: rojo intenso en el centro, rosado hacia la corteza
    rmp = nodo(nt, "ShaderNodeValToRGB", (-300, 400)); e = rmp.color_ramp.elements
    e[0].position = 0.0; e[0].color = (0.55, 0.0, 0.012, 1)
    e[1].position = 0.80; e[1].color = (0.80, 0.012, 0.03, 1)
    e2 = e.new(0.865); e2.color = (0.95, 0.40, 0.32, 1)     # transición a blanco
    e3 = e.new(0.895); e3.color = (0.93, 0.95, 0.78, 1)    # capa blanca
    e4 = e.new(0.935); e4.color = (0.62, 0.80, 0.38, 1)    # verde claro
    e5 = e.new(0.965); e5.color = (0.06, 0.22, 0.05, 1)    # verde oscuro (piel)
    nt.links.new(d.outputs[0], rmp.inputs[0])
    # granulado jugoso de la pulpa
    vg = nodo(nt, "ShaderNodeTexVoronoi", (-900, -100)); vg.inputs["Scale"].default_value = 38
    nt.links.new(at.outputs["Vector"], vg.inputs[0])
    gr = nodo(nt, "ShaderNodeMix", (-50, 300)); gr.data_type = "RGBA"; gr.blend_type = "MULTIPLY"; gr.inputs["Factor"].default_value = 0.18
    nt.links.new(rmp.outputs[0], gr.inputs[6]); nt.links.new(vg.outputs["Color"], gr.inputs[7])
    # semillas: voronoi en coordenadas (ángulo, radio) -> anillo de semillas en d ~ 0.45-0.7
    sep = nodo(nt, "ShaderNodeSeparateXYZ", (-1500, -400)); nt.links.new(at.outputs["Vector"], sep.inputs[0])
    sv = nodo(nt, "ShaderNodeTexVoronoi", (-900, -400)); sv.inputs["Scale"].default_value = 6.0; sv.inputs["Randomness"].default_value = 0.8
    nt.links.new(at.outputs["Vector"], sv.inputs[0])
    seedsz = nodo(nt, "ShaderNodeMapRange", (-650, -400)); seedsz.inputs[1].default_value = 0.34; seedsz.inputs[2].default_value = 0.27
    nt.links.new(sv.outputs["Distance"], seedsz.inputs[0])
    band = nodo(nt, "ShaderNodeMapRange", (-650, -650)); band.inputs[1].default_value = 0.28; band.inputs[2].default_value = 0.36
    nt.links.new(d.outputs[0], band.inputs[0])
    band2 = nodo(nt, "ShaderNodeMapRange", (-650, -850)); band2.inputs[1].default_value = 0.74; band2.inputs[2].default_value = 0.68
    nt.links.new(d.outputs[0], band2.inputs[0])
    bm1 = nodo(nt, "ShaderNodeMath", (-450, -700), operation="MULTIPLY"); nt.links.new(band.outputs[0], bm1.inputs[0]); nt.links.new(band2.outputs[0], bm1.inputs[1])
    seed = nodo(nt, "ShaderNodeMath", (-300, -500), operation="MULTIPLY"); nt.links.new(seedsz.outputs[0], seed.inputs[0]); nt.links.new(bm1.outputs[0], seed.inputs[1])
    # selección aleatoria (no todas las celdas tienen semilla)
    sc = nodo(nt, "ShaderNodeSeparateColor", (-650, -1050)); nt.links.new(sv.outputs["Color"], sc.inputs[0])
    gt = nodo(nt, "ShaderNodeMath", (-450, -1050), operation="GREATER_THAN"); gt.inputs[1].default_value = 0.25
    nt.links.new(sc.outputs[0], gt.inputs[0])
    seedf = nodo(nt, "ShaderNodeMath", (-150, -600), operation="MULTIPLY"); nt.links.new(seed.outputs[0], seedf.inputs[0]); nt.links.new(gt.outputs[0], seedf.inputs[1])
    col = nodo(nt, "ShaderNodeMix", (150, 200)); col.data_type = "RGBA"
    nt.links.new(seedf.outputs[0], col.inputs["Factor"]); nt.links.new(gr.outputs[2], col.inputs[6]); col.inputs[7].default_value = (0.012, 0.008, 0.006, 1)
    nt.links.new(col.outputs[2], entrada(b, "Base Color"))
    # pulpa muy brillante y translúcida (jugosa); la corteza menos
    flesh = nodo(nt, "ShaderNodeMapRange", (-300, 100)); flesh.inputs[1].default_value = 0.88; flesh.inputs[2].default_value = 0.86
    nt.links.new(d.outputs[0], flesh.inputs[0])
    rough = nodo(nt, "ShaderNodeMapRange", (200, -200)); rough.inputs[3].default_value = 0.5; rough.inputs[4].default_value = 0.16
    nt.links.new(flesh.outputs[0], rough.inputs[0]); nt.links.new(rough.outputs[0], entrada(b, "Roughness"))
    ssw = nodo(nt, "ShaderNodeMath", (300, 0), operation="MULTIPLY"); ssw.inputs[1].default_value = 0.35
    nt.links.new(flesh.outputs[0], ssw.inputs[0]); nt.links.new(ssw.outputs[0], entrada(b, "Subsurface Weight"))
    entrada(b, "Subsurface Radius").default_value = (0.9, 0.12, 0.1)
    try:
        entrada(b, "Subsurface Scale").default_value = 0.05
    except KeyError:
        pass
    cw = nodo(nt, "ShaderNodeMath", (300, 100), operation="MULTIPLY"); cw.inputs[1].default_value = 0.4
    nt.links.new(flesh.outputs[0], cw.inputs[0]); nt.links.new(cw.outputs[0], entrada(b, "Coat Weight")); entrada(b, "Coat Roughness").default_value = 0.1
    # relieve: cristales de la pulpa + semillas en relieve
    bh = nodo(nt, "ShaderNodeMath", (300, -700), operation="MULTIPLY_ADD"); bh.inputs[1].default_value = 0.6
    nt.links.new(vg.outputs["Distance"], bh.inputs[0]); nt.links.new(seedf.outputs[0], bh.inputs[2])
    bump = nodo(nt, "ShaderNodeBump", (500, -700)); bump.inputs["Strength"].default_value = 0.45; bump.inputs["Distance"].default_value = 0.012
    nt.links.new(bh.outputs[0], bump.inputs["Height"]); nt.links.new(bump.outputs[0], entrada(b, "Normal"))
    return m


def crear(cfg):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=160, ring_count=96, radius=1.0)
    o = bpy.context.active_object; o.name = "Fruta"
    me = o.data
    rnd = random.Random(cfg.get("seed", 5))
    off = Vector((rnd.random() * 10, rnd.random() * 10, rnd.random() * 10))
    for v in me.vertices:
        p = v.co.copy()
        # esfera con polos en X (eje largo)
        q = Vector((p.z, p.x, p.y))
        bulto = 1 + 0.025 * noise.noise(q * 1.3 + off) + 0.006 * noise.noise(q * 5 + off)
        x = q.x * LARGO * bulto
        y = q.y * RADIO * bulto
        z = q.z * RADIO * bulto
        if z < -0.62 * RADIO:                     # apoyo algo aplanado
            z = -0.62 * RADIO + (z + 0.62 * RADIO) * 0.35
        v.co = Vector((x, y, z))
    at = me.attributes.new("pos0", "FLOAT_VECTOR", "POINT")
    for i, v in enumerate(me.vertices):
        at.data[i].vector = v.co
    for p in me.polygons:
        p.use_smooth = True
    me.materials.append(mat_piel())
    me.materials.append(mat_interior())
    zmin = min(v.co.z for v in me.vertices)
    o.location = (0, 0, -zmin)
    return o


def cortes(n=36):
    """Posiciones x de los cortes (de -X a +X). Se corta desde la punta derecha
    hacia la izquierda y queda sin cortar el tercio izquierdo."""
    a, b = -LARGO * 0.40, LARGO * 0.86
    return [a + i * (b - a) / (n - 1) for i in range(n)]
