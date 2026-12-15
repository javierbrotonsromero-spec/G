"""Granada gigante: piel roja moteada con corona y un interior de granos (arilos)
rojos brillantes separados por membranas blancas y una corteza crema."""
import math
import random
import bmesh
import bpy
from mathutils import Vector, noise
from escena import material_base, nodo, entrada

NOMBRE = "Pomegranate"
RADIO = 1.0
APLASTE = 0.9           # altura relativa


def mat_piel():
    m, nt, b = material_base("GranadaPiel")
    tc = nodo(nt, "ShaderNodeAttribute", (-1300, 0)); tc.attribute_name = "pos0"
    nz = nodo(nt, "ShaderNodeTexNoise", (-1000, 200)); nz.inputs["Scale"].default_value = 2.2; nz.inputs["Detail"].default_value = 6
    nt.links.new(tc.outputs["Vector"], nz.inputs[0])
    ramp = nodo(nt, "ShaderNodeValToRGB", (-750, 200))
    e = ramp.color_ramp.elements
    e[0].position = 0.30; e[0].color = (0.28, 0.025, 0.02, 1)
    e[1].position = 0.75; e[1].color = (0.62, 0.10, 0.06, 1)
    e2 = e.new(0.88); e2.color = (0.70, 0.30, 0.14, 1)
    nt.links.new(nz.outputs["Fac"], ramp.inputs[0])
    # motas finas
    vor = nodo(nt, "ShaderNodeTexVoronoi", (-1000, -150)); vor.inputs["Scale"].default_value = 60
    nt.links.new(tc.outputs["Vector"], vor.inputs[0])
    mr = nodo(nt, "ShaderNodeMapRange", (-750, -150)); mr.inputs[1].default_value = 0.0; mr.inputs[2].default_value = 0.12
    mr.inputs[3].default_value = 0.55; mr.inputs[4].default_value = 1.0
    nt.links.new(vor.outputs["Distance"], mr.inputs[0])
    mul = nodo(nt, "ShaderNodeMix", (-450, 100)); mul.data_type = "RGBA"; mul.blend_type = "MULTIPLY"
    mul.inputs["Factor"].default_value = 1.0
    nt.links.new(ramp.outputs[0], mul.inputs[6]); nt.links.new(mr.outputs[0], mul.inputs[7])
    nt.links.new(mul.outputs[2], entrada(b, "Base Color"))
    entrada(b, "Roughness").default_value = 0.42
    entrada(b, "Coat Weight").default_value = 0.25
    entrada(b, "Coat Roughness").default_value = 0.25
    fine = nodo(nt, "ShaderNodeTexNoise", (-450, -300)); fine.inputs["Scale"].default_value = 90; fine.inputs["Detail"].default_value = 4
    nt.links.new(tc.outputs["Vector"], fine.inputs[0])
    bump = nodo(nt, "ShaderNodeBump", (200, -300)); bump.inputs["Strength"].default_value = 0.12
    nt.links.new(fine.outputs["Fac"], bump.inputs["Height"]); nt.links.new(bump.outputs[0], entrada(b, "Normal"))
    return m


