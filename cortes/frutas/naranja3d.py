"""Naranja gigante fotorrealista (según foto de referencia).

Partes que se cortan de verdad:
  piel   cáscara con grosor: flavedo naranja con poros + albedo blanco; en el
         corte aparece el anillo (naranja fino por fuera, blanco por dentro)
  pulpa  sólido interior con material volumétrico: gajos, membranas blancas,
         vesículas de zumo alargadas hacia el centro, estrella blanca central
Decoración: hojas verdes brillantes y tabla redonda de madera.
"""
import math
import random

import bmesh
import bpy
from mathutils import Vector, noise

from escena import material_base, nodo, entrada

NOMBRE = "Orange"
X_CORONA = None          # el tallo queda en el extremo sin cortar
LARGO = 1.0
RADIO = 1.0
APLASTE = 0.94
GROSOR_PIEL = 0.085
N_GAJOS = 11


# ------------------------------------------------------------------ materiales
def mat_piel():
    """Flavedo: naranja intenso, poros hundidos (glándulas de aceite) que brillan."""
    m, nt, b = material_base("NaranjaPiel3D")
    at = nodo(nt, "ShaderNodeAttribute", (-1500, 0)); at.attribute_name = "pos0"
    nz = nodo(nt, "ShaderNodeTexNoise", (-1200, 250)); nz.inputs["Scale"].default_value = 2.2; nz.inputs["Detail"].default_value = 6
    nt.links.new(at.outputs["Vector"], nz.inputs[0])
    rp = nodo(nt, "ShaderNodeValToRGB", (-950, 250)); e = rp.color_ramp.elements
    e[0].position = 0.3; e[0].color = (0.86, 0.14, 0.0, 1)
    e[1].position = 0.75; e[1].color = (0.97, 0.235, 0.0, 1)
    nt.links.new(nz.outputs["Fac"], rp.inputs[0])
    po = nodo(nt, "ShaderNodeTexVoronoi", (-1200, -150)); po.inputs["Scale"].default_value = 70; po.inputs["Randomness"].default_value = 0.9
    nt.links.new(at.outputs["Vector"], po.inputs[0])
    po2 = nodo(nt, "ShaderNodeTexVoronoi", (-1200, -400)); po2.inputs["Scale"].default_value = 160
    nt.links.new(at.outputs["Vector"], po2.inputs[0])
    # el fondo del poro es algo más oscuro
    dk = nodo(nt, "ShaderNodeMapRange", (-950, -150)); dk.inputs[1].default_value = 0.0; dk.inputs[2].default_value = 0.35
    dk.inputs[3].default_value = 0.82; dk.inputs[4].default_value = 1.0
    nt.links.new(po.outputs["Distance"], dk.inputs[0])
    mul = nodo(nt, "ShaderNodeMix", (-700, 150)); mul.data_type = "RGBA"; mul.blend_type = "MULTIPLY"; mul.inputs["Factor"].default_value = 1.0
    nt.links.new(rp.outputs[0], mul.inputs[6])
    cc = nodo(nt, "ShaderNodeCombineColor", (-800, -50))
    for k in range(3):
        nt.links.new(dk.outputs[0], cc.inputs[k])
    nt.links.new(cc.outputs[0], mul.inputs[7])
    nt.links.new(mul.outputs[2], entrada(b, "Base Color"))
    entrada(b, "Roughness").default_value = 0.36
    entrada(b, "Coat Weight").default_value = 0.22; entrada(b, "Coat Roughness").default_value = 0.32
    entrada(b, "Subsurface Weight").default_value = 0.05; entrada(b, "Subsurface Radius").default_value = (1, 0.4, 0.1)
    try:
        entrada(b, "Subsurface Scale").default_value = 0.02
    except KeyError:
        pass
    hb = nodo(nt, "ShaderNodeMath", (-400, -300), operation="MULTIPLY_ADD"); hb.inputs[1].default_value = 0.35
    nt.links.new(po2.outputs["Distance"], hb.inputs[0]); nt.links.new(po.outputs["Distance"], hb.inputs[2])
    bump = nodo(nt, "ShaderNodeBump", (-100, -300)); bump.inputs["Strength"].default_value = 0.9; bump.inputs["Distance"].default_value = 0.014
    nt.links.new(hb.outputs[0], bump.inputs["Height"]); nt.links.new(bump.outputs[0], entrada(b, "Normal"))
    return m


