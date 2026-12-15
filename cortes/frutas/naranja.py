"""Naranja gigante: piel naranja con poros; dentro, gajos en estrella con
vesículas brillantes, membranas y anillo blanco (albedo)."""
import bpy
from escena import material_base, nodo, entrada
from frutas.base_fruta import radial, angulo, crear_elipsoide, cortes_rango

NOMBRE = "Orange"
LARGO, RADIO = 1.12, 1.05


def mat_piel():
    m, nt, b = material_base("NaranjaPiel")
    at = nodo(nt, "ShaderNodeAttribute", (-1300, 0)); at.attribute_name = "pos0"
    nz = nodo(nt, "ShaderNodeTexNoise", (-1000, 100)); nz.inputs["Scale"].default_value = 2; nz.inputs["Detail"].default_value = 4
    nt.links.new(at.outputs["Vector"], nz.inputs[0])
    rp = nodo(nt, "ShaderNodeValToRGB", (-750, 100)); e = rp.color_ramp.elements
    e[0].position = 0.35; e[0].color = (0.72, 0.13, 0.004, 1); e[1].position = 0.75; e[1].color = (0.90, 0.26, 0.008, 1)
    nt.links.new(nz.outputs["Fac"], rp.inputs[0]); nt.links.new(rp.outputs[0], entrada(b, "Base Color"))
    entrada(b, "Roughness").default_value = 0.38
    entrada(b, "Coat Weight").default_value = 0.3; entrada(b, "Coat Roughness").default_value = 0.25
    vo = nodo(nt, "ShaderNodeTexVoronoi", (-700, -250)); vo.inputs["Scale"].default_value = 90
    nt.links.new(at.outputs["Vector"], vo.inputs[0])
    bump = nodo(nt, "ShaderNodeBump", (200, -300)); bump.inputs["Strength"].default_value = 0.3; bump.invert = True
    nt.links.new(vo.outputs["Distance"], bump.inputs["Height"]); nt.links.new(bump.outputs[0], entrada(b, "Normal"))
    return m


