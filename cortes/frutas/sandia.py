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
    """Corteza realista: rayas oscuras de borde irregular sobre verde claro con venas,
    mancha amarilla de apoyo, acabado ceroso."""
    m, nt, b = material_base("SandiaPiel")
    at = nodo(nt, "ShaderNodeAttribute", (-1700, 0)); at.attribute_name = "pos0"
    sep = nodo(nt, "ShaderNodeSeparateXYZ", (-1500, 0)); nt.links.new(at.outputs["Vector"], sep.inputs[0])
    ang = nodo(nt, "ShaderNodeMath", (-1300, 0), operation="ARCTAN2")
    nt.links.new(sep.outputs[2], ang.inputs[0]); nt.links.new(sep.outputs[1], ang.inputs[1])
    nz = nodo(nt, "ShaderNodeTexNoise", (-1300, -250)); nz.inputs["Scale"].default_value = 2.2; nz.inputs["Detail"].default_value = 4
    nt.links.new(at.outputs["Vector"], nz.inputs[0])
    nf = nodo(nt, "ShaderNodeTexNoise", (-1300, -500)); nf.inputs["Scale"].default_value = 16; nf.inputs["Detail"].default_value = 8; nf.inputs["Roughness"].default_value = 0.65
    nt.links.new(at.outputs["Vector"], nf.inputs[0])
    w1 = nodo(nt, "ShaderNodeMath", (-1100, -100), operation="MULTIPLY_ADD"); w1.inputs[1].default_value = 0.9
    nt.links.new(nz.outputs["Fac"], w1.inputs[0]); nt.links.new(ang.outputs[0], w1.inputs[2])
    w2 = nodo(nt, "ShaderNodeMath", (-950, -100), operation="MULTIPLY_ADD"); w2.inputs[1].default_value = 0.22
    nt.links.new(nf.outputs["Fac"], w2.inputs[0]); nt.links.new(w1.outputs[0], w2.inputs[2])
    st = nodo(nt, "ShaderNodeMath", (-800, -100), operation="MULTIPLY"); st.inputs[1].default_value = 8.0
    nt.links.new(w2.outputs[0], st.inputs[0])
    sn = nodo(nt, "ShaderNodeMath", (-650, -100), operation="SINE"); nt.links.new(st.outputs[0], sn.inputs[0])
    mr = nodo(nt, "ShaderNodeMapRange", (-500, -100)); mr.inputs[1].default_value = 0.05; mr.inputs[2].default_value = 0.22
    nt.links.new(sn.outputs[0], mr.inputs[0])
    # venas oscuras en la zona clara (ruido "ridged")
    vn = nodo(nt, "ShaderNodeTexNoise", (-1100, -700)); vn.inputs["Scale"].default_value = 9; vn.inputs["Detail"].default_value = 6
    nt.links.new(at.outputs["Vector"], vn.inputs[0])
    rv = nodo(nt, "ShaderNodeMath", (-900, -700), operation="SUBTRACT"); rv.inputs[1].default_value = 0.5
    nt.links.new(vn.outputs["Fac"], rv.inputs[0])
    av = nodo(nt, "ShaderNodeMath", (-750, -700), operation="ABSOLUTE"); nt.links.new(rv.outputs[0], av.inputs[0])
    venas = nodo(nt, "ShaderNodeMapRange", (-600, -700)); venas.inputs[1].default_value = 0.0; venas.inputs[2].default_value = 0.05
    nt.links.new(av.outputs[0], venas.inputs[0])
    claro = nodo(nt, "ShaderNodeMix", (-400, -500)); claro.data_type = "RGBA"
    nt.links.new(venas.outputs[0], claro.inputs["Factor"]); claro.inputs[6].default_value = (0.10, 0.22, 0.06, 1); claro.inputs[7].default_value = (0.30, 0.46, 0.17, 1)
    oscuro = nodo(nt, "ShaderNodeMix", (-400, -250)); oscuro.data_type = "RGBA"; oscuro.blend_type = "MULTIPLY"; oscuro.inputs["Factor"].default_value = 0.35
    oscuro.inputs[6].default_value = (0.018, 0.075, 0.022, 1); nt.links.new(nf.outputs["Color"], oscuro.inputs[7])
    mix = nodo(nt, "ShaderNodeMix", (-200, -200)); mix.data_type = "RGBA"
    nt.links.new(mr.outputs[0], mix.inputs["Factor"]); nt.links.new(claro.outputs[2], mix.inputs[6]); nt.links.new(oscuro.outputs[2], mix.inputs[7])
    # mancha de apoyo (amarillenta) en la parte de abajo
    mz = nodo(nt, "ShaderNodeMapRange", (-500, 300)); mz.inputs[1].default_value = -0.55; mz.inputs[2].default_value = -0.78
    nt.links.new(sep.outputs[2], mz.inputs[0])
    mancha = nodo(nt, "ShaderNodeMix", (0, -100)); mancha.data_type = "RGBA"
    nt.links.new(mz.outputs[0], mancha.inputs["Factor"]); nt.links.new(mix.outputs[2], mancha.inputs[6]); mancha.inputs[7].default_value = (0.55, 0.52, 0.22, 1)
    nt.links.new(mancha.outputs[2], entrada(b, "Base Color"))
    rr = nodo(nt, "ShaderNodeMapRange", (0, -400)); rr.inputs[3].default_value = 0.32; rr.inputs[4].default_value = 0.5
    nt.links.new(nf.outputs["Fac"], rr.inputs[0]); nt.links.new(rr.outputs[0], entrada(b, "Roughness"))
    entrada(b, "Coat Weight").default_value = 0.18; entrada(b, "Coat Roughness").default_value = 0.3
    micro = nodo(nt, "ShaderNodeTexNoise", (0, -700)); micro.inputs["Scale"].default_value = 220; micro.inputs["Detail"].default_value = 2
    nt.links.new(at.outputs["Vector"], micro.inputs[0])
    hb = nodo(nt, "ShaderNodeMath", (200, -700), operation="MULTIPLY_ADD"); hb.inputs[1].default_value = 0.5
    nt.links.new(micro.outputs["Fac"], hb.inputs[0]); nt.links.new(nf.outputs["Fac"], hb.inputs[2])
    bump = nodo(nt, "ShaderNodeBump", (400, -700)); bump.inputs["Strength"].default_value = 0.08
    nt.links.new(hb.outputs[0], bump.inputs["Height"]); nt.links.new(bump.outputs[0], entrada(b, "Normal"))
    return m