def _radial(nt, at, loc=(-1500, 300)):
    """Distancia al eje X normalizada por el radio local (0 centro, 1 piel) y ángulo."""
    sep = nodo(nt, "ShaderNodeSeparateXYZ", loc); nt.links.new(at.outputs["Vector"], sep.inputs[0])
    comb = nodo(nt, "ShaderNodeCombineXYZ", (loc[0] + 150, loc[1]))
    nt.links.new(sep.outputs[1], comb.inputs[1])
    zz = nodo(nt, "ShaderNodeMath", (loc[0] + 150, loc[1] - 120), operation="DIVIDE"); zz.inputs[1].default_value = APLASTE
    nt.links.new(sep.outputs[2], zz.inputs[0]); nt.links.new(zz.outputs[0], comb.inputs[2])
    ln = nodo(nt, "ShaderNodeVectorMath", (loc[0] + 300, loc[1]), operation="LENGTH"); nt.links.new(comb.outputs[0], ln.inputs[0])
    # radio local de la sección en x: sqrt(1 - x^2)
    sq = nodo(nt, "ShaderNodeMath", (loc[0] + 150, loc[1] - 260), operation="MULTIPLY"); nt.links.new(sep.outputs[0], sq.inputs[0]); nt.links.new(sep.outputs[0], sq.inputs[1])
    one = nodo(nt, "ShaderNodeMath", (loc[0] + 300, loc[1] - 260), operation="SUBTRACT"); one.inputs[0].default_value = 1.0; nt.links.new(sq.outputs[0], one.inputs[1])
    rt = nodo(nt, "ShaderNodeMath", (loc[0] + 450, loc[1] - 260), operation="SQRT"); nt.links.new(one.outputs[0], rt.inputs[0])
    mx = nodo(nt, "ShaderNodeMath", (loc[0] + 600, loc[1] - 260), operation="MAXIMUM"); mx.inputs[1].default_value = 0.05; nt.links.new(rt.outputs[0], mx.inputs[0])
    d = nodo(nt, "ShaderNodeMath", (loc[0] + 750, loc[1]), operation="DIVIDE"); nt.links.new(ln.outputs["Value"], d.inputs[0]); nt.links.new(mx.outputs[0], d.inputs[1])
    ang = nodo(nt, "ShaderNodeMath", (loc[0] + 300, loc[1] - 450), operation="ARCTAN2")
    nt.links.new(zz.outputs[0], ang.inputs[0]); nt.links.new(sep.outputs[1], ang.inputs[1])
    return d, ang, sep


def mat_anillo():
    """Cara cortada de la cáscara: flavedo naranja fino por fuera, albedo blanco por dentro."""
    m, nt, b = material_base("NaranjaAnillo")
    at = nodo(nt, "ShaderNodeAttribute", (-1700, 0)); at.attribute_name = "pos0"
    d, ang, sep = _radial(nt, at)
    rp = nodo(nt, "ShaderNodeValToRGB", (-400, 200)); e = rp.color_ramp.elements
    e[0].position = 0.90; e[0].color = (0.97, 0.90, 0.72, 1)
    e[1].position = 0.955; e[1].color = (0.95, 0.80, 0.50, 1)
    x = e.new(0.97); x.color = (0.92, 0.40, 0.02, 1)
    nt.links.new(d.outputs[0], rp.inputs[0])
    nz = nodo(nt, "ShaderNodeTexNoise", (-700, -100)); nz.inputs["Scale"].default_value = 40; nz.inputs["Detail"].default_value = 5
    nt.links.new(at.outputs["Vector"], nz.inputs[0])
    mul = nodo(nt, "ShaderNodeMix", (-150, 150)); mul.data_type = "RGBA"; mul.blend_type = "MULTIPLY"; mul.inputs["Factor"].default_value = 0.12
    nt.links.new(rp.outputs[0], mul.inputs[6]); nt.links.new(nz.outputs["Color"], mul.inputs[7])
    nt.links.new(mul.outputs[2], entrada(b, "Base Color"))
    entrada(b, "Roughness").default_value = 0.42
    entrada(b, "Subsurface Weight").default_value = 0.45; entrada(b, "Subsurface Radius").default_value = (1, 0.85, 0.6)
    try:
        entrada(b, "Subsurface Scale").default_value = 0.02
    except KeyError:
        pass
    entrada(b, "Coat Weight").default_value = 0.35; entrada(b, "Coat Roughness").default_value = 0.08
    bump = nodo(nt, "ShaderNodeBump", (200, -300)); bump.inputs["Strength"].default_value = 0.2
    nt.links.new(nz.outputs["Fac"], bump.inputs["Height"]); nt.links.new(bump.outputs[0], entrada(b, "Normal"))
    return m


