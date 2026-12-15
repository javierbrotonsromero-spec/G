"""Kiwi gigante: piel marrón aterciopelada; dentro, pulpa verde intensa con
rayos, corazón crema y un anillo de semillas negras."""
import bpy
from escena import material_base, nodo, entrada
from frutas.base_fruta import radial, angulo, crear_elipsoide, cortes_rango

NOMBRE = "Kiwi"
LARGO, RADIO = 1.30, 0.95


def mat_piel():
    m, nt, b = material_base("KiwiPiel")
    at = nodo(nt, "ShaderNodeAttribute", (-1300, 0)); at.attribute_name = "pos0"
    nz = nodo(nt, "ShaderNodeTexNoise", (-1000, 100)); nz.inputs["Scale"].default_value = 3; nz.inputs["Detail"].default_value = 6
    nt.links.new(at.outputs["Vector"], nz.inputs[0])
    rp = nodo(nt, "ShaderNodeValToRGB", (-750, 100)); e = rp.color_ramp.elements
    e[0].position = 0.3; e[0].color = (0.075, 0.038, 0.014, 1); e[1].position = 0.75; e[1].color = (0.20, 0.11, 0.045, 1)
    nt.links.new(nz.outputs["Fac"], rp.inputs[0]); nt.links.new(rp.outputs[0], entrada(b, "Base Color"))
    entrada(b, "Roughness").default_value = 0.85
    entrada(b, "Sheen Weight").default_value = 0.55; entrada(b, "Sheen Roughness").default_value = 0.45
    entrada(b, "Sheen Tint").default_value = (0.55, 0.40, 0.22, 1)
    fz = nodo(nt, "ShaderNodeTexNoise", (-700, -250)); fz.inputs["Scale"].default_value = 260; fz.inputs["Detail"].default_value = 2
    nt.links.new(at.outputs["Vector"], fz.inputs[0])
    bump = nodo(nt, "ShaderNodeBump", (200, -300)); bump.inputs["Strength"].default_value = 0.35
    nt.links.new(fz.outputs["Fac"], bump.inputs["Height"]); nt.links.new(bump.outputs[0], entrada(b, "Normal"))
    return m