def mat_interior():
    """Corte realista: pulpa cristalina húmeda y translúcida con degradado, corteza
    blanca y verde, y semillas en lágrima orientadas hacia fuera."""
    m, nt, b = material_base("SandiaInterior")
    at = nodo(nt, "ShaderNodeAttribute", (-1900, 0)); at.attribute_name = "pos0"
    d = _radial(nt, at, (-1700, 300))
    sep = nodo(nt, "ShaderNodeSeparateXYZ", (-1700, -600)); nt.links.new(at.outputs["Vector"], sep.inputs[0])
    ang = nodo(nt, "ShaderNodeMath", (-1500, -600), operation="ARCTAN2")
    nt.links.new(sep.outputs[2], ang.inputs[0]); nt.links.new(sep.outputs[1], ang.inputs[1])
    # degradado de color
    rmp = nodo(nt, "ShaderNodeValToRGB", (-500, 500)); e = rmp.color_ramp.elements
    e[0].position = 0.0; e[0].color = (0.50, 0.008, 0.020, 1)
    e[1].position = 0.70; e[1].color = (0.72, 0.035, 0.045, 1)
    for pos, col in [(0.83, (0.86, 0.20, 0.18, 1)), (0.875, (0.93, 0.62, 0.52, 1)), (0.90, (0.90, 0.90, 0.74, 1)),
                     (0.935, (0.72, 0.82, 0.50, 1)), (0.955, (0.32, 0.52, 0.18, 1)), (0.972, (0.03, 0.12, 0.035, 1))]:
        el = e.new(pos); el.color = col
    nt.links.new(d.outputs[0], rmp.inputs[0])
    # cristales de pulpa
    vg = nodo(nt, "ShaderNodeTexVoronoi", (-1100, 100)); vg.inputs["Scale"].default_value = 48; vg.inputs["Randomness"].default_value = 1.0
    nt.links.new(at.outputs["Vector"], vg.inputs[0])
    ve = nodo(nt, "ShaderNodeTexVoronoi", (-1100, -150)); ve.feature = "DISTANCE_TO_EDGE"; ve.inputs["Scale"].default_value = 48
    nt.links.new(at.outputs["Vector"], ve.inputs[0])
    cv = nodo(nt, "ShaderNodeMapRange", (-850, 100)); cv.inputs[3].default_value = 0.82; cv.inputs[4].default_value = 1.12
    scv = nodo(nt, "ShaderNodeSeparateColor", (-1000, 300)); nt.links.new(vg.outputs["Color"], scv.inputs[0]); nt.links.new(scv.outputs[0], cv.inputs[0])
    tone = nodo(nt, "ShaderNodeMix", (-250, 400)); tone.data_type = "RGBA"; tone.blend_type = "MULTIPLY"; tone.inputs["Factor"].default_value = 1.0
    cc = nodo(nt, "ShaderNodeCombineColor", (-450, 200))
    for k in range(3):
        nt.links.new(cv.outputs[0], cc.inputs[k])
    nt.links.new(rmp.outputs[0], tone.inputs[6]); nt.links.new(cc.outputs[0], tone.inputs[7])
    # semillas: voronoi en (ángulo, radio, x) -> lágrimas alargadas en radial
    sc_a = nodo(nt, "ShaderNodeMath", (-1300, -600), operation="MULTIPLY"); sc_a.inputs[1].default_value = 4.5
    nt.links.new(ang.outputs[0], sc_a.inputs[0])
    sc_d = nodo(nt, "ShaderNodeMath", (-1300, -750), operation="MULTIPLY"); sc_d.inputs[1].default_value = 5.5
    nt.links.new(d.outputs[0], sc_d.inputs[0])
    sc_x = nodo(nt, "ShaderNodeMath", (-1300, -900), operation="MULTIPLY"); sc_x.inputs[1].default_value = 7.0
    nt.links.new(sep.outputs[0], sc_x.inputs[0])
    vc = nodo(nt, "ShaderNodeCombineXYZ", (-1100, -750))
    nt.links.new(sc_a.outputs[0], vc.inputs[0]); nt.links.new(sc_d.outputs[0], vc.inputs[1]); nt.links.new(sc_x.outputs[0], vc.inputs[2])
    sv = nodo(nt, "ShaderNodeTexVoronoi", (-900, -750)); sv.inputs["Scale"].default_value = 2.2; sv.inputs["Randomness"].default_value = 0.75
    nt.links.new(vc.outputs[0], sv.inputs[0])
    tam = nodo(nt, "ShaderNodeMapRange", (-700, -750)); tam.inputs[1].default_value = 0.24; tam.inputs[2].default_value = 0.20
    nt.links.new(sv.outputs["Distance"], tam.inputs[0])
    band = nodo(nt, "ShaderNodeMapRange", (-700, -950)); band.inputs[1].default_value = 0.30; band.inputs[2].default_value = 0.36
    nt.links.new(d.outputs[0], band.inputs[0])
    band2 = nodo(nt, "ShaderNodeMapRange", (-700, -1100)); band2.inputs[1].default_value = 0.72; band2.inputs[2].default_value = 0.66
    nt.links.new(d.outputs[0], band2.inputs[0])
    bb = nodo(nt, "ShaderNodeMath", (-500, -1000), operation="MULTIPLY"); nt.links.new(band.outputs[0], bb.inputs[0]); nt.links.new(band2.outputs[0], bb.inputs[1])
    ssc = nodo(nt, "ShaderNodeSeparateColor", (-700, -1250)); nt.links.new(sv.outputs["Color"], ssc.inputs[0])
    hay = nodo(nt, "ShaderNodeMath", (-500, -1250), operation="GREATER_THAN"); hay.inputs[1].default_value = 0.3
    nt.links.new(ssc.outputs[0], hay.inputs[0])
    seed = nodo(nt, "ShaderNodeMath", (-350, -900), operation="MULTIPLY"); nt.links.new(tam.outputs[0], seed.inputs[0]); nt.links.new(bb.outputs[0], seed.inputs[1])
    seed2 = nodo(nt, "ShaderNodeMath", (-200, -900), operation="MULTIPLY"); nt.links.new(seed.outputs[0], seed2.inputs[0]); nt.links.new(hay.outputs[0], seed2.inputs[1])
    blanca = nodo(nt, "ShaderNodeMath", (-350, -1250), operation="GREATER_THAN"); blanca.inputs[1].default_value = 0.9
    nt.links.new(ssc.outputs[1], blanca.inputs[0])
    col_sem = nodo(nt, "ShaderNodeMix", (-100, -1100)); col_sem.data_type = "RGBA"
    nt.links.new(blanca.outputs[0], col_sem.inputs["Factor"]); col_sem.inputs[6].default_value = (0.018, 0.010, 0.006, 1); col_sem.inputs[7].default_value = (0.85, 0.78, 0.6, 1)
    col = nodo(nt, "ShaderNodeMix", (100, 300)); col.data_type = "RGBA"
    nt.links.new(seed2.outputs[0], col.inputs["Factor"]); nt.links.new(tone.outputs[2], col.inputs[6]); nt.links.new(col_sem.outputs[2], col.inputs[7])
    nt.links.new(col.outputs[2], entrada(b, "Base Color"))
    # pulpa: húmeda (coat), translúcida (SSS); corteza más mate; semillas muy brillantes
    flesh = nodo(nt, "ShaderNodeMapRange", (-300, 0)); flesh.inputs[1].default_value = 0.87; flesh.inputs[2].default_value = 0.85
    nt.links.new(d.outputs[0], flesh.inputs[0])
    facet = nodo(nt, "ShaderNodeMapRange", (-850, -150)); facet.inputs[1].default_value = 0.0; facet.inputs[2].default_value = 0.25
    facet.inputs[3].default_value = 0.30; facet.inputs[4].default_value = 0.10
    nt.links.new(ve.outputs["Distance"], facet.inputs[0])
    rough = nodo(nt, "ShaderNodeMix", (100, -100)); rough.data_type = "FLOAT"
    nt.links.new(flesh.outputs[0], rough.inputs[0]); rough.inputs[2].default_value = 0.5; nt.links.new(facet.outputs[0], rough.inputs[3])
    rs = nodo(nt, "ShaderNodeMix", (300, -100)); rs.data_type = "FLOAT"
    nt.links.new(seed2.outputs[0], rs.inputs[0]); nt.links.new(rough.outputs[0], rs.inputs[2]); rs.inputs[3].default_value = 0.06
    nt.links.new(rs.outputs[0], entrada(b, "Roughness"))
    ssw = nodo(nt, "ShaderNodeMath", (300, 100), operation="MULTIPLY"); ssw.inputs[1].default_value = 0.55
    nt.links.new(flesh.outputs[0], ssw.inputs[0]); nt.links.new(ssw.outputs[0], entrada(b, "Subsurface Weight"))
    entrada(b, "Subsurface Radius").default_value = (1.0, 0.15, 0.12)
    try:
        entrada(b, "Subsurface Scale").default_value = 0.04
    except KeyError:
        pass
    cw = nodo(nt, "ShaderNodeMath", (300, 250), operation="MAXIMUM"); nt.links.new(flesh.outputs[0], cw.inputs[0]); nt.links.new(seed2.outputs[0], cw.inputs[1])
    cw2 = nodo(nt, "ShaderNodeMath", (450, 250), operation="MULTIPLY"); cw2.inputs[1].default_value = 0.75
    nt.links.new(cw.outputs[0], cw2.inputs[0]); nt.links.new(cw2.outputs[0], entrada(b, "Coat Weight"))
    entrada(b, "Coat Roughness").default_value = 0.04
    # relieve: facetas de los cristales + semillas abultadas
    fb = nodo(nt, "ShaderNodeMath", (300, -600), operation="POWER"); fb.inputs[1].default_value = 0.6
    nt.links.new(ve.outputs["Distance"], fb.inputs[0])
    hb = nodo(nt, "ShaderNodeMath", (450, -600), operation="MULTIPLY_ADD"); hb.inputs[1].default_value = 0.8
    nt.links.new(seed2.outputs[0], hb.inputs[0]); nt.links.new(fb.outputs[0], hb.inputs[2])
    bump = nodo(nt, "ShaderNodeBump", (650, -600)); bump.inputs["Strength"].default_value = 0.35; bump.inputs["Distance"].default_value = 0.008
    nt.links.new(hb.outputs[0], bump.inputs["Height"]); nt.links.new(bump.outputs[0], entrada(b, "Normal"))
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