def mat_pulpa():
    """Pulpa volumétrica: gajos con vesículas radiales, membranas y centro blanco."""
    m, nt, b = material_base("NaranjaPulpa3D")
    at = nodo(nt, "ShaderNodeAttribute", (-2000, 0)); at.attribute_name = "pos0"
    d, ang, sep = _radial(nt, at, (-1900, 400))
    # --- gajos: distancia al borde del sector (en ángulo), ligeramente ondulada
    nzw = nodo(nt, "ShaderNodeTexNoise", (-1500, -900)); nzw.inputs["Scale"].default_value = 2.5
    nt.links.new(at.outputs["Vector"], nzw.inputs[0])
    aw = nodo(nt, "ShaderNodeMath", (-1300, -800), operation="MULTIPLY_ADD"); aw.inputs[1].default_value = 0.18
    nt.links.new(nzw.outputs["Fac"], aw.inputs[0]); nt.links.new(ang.outputs[0], aw.inputs[2])
    k = nodo(nt, "ShaderNodeMath", (-1150, -800), operation="MULTIPLY"); k.inputs[1].default_value = N_GAJOS / (2 * math.pi)
    nt.links.new(aw.outputs[0], k.inputs[0])
    fr = nodo(nt, "ShaderNodeMath", (-1000, -800), operation="FRACT"); nt.links.new(k.outputs[0], fr.inputs[0])
    pp = nodo(nt, "ShaderNodeMath", (-850, -800), operation="PINGPONG"); pp.inputs[1].default_value = 0.5
    nt.links.new(fr.outputs[0], pp.inputs[0])
    lin = nodo(nt, "ShaderNodeMath", (-700, -800), operation="MULTIPLY"); nt.links.new(pp.outputs[0], lin.inputs[0]); nt.links.new(d.outputs[0], lin.inputs[1])
    memb = nodo(nt, "ShaderNodeMapRange", (-550, -800)); memb.inputs[1].default_value = 0.004; memb.inputs[2].default_value = 0.010
    nt.links.new(lin.outputs[0], memb.inputs[0])
    # --- vesículas: voronoi en coordenadas polares (alargadas hacia el centro)
    ca = nodo(nt, "ShaderNodeMath", (-1300, -300), operation="MULTIPLY"); ca.inputs[1].default_value = 9.0
    nt.links.new(aw.outputs[0], ca.inputs[0])
    cad = nodo(nt, "ShaderNodeMath", (-1150, -300), operation="MULTIPLY"); nt.links.new(ca.outputs[0], cad.inputs[0]); nt.links.new(d.outputs[0], cad.inputs[1])
    cd = nodo(nt, "ShaderNodeMath", (-1300, -450), operation="MULTIPLY"); cd.inputs[1].default_value = 4.2
    nt.links.new(d.outputs[0], cd.inputs[0])
    cx = nodo(nt, "ShaderNodeMath", (-1300, -600), operation="MULTIPLY"); cx.inputs[1].default_value = 14.0
    nt.links.new(sep.outputs[0], cx.inputs[0])
    vc = nodo(nt, "ShaderNodeCombineXYZ", (-1000, -450))
    nt.links.new(cad.outputs[0], vc.inputs[0]); nt.links.new(cd.outputs[0], vc.inputs[1]); nt.links.new(cx.outputs[0], vc.inputs[2])
    vv = nodo(nt, "ShaderNodeTexVoronoi", (-800, -300)); vv.inputs["Scale"].default_value = 4.0; vv.inputs["Randomness"].default_value = 0.8
    nt.links.new(vc.outputs[0], vv.inputs[0])
    ve = nodo(nt, "ShaderNodeTexVoronoi", (-800, -550)); ve.feature = "DISTANCE_TO_EDGE"; ve.inputs["Scale"].default_value = 4.0; ve.inputs["Randomness"].default_value = 0.8
    nt.links.new(vc.outputs[0], ve.inputs[0])
    scv = nodo(nt, "ShaderNodeSeparateColor", (-600, -300)); nt.links.new(vv.outputs["Color"], scv.inputs[0])
    rv = nodo(nt, "ShaderNodeValToRGB", (-450, -300)); e = rv.color_ramp.elements
    e[0].color = (0.86, 0.12, 0.0, 1); e[1].color = (1.0, 0.26, 0.0, 1)
    nt.links.new(scv.outputs[0], rv.inputs[0])
    # profundidad del zumo: más oscuro/saturado hacia fuera del gajo
    prof = nodo(nt, "ShaderNodeMapRange", (-600, 0)); prof.inputs[1].default_value = 0.1; prof.inputs[2].default_value = 0.85
    prof.inputs[3].default_value = 1.15; prof.inputs[4].default_value = 0.88
    nt.links.new(d.outputs[0], prof.inputs[0])
    pc = nodo(nt, "ShaderNodeCombineColor", (-450, 0))
    for i in range(3):
        nt.links.new(prof.outputs[0], pc.inputs[i])
    rv2 = nodo(nt, "ShaderNodeMix", (-250, -200)); rv2.data_type = "RGBA"; rv2.blend_type = "MULTIPLY"; rv2.inputs["Factor"].default_value = 1.0
    nt.links.new(rv.outputs[0], rv2.inputs[6]); nt.links.new(pc.outputs[0], rv2.inputs[7])
    ve_m = nodo(nt, "ShaderNodeMapRange", (-600, -550)); ve_m.inputs[1].default_value = 0.0; ve_m.inputs[2].default_value = 0.06
    nt.links.new(ve.outputs["Distance"], ve_m.inputs[0])
    borde_ves = nodo(nt, "ShaderNodeMix", (-50, -250)); borde_ves.data_type = "RGBA"
    nt.links.new(ve_m.outputs[0], borde_ves.inputs["Factor"]); borde_ves.inputs[6].default_value = (1.0, 0.45, 0.08, 1); nt.links.new(rv2.outputs[2], borde_ves.inputs[7])
    # membranas entre gajos (blanco cremoso) y centro blanco en estrella
    cm = nodo(nt, "ShaderNodeMix", (150, -250)); cm.data_type = "RGBA"
    nt.links.new(memb.outputs[0], cm.inputs["Factor"]); cm.inputs[6].default_value = (0.98, 0.88, 0.66, 1); nt.links.new(borde_ves.outputs[2], cm.inputs[7])
    cen = nodo(nt, "ShaderNodeMapRange", (-200, 300)); cen.inputs[1].default_value = 0.07; cen.inputs[2].default_value = 0.11
    nt.links.new(d.outputs[0], cen.inputs[0])
    cc = nodo(nt, "ShaderNodeMix", (350, -150)); cc.data_type = "RGBA"
    nt.links.new(cen.outputs[0], cc.inputs["Factor"]); cc.inputs[6].default_value = (0.98, 0.93, 0.80, 1); nt.links.new(cm.outputs[2], cc.inputs[7])
    # capa de albedo interior pegada a la cáscara
    alb = nodo(nt, "ShaderNodeMapRange", (-200, 500)); alb.inputs[1].default_value = 0.885; alb.inputs[2].default_value = 0.9
    nt.links.new(d.outputs[0], alb.inputs[0])
    ca2 = nodo(nt, "ShaderNodeMix", (550, -100)); ca2.data_type = "RGBA"
    nt.links.new(alb.outputs[0], ca2.inputs["Factor"]); nt.links.new(cc.outputs[2], ca2.inputs[6]); ca2.inputs[7].default_value = (0.97, 0.90, 0.72, 1)
    nt.links.new(ca2.outputs[2], entrada(b, "Base Color"))
    # zumo: húmedo y translúcido en las vesículas; membranas más mates
    jug = nodo(nt, "ShaderNodeMath", (300, -500), operation="MULTIPLY")
    nt.links.new(memb.outputs[0], jug.inputs[0]); nt.links.new(cen.outputs[0], jug.inputs[1])
    jinv = nodo(nt, "ShaderNodeMath", (450, -650), operation="SUBTRACT"); jinv.inputs[0].default_value = 1.0; nt.links.new(alb.outputs[0], jinv.inputs[1])
    jug2 = nodo(nt, "ShaderNodeMath", (600, -500), operation="MULTIPLY"); nt.links.new(jug.outputs[0], jug2.inputs[0]); nt.links.new(jinv.outputs[0], jug2.inputs[1])
    rg = nodo(nt, "ShaderNodeMapRange", (750, -500)); rg.inputs[3].default_value = 0.45; rg.inputs[4].default_value = 0.10
    nt.links.new(jug2.outputs[0], rg.inputs[0]); nt.links.new(rg.outputs[0], entrada(b, "Roughness"))
    ss = nodo(nt, "ShaderNodeMath", (750, -650), operation="MULTIPLY"); ss.inputs[1].default_value = 0.6
    nt.links.new(jug2.outputs[0], ss.inputs[0]); nt.links.new(ss.outputs[0], entrada(b, "Subsurface Weight"))
    entrada(b, "Subsurface Radius").default_value = (1.0, 0.45, 0.08)
    try:
        entrada(b, "Subsurface Scale").default_value = 0.05
    except KeyError:
        pass
    cw = nodo(nt, "ShaderNodeMath", (750, -800), operation="MULTIPLY"); cw.inputs[1].default_value = 0.85
    nt.links.new(jug2.outputs[0], cw.inputs[0]); nt.links.new(cw.outputs[0], entrada(b, "Coat Weight"))
    entrada(b, "Coat Roughness").default_value = 0.04
    # relieve real de las vesículas (cúpulas) y surcos de las membranas
    hb1 = nodo(nt, "ShaderNodeMath", (600, -1000), operation="POWER"); hb1.inputs[1].default_value = 0.5
    nt.links.new(ve.outputs["Distance"], hb1.inputs[0])
    hb2 = nodo(nt, "ShaderNodeMath", (750, -1000), operation="MULTIPLY"); nt.links.new(hb1.outputs[0], hb2.inputs[0]); nt.links.new(memb.outputs[0], hb2.inputs[1])
    bump = nodo(nt, "ShaderNodeBump", (950, -1000)); bump.inputs["Strength"].default_value = 0.5; bump.inputs["Distance"].default_value = 0.012
    nt.links.new(hb2.outputs[0], bump.inputs["Height"]); nt.links.new(bump.outputs[0], entrada(b, "Normal"))
    return m