def mat_interior():
    m, nt, b = material_base("KiwiInterior")
    at = nodo(nt, "ShaderNodeAttribute", (-1700, 0)); at.attribute_name = "pos0"
    d, sep = radial(nt, at, LARGO, RADIO)
    ang = angulo(nt, sep)
    # rayos: ondas en el ángulo, más finas hacia fuera
    rays = nodo(nt, "ShaderNodeMath", (-900, -900), operation="MULTIPLY"); rays.inputs[1].default_value = 60
    nt.links.new(ang.outputs[0], rays.inputs[0])
    nz = nodo(nt, "ShaderNodeTexNoise", (-1100, -1100)); nz.inputs["Scale"].default_value = 6
    nt.links.new(at.outputs["Vector"], nz.inputs[0])
    radd = nodo(nt, "ShaderNodeMath", (-750, -950), operation="MULTIPLY_ADD"); radd.inputs[1].default_value = 4.0
    nt.links.new(nz.outputs["Fac"], radd.inputs[0]); nt.links.new(rays.outputs[0], radd.inputs[2])
    sn = nodo(nt, "ShaderNodeMath", (-600, -950), operation="SINE"); nt.links.new(radd.outputs[0], sn.inputs[0])
    rmr = nodo(nt, "ShaderNodeMapRange", (-450, -950)); rmr.inputs[3].default_value = 0.85; rmr.inputs[4].default_value = 1.15
    nt.links.new(sn.outputs[0], rmr.inputs[0])
    rp = nodo(nt, "ShaderNodeValToRGB", (-450, 400)); e = rp.color_ramp.elements
    e[0].position = 0.0; e[0].color = (0.93, 0.90, 0.62, 1)          # corazón crema
    e[1].position = 0.17; e[1].color = (0.80, 0.86, 0.35, 1)
    e2 = e.new(0.24); e2.color = (0.30, 0.62, 0.035, 1)                # verde intenso
    e3 = e.new(0.90); e3.color = (0.36, 0.70, 0.06, 1)
    e4 = e.new(0.955); e4.color = (0.55, 0.62, 0.20, 1)
    e5 = e.new(0.975); e5.color = (0.25, 0.14, 0.06, 1)                # piel
    nt.links.new(d.outputs[0], rp.inputs[0])
    tono = nodo(nt, "ShaderNodeMix", (-200, 300)); tono.data_type = "RGBA"; tono.blend_type = "MULTIPLY"; tono.inputs["Factor"].default_value = 1.0
    nt.links.new(rp.outputs[0], tono.inputs[6])
    cr = nodo(nt, "ShaderNodeCombineColor", (-300, 100)); nt.links.new(rmr.outputs[0], cr.inputs[0]); nt.links.new(rmr.outputs[0], cr.inputs[1]); nt.links.new(rmr.outputs[0], cr.inputs[2])
    nt.links.new(cr.outputs[0], tono.inputs[7])
    # semillas en anillo (d 0.20-0.32)
    sv = nodo(nt, "ShaderNodeTexVoronoi", (-900, -300)); sv.inputs["Scale"].default_value = 26; sv.inputs["Randomness"].default_value = 0.9
    nt.links.new(at.outputs["Vector"], sv.inputs[0])
    ss = nodo(nt, "ShaderNodeMapRange", (-700, -300)); ss.inputs[1].default_value = 0.30; ss.inputs[2].default_value = 0.22
    nt.links.new(sv.outputs["Distance"], ss.inputs[0])
    b1 = nodo(nt, "ShaderNodeMapRange", (-700, -500)); b1.inputs[1].default_value = 0.18; b1.inputs[2].default_value = 0.21
    nt.links.new(d.outputs[0], b1.inputs[0])
    b2 = nodo(nt, "ShaderNodeMapRange", (-700, -650)); b2.inputs[1].default_value = 0.36; b2.inputs[2].default_value = 0.31
    nt.links.new(d.outputs[0], b2.inputs[0])
    bm = nodo(nt, "ShaderNodeMath", (-500, -550), operation="MULTIPLY"); nt.links.new(b1.outputs[0], bm.inputs[0]); nt.links.new(b2.outputs[0], bm.inputs[1])
    seed = nodo(nt, "ShaderNodeMath", (-350, -400), operation="MULTIPLY"); nt.links.new(ss.outputs[0], seed.inputs[0]); nt.links.new(bm.outputs[0], seed.inputs[1])
    col = nodo(nt, "ShaderNodeMix", (0, 200)); col.data_type = "RGBA"
    nt.links.new(seed.outputs[0], col.inputs["Factor"]); nt.links.new(tono.outputs[2], col.inputs[6]); col.inputs[7].default_value = (0.01, 0.008, 0.006, 1)
    nt.links.new(col.outputs[2], entrada(b, "Base Color"))
    flesh = nodo(nt, "ShaderNodeMapRange", (-300, -100)); flesh.inputs[1].default_value = 0.95; flesh.inputs[2].default_value = 0.93
    nt.links.new(d.outputs[0], flesh.inputs[0])
    rough = nodo(nt, "ShaderNodeMapRange", (200, -200)); rough.inputs[3].default_value = 0.6; rough.inputs[4].default_value = 0.14
    nt.links.new(flesh.outputs[0], rough.inputs[0]); nt.links.new(rough.outputs[0], entrada(b, "Roughness"))
    cw = nodo(nt, "ShaderNodeMath", (300, 100), operation="MULTIPLY"); cw.inputs[1].default_value = 0.45
    nt.links.new(flesh.outputs[0], cw.inputs[0]); nt.links.new(cw.outputs[0], entrada(b, "Coat Weight")); entrada(b, "Coat Roughness").default_value = 0.1
    bh = nodo(nt, "ShaderNodeMath", (300, -700), operation="MULTIPLY_ADD"); bh.inputs[1].default_value = 0.4
    nt.links.new(sn.outputs[0], bh.inputs[0]); nt.links.new(seed.outputs[0], bh.inputs[2])
    bump = nodo(nt, "ShaderNodeBump", (500, -700)); bump.inputs["Strength"].default_value = 0.3; bump.inputs["Distance"].default_value = 0.01
    nt.links.new(bh.outputs[0], bump.inputs["Height"]); nt.links.new(bump.outputs[0], entrada(b, "Normal"))
    return m


def crear(cfg):
    return crear_elipsoide(cfg, LARGO, RADIO, mat_piel, mat_interior, bulto=0.02, aplanar=0.7, puntas=0.85)


def cortes(n=36):
    return cortes_rango(LARGO, n)