def mat_interior():
    """Corte: corteza (piel fina + capa crema), membranas blancas y arilos rojos."""
    m, nt, b = material_base("GranadaInterior")
    at = nodo(nt, "ShaderNodeAttribute", (-1600, 0)); at.attribute_name = "pos0"
    # distancia normalizada al exterior (0 centro, 1 piel)
    sep = nodo(nt, "ShaderNodeSeparateXYZ", (-1400, 300)); nt.links.new(at.outputs["Vector"], sep.inputs[0])
    comb = nodo(nt, "ShaderNodeCombineXYZ", (-1250, 300))
    nt.links.new(sep.outputs[0], comb.inputs[0]); nt.links.new(sep.outputs[1], comb.inputs[1])
    divz = nodo(nt, "ShaderNodeMath", (-1300, 200), operation="DIVIDE"); divz.inputs[1].default_value = APLASTE
    nt.links.new(sep.outputs[2], divz.inputs[0]); nt.links.new(divz.outputs[0], comb.inputs[2])
    ln = nodo(nt, "ShaderNodeVectorMath", (-1100, 300), operation="LENGTH"); nt.links.new(comb.outputs[0], ln.inputs[0])
    # semillas: voronoi 3D
    vor = nodo(nt, "ShaderNodeTexVoronoi", (-1100, -100)); vor.inputs["Scale"].default_value = 15.0
    vor.inputs["Randomness"].default_value = 0.85
    nt.links.new(at.outputs["Vector"], vor.inputs[0])
    vore = nodo(nt, "ShaderNodeTexVoronoi", (-1100, -400)); vore.feature = "DISTANCE_TO_EDGE"; vore.inputs["Scale"].default_value = 15.0
    vore.inputs["Randomness"].default_value = 0.85
    nt.links.new(at.outputs["Vector"], vore.inputs[0])
    # cámaras/membranas grandes
    memb = nodo(nt, "ShaderNodeTexVoronoi", (-1100, -700)); memb.feature = "DISTANCE_TO_EDGE"; memb.inputs["Scale"].default_value = 2.4
    nwarp = nodo(nt, "ShaderNodeTexNoise", (-1350, -700)); nwarp.inputs["Scale"].default_value = 3
    mixw = nodo(nt, "ShaderNodeMix", (-1250, -700)); mixw.data_type = "VECTOR"; mixw.inputs["Factor"].default_value = 0.25
    nt.links.new(at.outputs["Vector"], nwarp.inputs[0]); nt.links.new(at.outputs["Vector"], mixw.inputs[4]); nt.links.new(nwarp.outputs["Color"], mixw.inputs[5])
    nt.links.new(mixw.outputs[1], memb.inputs[0])
    # color de cada arilo
    ramp = nodo(nt, "ShaderNodeValToRGB", (-800, -100))
    e = ramp.color_ramp.elements
    e[0].position = 0.0; e[0].color = (0.33, 0.005, 0.02, 1)
    e[1].position = 1.0; e[1].color = (0.80, 0.03, 0.07, 1)
    sepc = nodo(nt, "ShaderNodeSeparateColor", (-950, -100)); nt.links.new(vor.outputs["Color"], sepc.inputs[0])
    nt.links.new(sepc.outputs[0], ramp.inputs[0])
    # brillo interior del arilo (centro más claro)
    cen = nodo(nt, "ShaderNodeMapRange", (-800, -300)); cen.inputs[1].default_value = 0.0; cen.inputs[2].default_value = 0.35
    cen.inputs[3].default_value = 0.0; cen.inputs[4].default_value = 1.0
    nt.links.new(vore.outputs["Distance"], cen.inputs[0])
    aril = nodo(nt, "ShaderNodeMix", (-550, -150)); aril.data_type = "RGBA"; aril.blend_type = "SCREEN"
    nt.links.new(cen.outputs[0], aril.inputs["Factor"]); aril.inputs[6].default_value = (0, 0, 0, 1)
    nt.links.new(ramp.outputs[0], aril.inputs[6]); aril.inputs[7].default_value = (0.30, 0.02, 0.04, 1)
    # máscara de huecos entre arilos (color pulpa clara)
    gap = nodo(nt, "ShaderNodeMapRange", (-800, -500)); gap.inputs[1].default_value = 0.02; gap.inputs[2].default_value = 0.07
    nt.links.new(vore.outputs["Distance"], gap.inputs[0])
    pulpa = (0.86, 0.74, 0.62, 1)
    c1 = nodo(nt, "ShaderNodeMix", (-350, -150)); c1.data_type = "RGBA"
    nt.links.new(gap.outputs[0], c1.inputs["Factor"]); c1.inputs[6].default_value = pulpa; nt.links.new(aril.outputs[2], c1.inputs[7])
    # membranas blancas
    mm = nodo(nt, "ShaderNodeMapRange", (-800, -750)); mm.inputs[1].default_value = 0.012; mm.inputs[2].default_value = 0.03
    nt.links.new(memb.outputs["Distance"], mm.inputs[0])
    c2 = nodo(nt, "ShaderNodeMix", (-150, -150)); c2.data_type = "RGBA"
    nt.links.new(mm.outputs[0], c2.inputs["Factor"]); c2.inputs[6].default_value = (0.93, 0.86, 0.72, 1); nt.links.new(c1.outputs[2], c2.inputs[7])
    # corteza: 0.88-0.97 crema, >0.97 piel roja
    rk = nodo(nt, "ShaderNodeMapRange", (-800, 450)); rk.inputs[1].default_value = 0.865; rk.inputs[2].default_value = 0.88
    nt.links.new(ln.outputs["Value"], rk.inputs[0])
    c3 = nodo(nt, "ShaderNodeMix", (100, 0)); c3.data_type = "RGBA"
    nt.links.new(rk.outputs[0], c3.inputs["Factor"]); nt.links.new(c2.outputs[2], c3.inputs[6]); c3.inputs[7].default_value = (0.90, 0.78, 0.62, 1)
    rs = nodo(nt, "ShaderNodeMapRange", (-800, 650)); rs.inputs[1].default_value = 0.965; rs.inputs[2].default_value = 0.975
    nt.links.new(ln.outputs["Value"], rs.inputs[0])
    c4 = nodo(nt, "ShaderNodeMix", (300, 0)); c4.data_type = "RGBA"
    nt.links.new(rs.outputs[0], c4.inputs["Factor"]); nt.links.new(c3.outputs[2], c4.inputs[6]); c4.inputs[7].default_value = (0.45, 0.05, 0.03, 1)
    nt.links.new(c4.outputs[2], entrada(b, "Base Color"))
    # brillo: arilos muy brillantes (jugosos), pulpa mate
    seedmask = nodo(nt, "ShaderNodeMath", (-100, -450), operation="MULTIPLY")
    inv_gap = nodo(nt, "ShaderNodeMath", (-300, -450), operation="SUBTRACT"); inv_gap.inputs[0].default_value = 1.0
    nt.links.new(gap.outputs[0], inv_gap.inputs[1])
    inv_m = nodo(nt, "ShaderNodeMath", (-300, -600), operation="SUBTRACT"); inv_m.inputs[0].default_value = 1.0
    nt.links.new(mm.outputs[0], inv_m.inputs[1])
    nt.links.new(gap.outputs[0], seedmask.inputs[0]); nt.links.new(mm.outputs[0], seedmask.inputs[1])
    inv_r = nodo(nt, "ShaderNodeMath", (100, -600), operation="SUBTRACT"); inv_r.inputs[0].default_value = 1.0
    nt.links.new(rk.outputs[0], inv_r.inputs[1])
    seed2 = nodo(nt, "ShaderNodeMath", (250, -450), operation="MULTIPLY")
    nt.links.new(seedmask.outputs[0], seed2.inputs[0]); nt.links.new(inv_r.outputs[0], seed2.inputs[1])
    rough = nodo(nt, "ShaderNodeMapRange", (400, -450)); rough.inputs[3].default_value = 0.55; rough.inputs[4].default_value = 0.08
    nt.links.new(seed2.outputs[0], rough.inputs[0]); nt.links.new(rough.outputs[0], entrada(b, "Roughness"))
    nt.links.new(seed2.outputs[0], entrada(b, "Coat Weight"))
    entrada(b, "Coat Roughness").default_value = 0.05
    sss = entrada(b, "Subsurface Weight"); nt.links.new(seed2.outputs[0], sss)
    entrada(b, "Subsurface Radius").default_value = (0.6, 0.05, 0.05)
    try:
        entrada(b, "Subsurface Scale").default_value = 0.03
    except KeyError:
        pass
    # relieve: cúpula de cada arilo
    bh = nodo(nt, "ShaderNodeMath", (300, -800), operation="POWER"); bh.inputs[1].default_value = 0.5
    nt.links.new(vore.outputs["Distance"], bh.inputs[0])
    bump = nodo(nt, "ShaderNodeBump", (500, -800)); bump.inputs["Strength"].default_value = 0.35; bump.inputs["Distance"].default_value = 0.02
    nt.links.new(bh.outputs[0], bump.inputs["Height"]); nt.links.new(bump.outputs[0], entrada(b, "Normal"))
    return m