def mat_albedo_interior():
    m, nt, b = material_base("NaranjaAlbedo")
    entrada(b, "Base Color").default_value = (0.97, 0.90, 0.74, 1)
    entrada(b, "Roughness").default_value = 0.5
    entrada(b, "Subsurface Weight").default_value = 0.4; entrada(b, "Subsurface Radius").default_value = (1, 0.85, 0.6)
    return m


def mat_hoja():
    m, nt, b = material_base("Hoja")
    tc = nodo(nt, "ShaderNodeTexCoord", (-900, 0))
    sep = nodo(nt, "ShaderNodeSeparateXYZ", (-700, 0)); nt.links.new(tc.outputs["UV"], sep.inputs[0])
    nz = nodo(nt, "ShaderNodeTexNoise", (-700, 200)); nz.inputs["Scale"].default_value = 6
    nt.links.new(tc.outputs["UV"], nz.inputs[0])
    rp = nodo(nt, "ShaderNodeValToRGB", (-450, 200)); e = rp.color_ramp.elements
    e[0].color = (0.006, 0.035, 0.008, 1); e[1].color = (0.018, 0.085, 0.016, 1)
    nt.links.new(nz.outputs["Fac"], rp.inputs[0]); nt.links.new(rp.outputs[0], entrada(b, "Base Color"))
    entrada(b, "Roughness").default_value = 0.22
    entrada(b, "Coat Weight").default_value = 0.6; entrada(b, "Coat Roughness").default_value = 0.12
    entrada(b, "Subsurface Weight").default_value = 0.2; entrada(b, "Subsurface Radius").default_value = (0.3, 1.0, 0.2)
    # nervio central y nervios secundarios
    v = nodo(nt, "ShaderNodeMath", (-500, -200), operation="SUBTRACT"); v.inputs[1].default_value = 0.5; nt.links.new(sep.outputs[1], v.inputs[0])
    va = nodo(nt, "ShaderNodeMath", (-350, -200), operation="ABSOLUTE"); nt.links.new(v.outputs[0], va.inputs[0])
    nerv = nodo(nt, "ShaderNodeMapRange", (-200, -200)); nerv.inputs[1].default_value = 0.0; nerv.inputs[2].default_value = 0.03
    nt.links.new(va.outputs[0], nerv.inputs[0])
    sec = nodo(nt, "ShaderNodeMath", (-500, -400), operation="MULTIPLY_ADD"); sec.inputs[1].default_value = 1.6
    nt.links.new(va.outputs[0], sec.inputs[0]); nt.links.new(sep.outputs[0], sec.inputs[2])
    sm = nodo(nt, "ShaderNodeMath", (-350, -400), operation="MULTIPLY"); sm.inputs[1].default_value = 40
    nt.links.new(sec.outputs[0], sm.inputs[0])
    ss = nodo(nt, "ShaderNodeMath", (-200, -400), operation="SINE"); nt.links.new(sm.outputs[0], ss.inputs[0])
    hb = nodo(nt, "ShaderNodeMath", (0, -300), operation="MULTIPLY_ADD"); hb.inputs[1].default_value = 0.08
    nt.links.new(ss.outputs[0], hb.inputs[0]); nt.links.new(nerv.outputs[0], hb.inputs[2])
    bump = nodo(nt, "ShaderNodeBump", (200, -300)); bump.inputs["Strength"].default_value = 0.4
    nt.links.new(hb.outputs[0], bump.inputs["Height"]); nt.links.new(bump.outputs[0], entrada(b, "Normal"))
    return m