def mat_interior():
    m, nt, b = material_base("NaranjaInterior")
    at = nodo(nt, "ShaderNodeAttribute", (-1700, 0)); at.attribute_name = "pos0"
    d, sep = radial(nt, at, LARGO, RADIO)
    ang = angulo(nt, sep)
    # gajos: 11 sectores -> distancia al borde del sector
    k = nodo(nt, "ShaderNodeMath", (-1000, -900), operation="MULTIPLY"); k.inputs[1].default_value = 11 / 6.28318
    nt.links.new(ang.outputs[0], k.inputs[0])
    fr = nodo(nt, "ShaderNodeMath", (-850, -900), operation="FRACT"); nt.links.new(k.outputs[0], fr.inputs[0])
    pp = nodo(nt, "ShaderNodeMath", (-700, -900), operation="PINGPONG"); pp.inputs[1].default_value = 0.5
    nt.links.new(fr.outputs[0], pp.inputs[0])
    # anchura de la membrana en distancia lineal ~ ángulo * radio
    lin = nodo(nt, "ShaderNodeMath", (-550, -900), operation="MULTIPLY"); nt.links.new(pp.outputs[0], lin.inputs[0]); nt.links.new(d.outputs[0], lin.inputs[1])
    memb = nodo(nt, "ShaderNodeMapRange", (-400, -900)); memb.inputs[1].default_value = 0.008; memb.inputs[2].default_value = 0.02
    nt.links.new(lin.outputs[0], memb.inputs[0])
    # vesículas de zumo (voronoi alargado)
    vv = nodo(nt, "ShaderNodeTexVoronoi", (-900, -300)); vv.inputs["Scale"].default_value = 22
    nt.links.new(at.outputs["Vector"], vv.inputs[0])
    sc = nodo(nt, "ShaderNodeSeparateColor", (-700, -300)); nt.links.new(vv.outputs["Color"], sc.inputs[0])
    rp = nodo(nt, "ShaderNodeValToRGB", (-500, -300)); e = rp.color_ramp.elements
    e[0].color = (0.80, 0.14, 0.0, 1); e[1].color = (0.95, 0.30, 0.004, 1)
    nt.links.new(sc.outputs[0], rp.inputs[0])
    ve = nodo(nt, "ShaderNodeTexVoronoi", (-900, -600)); ve.feature = "DISTANCE_TO_EDGE"; ve.inputs["Scale"].default_value = 22
    nt.links.new(at.outputs["Vector"], ve.inputs[0])
    vem = nodo(nt, "ShaderNodeMapRange", (-700, -600)); vem.inputs[1].default_value = 0.0; vem.inputs[2].default_value = 0.12
    nt.links.new(ve.outputs["Distance"], vem.inputs[0])
    cv = nodo(nt, "ShaderNodeMix", (-300, -300)); cv.data_type = "RGBA"
    nt.links.new(vem.outputs[0], cv.inputs["Factor"]); cv.inputs[6].default_value = (0.98, 0.50, 0.12, 1); nt.links.new(rp.outputs[0], cv.inputs[7])
    # membranas y centro blanco
    cm = nodo(nt, "ShaderNodeMix", (-100, -300)); cm.data_type = "RGBA"
    nt.links.new(memb.outputs[0], cm.inputs["Factor"]); cm.inputs[6].default_value = (1.0, 0.80, 0.55, 1); nt.links.new(cv.outputs[2], cm.inputs[7])
    cen = nodo(nt, "ShaderNodeMapRange", (-300, 200)); cen.inputs[1].default_value = 0.06; cen.inputs[2].default_value = 0.1
    nt.links.new(d.outputs[0], cen.inputs[0])
    cc = nodo(nt, "ShaderNodeMix", (100, -200)); cc.data_type = "RGBA"
    nt.links.new(cen.outputs[0], cc.inputs["Factor"]); cc.inputs[6].default_value = (1.0, 0.9, 0.7, 1); nt.links.new(cm.outputs[2], cc.inputs[7])
    rp2 = nodo(nt, "ShaderNodeValToRGB", (-300, 500)); e = rp2.color_ramp.elements
    e[0].position = 0.86; e[0].color = (0, 0, 0, 1); e[1].position = 0.875; e[1].color = (1, 1, 1, 1)
    nt.links.new(d.outputs[0], rp2.inputs[0])
    alb = nodo(nt, "ShaderNodeMix", (300, -100)); alb.data_type = "RGBA"
    nt.links.new(rp2.outputs[0], alb.inputs["Factor"]); nt.links.new(cc.outputs[2], alb.inputs[6]); alb.inputs[7].default_value = (1.0, 0.92, 0.75, 1)
    sk = nodo(nt, "ShaderNodeMapRange", (-300, 700)); sk.inputs[1].default_value = 0.955; sk.inputs[2].default_value = 0.965
    nt.links.new(d.outputs[0], sk.inputs[0])
    fin = nodo(nt, "ShaderNodeMix", (500, -100)); fin.data_type = "RGBA"
    nt.links.new(sk.outputs[0], fin.inputs["Factor"]); nt.links.new(alb.outputs[2], fin.inputs[6]); fin.inputs[7].default_value = (0.95, 0.35, 0.02, 1)
    nt.links.new(fin.outputs[2], entrada(b, "Base Color"))
    juicy = nodo(nt, "ShaderNodeMath", (300, -500), operation="MULTIPLY")
    inv = nodo(nt, "ShaderNodeMath", (100, -600), operation="SUBTRACT"); inv.inputs[0].default_value = 1.0
    nt.links.new(rp2.outputs[0], inv.inputs[1])
    nt.links.new(memb.outputs[0], juicy.inputs[0]); nt.links.new(inv.outputs[0], juicy.inputs[1])
    rough = nodo(nt, "ShaderNodeMapRange", (500, -500)); rough.inputs[3].default_value = 0.55; rough.inputs[4].default_value = 0.1
    nt.links.new(juicy.outputs[0], rough.inputs[0]); nt.links.new(rough.outputs[0], entrada(b, "Roughness"))
    cw = nodo(nt, "ShaderNodeMath", (500, -650), operation="MULTIPLY"); cw.inputs[1].default_value = 0.6
    nt.links.new(juicy.outputs[0], cw.inputs[0]); nt.links.new(cw.outputs[0], entrada(b, "Coat Weight")); entrada(b, "Coat Roughness").default_value = 0.06
    bh = nodo(nt, "ShaderNodeMath", (300, -800), operation="POWER"); bh.inputs[1].default_value = 0.5
    nt.links.new(ve.outputs["Distance"], bh.inputs[0])
    bump = nodo(nt, "ShaderNodeBump", (600, -800)); bump.inputs["Strength"].default_value = 0.4; bump.inputs["Distance"].default_value = 0.01
    nt.links.new(bh.outputs[0], bump.inputs["Height"]); nt.links.new(bump.outputs[0], entrada(b, "Normal"))
    return m


def crear(cfg):
    return crear_elipsoide(cfg, LARGO, RADIO, mat_piel, mat_interior, bulto=0.015, aplanar=0.75, puntas=0.95)


def cortes(n=34):
    return cortes_rango(LARGO, n, -0.35, 0.86)