def mat_corona():
    m, nt, b = material_base("GranadaCorona")
    entrada(b, "Base Color").default_value = (0.30, 0.07, 0.04, 1)
    entrada(b, "Roughness").default_value = 0.6
    return m


def crear(cfg):
    """Devuelve la fruta entera (un objeto con mat 0 = piel, mat 1 = interior)."""
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=6, radius=RADIO)
    o = bpy.context.active_object; o.name = "Fruta"
    me = o.data
    rnd = random.Random(cfg.get("seed", 3))
    off = Vector((rnd.random() * 10, rnd.random() * 10, rnd.random() * 10))
    for v in me.vertices:
        p = v.co.normalized()
        phi = math.atan2(p.y, p.x)
        lobulo = 1 + 0.03 * math.cos(6 * phi) * (1 - abs(p.z))
        bulto = 1 + 0.035 * noise.noise(p * 1.6 + off) + 0.01 * noise.noise(p * 6 + off)
        r = RADIO * lobulo * bulto
        z = p.z * APLASTE
        if z < -0.55:                                  # base algo aplanada
            z = -0.55 - (z + 0.55) * 0.55
        if p.z > 0.93:                                 # hundimiento bajo la corona
            z -= (p.z - 0.93) * 0.9
        v.co = Vector((p.x * r, p.y * r, z * r))
    # atributo con la posición original (para texturas tras rebanar y mover)
    at = me.attributes.new("pos0", "FLOAT_VECTOR", "POINT")
    for i, v in enumerate(me.vertices):
        at.data[i].vector = v.co
    for p in me.polygons:
        p.use_smooth = True
    me.materials.append(mat_piel())
    me.materials.append(mat_interior())
    zmin = min(v.co.z for v in me.vertices)
    o.location = (0, 0, -zmin)
    # corona (objeto aparte que viaja con la rodaja central)
    bpy.ops.mesh.primitive_cone_add(vertices=12, radius1=0.16, radius2=0.11, depth=0.22)
    cor = bpy.context.active_object; cor.name = "Corona"
    for v in cor.data.vertices:
        if v.co.z > 0:
            ang = math.atan2(v.co.y, v.co.x)
            k = int(round(ang / (2 * math.pi / 12))) % 2
            v.co.x *= 1.0 + 0.6 * k; v.co.y *= 1.0 + 0.6 * k; v.co.z += 0.06 * k
    cor.data.materials.append(mat_corona())
    sol = cor.modifiers.new("sol", "SOLIDIFY"); sol.thickness = 0.015
    ztop = max(v.co.z for v in me.vertices)
    cor.location = (0, 0, -zmin + ztop + 0.04)
    bpy.ops.object.shade_smooth()
    o["corona"] = cor.name
    return o