# ------------------------------------------------------------------ geometría
def forma(p, off):
    b = 1 + 0.012 * noise.noise(p * 1.5 + off)
    z = p.z * APLASTE
    if z < -0.7:
        z = -0.7 - (z + 0.7) * 0.5
    return Vector((p.x * RADIO * b, p.y * RADIO * b, z * RADIO * b))


def hoja(nombre, largo, mat, loc, rot, curva=0.25):
    """Hoja de naranjo: elíptica con punta, doblada por el nervio y arqueada."""
    nu, nv = 24, 10
    verts, caras, uvs = [], [], []
    for i in range(nu + 1):
        u = i / nu
        ancho = math.sin(math.pi * u) ** 0.75 * 0.24 * largo * (1 - 0.3 * u)
        for j in range(nv + 1):
            v = j / nv
            y = (v - 0.5) * 2 * ancho
            x = u * largo
            z = -abs(y) * 0.35 + curva * largo * math.sin(math.pi * u) * 0.5
            verts.append((x, y, z)); uvs.append((u, v))
    for i in range(nu):
        for j in range(nv):
            a = i * (nv + 1) + j
            caras.append([a, a + nv + 1, a + nv + 2, a + 1])
    me = bpy.data.meshes.new(nombre); me.from_pydata(verts, [], caras); me.update()
    uv = me.uv_layers.new(name="UVMap")
    for poly in me.polygons:
        for li in poly.loop_indices:
            uv.data[li].uv = uvs[me.loops[li].vertex_index]
    for p in me.polygons:
        p.use_smooth = True
    me.materials.append(mat)
    o = bpy.data.objects.new(nombre, me); bpy.context.collection.objects.link(o)
    o.location = loc; o.rotation_euler = rot
    s = o.modifiers.new("g", "SOLIDIFY"); s.thickness = 0.006
    return o


def decoracion(cfg, zsuelo=0.0):
    """Hojas sueltas y tabla redonda bajo la fruta (como en la foto de referencia)."""
    mh = mat_hoja()
    hoja("Hoja1", 1.7, mh, (0.4, -1.75, 0.02), (0, 0, math.radians(165)), 0.12)
    hoja("Hoja2", 1.5, mh, (1.25, -0.6, 0.02), (0, 0, math.radians(-60)), 0.15)
    hoja("Hoja3", 1.3, mh, (0.98, 0.05, 0.98), (math.radians(-10), math.radians(-40), math.radians(25)), 0.2)
    # tabla redonda de madera: su cara superior queda en z = 0; la mesa baja
    import escena as E
    mat = E.mat_madera_pbr("wood_table_001", 0.6) or E.mat_madera()
    try:
        nt = mat.node_tree
        nt.nodes["Hue/Saturation/Value"].inputs["Value"].default_value = 1.9
        nt.nodes["Hue/Saturation/Value"].inputs["Hue"].default_value = 0.52
        nt.nodes["Normal Map"].inputs["Strength"].default_value = 1.0
        mr = nt.nodes.new("ShaderNodeMath"); mr.operation = "MULTIPLY_ADD"; mr.inputs[1].default_value = 0.6; mr.inputs[2].default_value = 0.3
        tex_r = [n for n in nt.nodes if n.type == "TEX_IMAGE" and "Rough" in n.image.name][0]
        nt.links.new(tex_r.outputs["Color"], mr.inputs[0]); nt.links.new(mr.outputs[0], nt.nodes["Principled BSDF"].inputs["Roughness"])
    except Exception as ex:
        print("tabla: no se pudo ajustar", ex)
    bpy.ops.mesh.primitive_cylinder_add(vertices=128, radius=2.7, depth=0.14, location=(-0.6, 0.15, -0.07))
    tabla = bpy.context.active_object; tabla.name = "Tabla"; tabla.data.materials.append(mat)
    bv = tabla.modifiers.new("bev", "BEVEL"); bv.width = 0.03; bv.segments = 4
    bpy.ops.object.shade_smooth()
    mesa = bpy.data.objects.get("Mesa")
    if mesa:
        mesa.location.z -= 0.14
    return [tabla]


def crear_partes(cfg):
    rnd = random.Random(cfg.get("seed", 3))
    off = Vector((rnd.random() * 10, rnd.random() * 10, rnd.random() * 10))
    m_piel, m_anillo, m_pulpa, m_alb = mat_piel(), mat_anillo(), mat_pulpa(), mat_albedo_interior()
    bpy.ops.mesh.primitive_uv_sphere_add(segments=192, ring_count=110, radius=1.0)
    piel = bpy.context.active_object; piel.name = "Piel"
    for v in piel.data.vertices:
        p = v.co.normalized()
        q = Vector((p.z, p.x, p.y))         # polos en X: los cortes pasan perpendiculares al eje del tallo
        v.co = forma(Vector((q.x, q.y, q.z)), off)
    at = piel.data.attributes.new("pos0", "FLOAT_VECTOR", "POINT")
    for i, v in enumerate(piel.data.vertices):
        at.data[i].vector = v.co
    for p in piel.data.polygons:
        p.use_smooth = True
    piel.data.materials.append(m_piel); piel.data.materials.append(m_alb); piel.data.materials.append(m_anillo)
    sol = piel.modifiers.new("grosor", "SOLIDIFY"); sol.thickness = GROSOR_PIEL; sol.offset = -1
    sol.material_offset = 1; sol.material_offset_rim = 2
    bpy.context.view_layer.objects.active = piel
    bpy.ops.object.modifier_apply(modifier="grosor")
    zmin = min(v.co.z for v in piel.data.vertices)
    # pulpa: sólido interior
    bpy.ops.mesh.primitive_uv_sphere_add(segments=128, ring_count=72, radius=1.0)
    pul = bpy.context.active_object; pul.name = "Pulpa"
    k = (RADIO - GROSOR_PIEL) * 0.997
    for v in pul.data.vertices:
        p = v.co.normalized(); q = Vector((p.z, p.x, p.y))
        w = forma(q, off)
        v.co = w * (k / RADIO)
    at2 = pul.data.attributes.new("pos0", "FLOAT_VECTOR", "POINT")
    for i, v in enumerate(pul.data.vertices):
        at2.data[i].vector = v.co
    pul.data.materials.append(m_pulpa)
    bpy.ops.object.shade_smooth()
    for o in (piel, pul):
        o.location.z = -zmin
    decoracion(cfg)
    # ombligo del tallo (pequeño) en la punta derecha: queda en el resto sin cortar
    bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=8, radius=0.05, location=(RADIO * 0.995, 0, -zmin))
    tallo = bpy.context.active_object; tallo.name = "Tallo"; tallo.scale = (0.4, 1, 1)
    mt, ntt, bt = material_base("Tallo"); entrada(bt, "Base Color").default_value = (0.12, 0.16, 0.04, 1); entrada(bt, "Roughness").default_value = 0.6
    tallo.data.materials.append(mt)
    partes = [
        {"obj": piel, "eps": 0.0, "relleno": "anillo", "interior": False, "mat_tapa": 2},
        {"obj": pul, "eps": 0.0015, "relleno": "agujeros", "interior": True, "mat_tapa": 0},
    ]
    print("naranja3d lista")
    return partes, tallo


def cortes(n=40, a=-0.86, b=0.42):
    return [a + i * (b - a) / (n - 1) for i in range(n)]
