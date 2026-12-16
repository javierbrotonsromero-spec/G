"""Caqui gigante hiperrealista (según foto de referencia).

Partes que se cortan de verdad:
  piel     piel fina con grosor, naranja intenso muy brillante
  gotas    gotas de agua transparentes sobre la piel
  caliz    cuatro sépalos verde grisáceo con bordes secos + rabito
  pulpa    sólido interior con material volumétrico: carne translúcida jugosa,
           núcleo más claro y vetas finas
Decoración: tabla de cortar grande de madera clara (llena el encuadre).
"""
import math
import random

import bmesh
import bpy
import numpy as np
from mathutils import Vector, Matrix, noise

from escena import material_base, nodo, entrada

NOMBRE = "Persimmon"
X_CORONA = None
RADIO = 1.0
ALTO = 0.80
GROSOR_PIEL = 0.03


# ------------------------------------------------------------------ materiales
def mat_piel():
    m, nt, b = material_base("CaquiPiel")
    at = nodo(nt, "ShaderNodeAttribute", (-1500, 0)); at.attribute_name = "pos0"
    sep = nodo(nt, "ShaderNodeSeparateXYZ", (-1300, 300)); nt.links.new(at.outputs["Vector"], sep.inputs[0])
    nz = nodo(nt, "ShaderNodeTexNoise", (-1200, 0)); nz.inputs["Scale"].default_value = 2.0; nz.inputs["Detail"].default_value = 6
    nt.links.new(at.outputs["Vector"], nz.inputs[0])
    rp = nodo(nt, "ShaderNodeValToRGB", (-950, 0)); e = rp.color_ramp.elements
    e[0].position = 0.3; e[0].color = (0.80, 0.10, 0.0, 1)
    e[1].position = 0.75; e[1].color = (0.95, 0.20, 0.0, 1)
    nt.links.new(nz.outputs["Fac"], rp.inputs[0])
    # más rojizo/oscuro arriba, junto al cáliz
    zt = nodo(nt, "ShaderNodeMapRange", (-950, 300)); zt.inputs[1].default_value = 0.35; zt.inputs[2].default_value = 0.75
    nt.links.new(sep.outputs[2], zt.inputs[0])
    mz = nodo(nt, "ShaderNodeMix", (-700, 100)); mz.data_type = "RGBA"
    nt.links.new(zt.outputs[0], mz.inputs["Factor"]); nt.links.new(rp.outputs[0], mz.inputs[6]); mz.inputs[7].default_value = (0.62, 0.06, 0.0, 1)
    # motas finas
    vo = nodo(nt, "ShaderNodeTexVoronoi", (-1200, -300)); vo.inputs["Scale"].default_value = 120
    nt.links.new(at.outputs["Vector"], vo.inputs[0])
    vm = nodo(nt, "ShaderNodeMapRange", (-950, -300)); vm.inputs[1].default_value = 0.0; vm.inputs[2].default_value = 0.08
    vm.inputs[3].default_value = 0.85; vm.inputs[4].default_value = 1.0
    nt.links.new(vo.outputs["Distance"], vm.inputs[0])
    cc = nodo(nt, "ShaderNodeCombineColor", (-800, -300))
    for k in range(3):
        nt.links.new(vm.outputs[0], cc.inputs[k])
    mul = nodo(nt, "ShaderNodeMix", (-450, 0)); mul.data_type = "RGBA"; mul.blend_type = "MULTIPLY"; mul.inputs["Factor"].default_value = 1.0
    nt.links.new(mz.outputs[2], mul.inputs[6]); nt.links.new(cc.outputs[0], mul.inputs[7])
    nt.links.new(mul.outputs[2], entrada(b, "Base Color"))
    entrada(b, "Roughness").default_value = 0.16
    entrada(b, "Coat Weight").default_value = 0.9; entrada(b, "Coat Roughness").default_value = 0.04
    entrada(b, "Subsurface Weight").default_value = 0.2; entrada(b, "Subsurface Radius").default_value = (1.0, 0.35, 0.05)
    try:
        entrada(b, "Subsurface Scale").default_value = 0.03
    except KeyError:
        pass
    fine = nodo(nt, "ShaderNodeTexNoise", (-450, -400)); fine.inputs["Scale"].default_value = 60; fine.inputs["Detail"].default_value = 8
    nt.links.new(at.outputs["Vector"], fine.inputs[0])
    bump = nodo(nt, "ShaderNodeBump", (-150, -400)); bump.inputs["Strength"].default_value = 0.06
    nt.links.new(fine.outputs["Fac"], bump.inputs["Height"]); nt.links.new(bump.outputs[0], entrada(b, "Normal"))
    return m


def mat_pulpa():
    """Carne del caqui: naranja translúcida, núcleo más claro (eje vertical), vetas."""
    m, nt, b = material_base("CaquiPulpa")
    at = nodo(nt, "ShaderNodeAttribute", (-1700, 0)); at.attribute_name = "pos0"
    sep = nodo(nt, "ShaderNodeSeparateXYZ", (-1500, 0)); nt.links.new(at.outputs["Vector"], sep.inputs[0])
    xy = nodo(nt, "ShaderNodeCombineXYZ", (-1350, 0)); nt.links.new(sep.outputs[0], xy.inputs[0]); nt.links.new(sep.outputs[1], xy.inputs[1])
    r = nodo(nt, "ShaderNodeVectorMath", (-1200, 0), operation="LENGTH"); nt.links.new(xy.outputs[0], r.inputs[0])
    # distancia a la piel (aprox.) normalizada
    zn = nodo(nt, "ShaderNodeMath", (-1350, -200), operation="DIVIDE"); zn.inputs[1].default_value = ALTO
    nt.links.new(sep.outputs[2], zn.inputs[0])
    p3 = nodo(nt, "ShaderNodeCombineXYZ", (-1200, -200)); nt.links.new(sep.outputs[0], p3.inputs[0]); nt.links.new(sep.outputs[1], p3.inputs[1]); nt.links.new(zn.outputs[0], p3.inputs[2])
    d = nodo(nt, "ShaderNodeVectorMath", (-1050, -200), operation="LENGTH"); nt.links.new(p3.outputs[0], d.inputs[0])
    rp = nodo(nt, "ShaderNodeValToRGB", (-800, 200)); e = rp.color_ramp.elements
    e[0].position = 0.0; e[0].color = (0.95, 0.42, 0.08, 1)       # núcleo algo más claro
    e[1].position = 0.18; e[1].color = (0.90, 0.24, 0.01, 1)
    x = e.new(0.85); x.color = (0.85, 0.17, 0.0, 1)
    x2 = e.new(0.97); x2.color = (0.72, 0.10, 0.0, 1)
    nt.links.new(r.outputs["Value"], rp.inputs[0])
    # vetas finas (fibras vasculares) que bajan desde el cáliz
    mp = nodo(nt, "ShaderNodeMapping", (-1200, -500)); mp.inputs["Scale"].default_value = (10, 10, 1.2)
    nt.links.new(at.outputs["Vector"], mp.inputs[0])
    wv = nodo(nt, "ShaderNodeTexNoise", (-1000, -500)); wv.inputs["Scale"].default_value = 3; wv.inputs["Detail"].default_value = 6; wv.inputs["Roughness"].default_value = 0.7
    nt.links.new(mp.outputs[0], wv.inputs[0])
    vt = nodo(nt, "ShaderNodeMapRange", (-800, -500)); vt.inputs[1].default_value = 0.62; vt.inputs[2].default_value = 0.72
    vt.inputs[3].default_value = 0.0; vt.inputs[4].default_value = 0.35
    nt.links.new(wv.outputs["Fac"], vt.inputs[0])
    vc = nodo(nt, "ShaderNodeMix", (-500, 100)); vc.data_type = "RGBA"
    nt.links.new(vt.outputs[0], vc.inputs["Factor"]); nt.links.new(rp.outputs[0], vc.inputs[6]); vc.inputs[7].default_value = (0.98, 0.52, 0.16, 1)
    # motitas de tanino (puntitos marrones escasos)
    tn = nodo(nt, "ShaderNodeTexVoronoi", (-1000, -800)); tn.inputs["Scale"].default_value = 26
    nt.links.new(at.outputs["Vector"], tn.inputs[0])
    tm = nodo(nt, "ShaderNodeMapRange", (-800, -800)); tm.inputs[1].default_value = 0.06; tm.inputs[2].default_value = 0.03
    nt.links.new(tn.outputs["Distance"], tm.inputs[0])
    tsc = nodo(nt, "ShaderNodeSeparateColor", (-800, -1000)); nt.links.new(tn.outputs["Color"], tsc.inputs[0])
    tg = nodo(nt, "ShaderNodeMath", (-650, -1000), operation="GREATER_THAN"); tg.inputs[1].default_value = 0.8
    nt.links.new(tsc.outputs[0], tg.inputs[0])
    tmk = nodo(nt, "ShaderNodeMath", (-500, -850), operation="MULTIPLY"); nt.links.new(tm.outputs[0], tmk.inputs[0]); nt.links.new(tg.outputs[0], tmk.inputs[1])
    col = nodo(nt, "ShaderNodeMix", (-250, 100)); col.data_type = "RGBA"
    nt.links.new(tmk.outputs[0], col.inputs["Factor"]); nt.links.new(vc.outputs[2], col.inputs[6]); col.inputs[7].default_value = (0.30, 0.08, 0.02, 1)
    nt.links.new(col.outputs[2], entrada(b, "Base Color"))
    entrada(b, "Roughness").default_value = 0.14
    entrada(b, "Subsurface Weight").default_value = 0.35; entrada(b, "Subsurface Radius").default_value = (1.0, 0.35, 0.06)
    try:
        entrada(b, "Subsurface Scale").default_value = 0.02
    except KeyError:
        pass
    entrada(b, "Coat Weight").default_value = 0.85; entrada(b, "Coat Roughness").default_value = 0.03
    # superficie húmeda con fibra muy fina
    fb = nodo(nt, "ShaderNodeTexNoise", (0, -600)); fb.inputs["Scale"].default_value = 90; fb.inputs["Detail"].default_value = 6
    nt.links.new(at.outputs["Vector"], fb.inputs[0])
    hb = nodo(nt, "ShaderNodeMath", (200, -600), operation="MULTIPLY_ADD"); hb.inputs[1].default_value = 0.4
    nt.links.new(vt.outputs[0], hb.inputs[0]); nt.links.new(fb.outputs["Fac"], hb.inputs[2])
    bump = nodo(nt, "ShaderNodeBump", (400, -600)); bump.inputs["Strength"].default_value = 0.18; bump.inputs["Distance"].default_value = 0.005
    nt.links.new(hb.outputs[0], bump.inputs["Height"]); nt.links.new(bump.outputs[0], entrada(b, "Normal"))
    return m


def mat_anillo():
    m, nt, b = material_base("CaquiAnillo")
    entrada(b, "Base Color").default_value = (0.86, 0.20, 0.0, 1)
    entrada(b, "Roughness").default_value = 0.2
    entrada(b, "Subsurface Weight").default_value = 0.5; entrada(b, "Subsurface Radius").default_value = (1, 0.4, 0.1)
    entrada(b, "Coat Weight").default_value = 0.6; entrada(b, "Coat Roughness").default_value = 0.05
    return m


def mat_agua():
    """Gota sobre la piel: cúpula muy pulida del color de la piel debajo; lo que se
    percibe como agua son sus destellos nítidos (como en la foto)."""
    m, nt, b = material_base("Agua")
    entrada(b, "Base Color").default_value = (0.86, 0.16, 0.0, 1)
    entrada(b, "Roughness").default_value = 0.02
    entrada(b, "IOR").default_value = 1.33
    entrada(b, "Coat Weight").default_value = 1.0; entrada(b, "Coat Roughness").default_value = 0.0
    entrada(b, "Subsurface Weight").default_value = 0.3; entrada(b, "Subsurface Radius").default_value = (1, 0.4, 0.1)
    return m


def mat_caliz():
    m, nt, b = material_base("Caliz")
    tc = nodo(nt, "ShaderNodeTexCoord", (-900, 0))
    nz = nodo(nt, "ShaderNodeTexNoise", (-700, 0)); nz.inputs["Scale"].default_value = 14; nz.inputs["Detail"].default_value = 6
    nt.links.new(tc.outputs["Object"], nz.inputs[0])
    rp = nodo(nt, "ShaderNodeValToRGB", (-450, 0)); e = rp.color_ramp.elements
    e[0].position = 0.35; e[0].color = (0.09, 0.15, 0.06, 1)
    e[1].position = 0.65; e[1].color = (0.24, 0.31, 0.16, 1)
    x = e.new(0.8); x.color = (0.32, 0.22, 0.10, 1)               # bordes secos
    nt.links.new(nz.outputs["Fac"], rp.inputs[0]); nt.links.new(rp.outputs[0], entrada(b, "Base Color"))
    entrada(b, "Roughness").default_value = 0.55
    entrada(b, "Sheen Weight").default_value = 0.4; entrada(b, "Sheen Tint").default_value = (0.8, 0.85, 0.75, 1)
    bump = nodo(nt, "ShaderNodeBump", (100, -300)); bump.inputs["Strength"].default_value = 0.4
    nt.links.new(nz.outputs["Fac"], bump.inputs["Height"]); nt.links.new(bump.outputs[0], entrada(b, "Normal"))
    return m


def mat_rabito():
    m, nt, b = material_base("Rabito")
    entrada(b, "Base Color").default_value = (0.14, 0.07, 0.03, 1)
    entrada(b, "Roughness").default_value = 0.65
    return m


# ------------------------------------------------------------------ geometría
def forma(p, off):
    """Esfera unidad -> caqui: achatado, cuatro lóbulos, hundido arriba."""
    phi = math.atan2(p.y, p.x)
    lob = 1 + 0.05 * math.cos(4 * phi + 0.4) * (1 - p.z ** 2) - 0.012 * abs(math.sin(4 * phi)) ** 6
    bul = 1 + 0.012 * noise.noise(p * 1.6 + off)
    r = RADIO * lob * bul
    z = p.z * ALTO
    if p.z > 0.75:                      # hundimiento del cáliz
        z -= (p.z - 0.75) * 0.55
    if p.z < -0.55:                     # base algo plana
        z = -0.55 * ALTO + (z + 0.55 * ALTO) * 0.45
    return Vector((p.x * r, p.y * r, z))


def tabla(cfg):
    """Tabla de cortar grande de madera clara que llena el encuadre."""
    import escena as E
    mat = E.mat_madera_pbr("kitchen_wood", 0.42) or E.mat_madera()
    try:
        nt = mat.node_tree
        hsv = nt.nodes["Hue/Saturation/Value"]
        hsv.inputs["Value"].default_value = 1.25; hsv.inputs["Saturation"].default_value = 0.75
        nt.nodes["Normal Map"].inputs["Strength"].default_value = 0.6
        mr = nt.nodes.new("ShaderNodeMath"); mr.operation = "MULTIPLY_ADD"; mr.inputs[1].default_value = 0.5; mr.inputs[2].default_value = 0.35
        tex_r = [n for n in nt.nodes if n.type == "TEX_IMAGE" and "Rough" in n.image.name][0]
        nt.links.new(tex_r.outputs["Color"], mr.inputs[0]); nt.links.new(mr.outputs[0], nt.nodes["Principled BSDF"].inputs["Roughness"])
    except Exception as ex:
        print("tabla: no se pudo ajustar", ex)
    bpy.ops.mesh.primitive_cube_add(size=1, location=(-0.8, 6.0, -0.1))
    t = bpy.context.active_object; t.name = "Tabla"; t.scale = (30, 34, 0.2)
    bpy.ops.object.transform_apply(scale=True)
    t.data.materials.append(mat)
    bv = t.modifiers.new("bev", "BEVEL"); bv.width = 0.04; bv.segments = 4
    bpy.ops.object.shade_smooth()
    for nombre in ("Mesa", "Pared"):
        o = bpy.data.objects.get(nombre)
        if o:
            o.hide_render = True
    return t


def caliz(cfg, ztop, off):
    """Cuatro sépalos anchos y ondulados + rabito, centrados en el eje Z."""
    verts, caras = [], []
    rnd = random.Random(cfg.get("seed", 3) + 7)
    for s in range(4):
        th = s * math.pi / 2 + 0.4 + rnd.uniform(-0.15, 0.15)
        largo = 0.58 + rnd.uniform(-0.06, 0.06)
        nu, nv = 16, 10
        base = len(verts)
        for i in range(nu + 1):
            u = i / nu
            ancho = math.sin(math.pi * (0.15 + 0.85 * u)) ** 0.7 * 0.34 * (1 - 0.4 * u)
            for j in range(nv + 1):
                v = (j / nv - 0.5) * 2
                rr = 0.05 + u * largo
                ang = th + v * ancho / max(rr, 0.08)
                zz = ztop - 0.02 + 0.06 * math.sin(math.pi * u) - 0.10 * u ** 2 + 0.035 * abs(v) ** 2 + 0.03 * noise.noise(Vector((u * 3, v * 3, s)) + off)
                verts.append((rr * math.cos(ang), rr * math.sin(ang), zz))
        for i in range(nu):
            for j in range(nv):
                a = base + i * (nv + 1) + j
                caras.append([a, a + nv + 1, a + nv + 2, a + 1])
    me = bpy.data.meshes.new("Caliz"); me.from_pydata(verts, [], caras); me.update()
    me.materials.append(mat_caliz())
    for p in me.polygons:
        p.use_smooth = True
    o = bpy.data.objects.new("Caliz", me); bpy.context.collection.objects.link(o)
    sol = o.modifiers.new("g", "SOLIDIFY"); sol.thickness = 0.018; sol.offset = 0
    bpy.context.view_layer.objects.active = o
    bpy.ops.object.modifier_apply(modifier="g")
    # rabito
    bpy.ops.mesh.primitive_cylinder_add(vertices=24, radius=0.045, depth=0.22, location=(0.0, 0.0, ztop + 0.1))
    rab = bpy.context.active_object; rab.name = "Rabito"; rab.rotation_euler = (0.25, 0.15, 0)
    rab.data.materials.append(mat_rabito())
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=False)
    bpy.ops.object.shade_smooth()
    # unir rabito al cáliz (una sola parte cortable)
    rab.select_set(True); o.select_set(True); bpy.context.view_layer.objects.active = o
    bpy.ops.object.join()
    return o


def gotas(piel_obj, cfg, n=380):
    """Gotas de agua (semiesferas aplastadas) repartidas por la parte superior y lateral."""
    rnd = random.Random(cfg.get("seed", 3) + 11)
    me = piel_obj.data
    polys = [p for p in me.polygons if p.material_index == 0 and p.normal.z > -0.2 and p.center.z > 0.0]
    verts, caras = [], []
    bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=14, v_segments=8, radius=1.0)
    v0 = np.array([v.co[:] for v in bm.verts]); f0 = [[v.index for v in f.verts] for f in bm.faces]; bm.free()
    for _ in range(n):
        p = rnd.choice(polys)
        nrm = Vector(p.normal); c = Vector(p.center)
        if (c.x ** 2 + c.y ** 2) < 0.12:                      # no encima del cáliz
            continue
        r = rnd.uniform(0.008, 0.026) if rnd.random() < 0.88 else rnd.uniform(0.03, 0.045)
        Rm = np.array(nrm.to_track_quat("Z", "Y").to_matrix())
        vv = (v0 * np.array([r, r * rnd.uniform(0.8, 1.2), r * 0.32])) @ Rm.T + np.array(c + nrm * r * 0.05)
        b = len(verts); verts.extend(vv.tolist()); caras.extend([[b + i for i in f] for f in f0])
    gme = bpy.data.meshes.new("Gotas"); gme.from_pydata(verts, [], caras); gme.update()
    gme.materials.append(mat_agua())
    for p in gme.polygons:
        p.use_smooth = True
    o = bpy.data.objects.new("Gotas", gme); bpy.context.collection.objects.link(o)
    o.visible_shadow = False
    o.matrix_world = piel_obj.matrix_world.copy()
    return o


def crear_partes(cfg):
    rnd = random.Random(cfg.get("seed", 3))
    off = Vector((rnd.random() * 10, rnd.random() * 10, rnd.random() * 10))
    bpy.ops.mesh.primitive_uv_sphere_add(segments=192, ring_count=110, radius=1.0)
    piel = bpy.context.active_object; piel.name = "Piel"
    for v in piel.data.vertices:
        v.co = forma(v.co.normalized(), off)
    at = piel.data.attributes.new("pos0", "FLOAT_VECTOR", "POINT")
    for i, v in enumerate(piel.data.vertices):
        at.data[i].vector = v.co
    for p in piel.data.polygons:
        p.use_smooth = True
    m_piel, m_anillo = mat_piel(), mat_anillo()
    piel.data.materials.append(m_piel); piel.data.materials.append(m_anillo); piel.data.materials.append(m_anillo)
    sol = piel.modifiers.new("grosor", "SOLIDIFY"); sol.thickness = GROSOR_PIEL; sol.offset = -1
    sol.material_offset = 1; sol.material_offset_rim = 2
    bpy.context.view_layer.objects.active = piel
    bpy.ops.object.modifier_apply(modifier="grosor")
    zmin = min(v.co.z for v in piel.data.vertices)
    ztop = max(v.co.z for v in piel.data.vertices if v.co.x ** 2 + v.co.y ** 2 < 0.02)
    # pulpa
    bpy.ops.mesh.primitive_uv_sphere_add(segments=128, ring_count=72, radius=1.0)
    pul = bpy.context.active_object; pul.name = "Pulpa"
    k = (RADIO - GROSOR_PIEL) / RADIO * 0.998
    for v in pul.data.vertices:
        v.co = forma(v.co.normalized(), off) * k
    at2 = pul.data.attributes.new("pos0", "FLOAT_VECTOR", "POINT")
    for i, v in enumerate(pul.data.vertices):
        at2.data[i].vector = v.co
    pul.data.materials.append(mat_pulpa())
    bpy.ops.object.shade_smooth()
    cal = caliz(cfg, ztop, off)
    got = gotas(piel, cfg, cfg.get("n_gotas", 380))
    for o in (piel, pul, cal, got):
        o.location.z = -zmin
    tabla(cfg)
    vacio = bpy.data.objects.new("SinCorona", None); bpy.context.collection.objects.link(vacio)
    partes = [
        {"obj": piel, "eps": 0.0, "relleno": "anillo", "interior": False, "mat_tapa": 2},
        {"obj": got, "eps": 0.0, "relleno": "agujeros", "interior": False, "mat_tapa": 0},
        {"obj": cal, "eps": 0.0, "relleno": "agujeros", "interior": False, "mat_tapa": 0},
        {"obj": pul, "eps": 0.0015, "relleno": "agujeros", "interior": True, "mat_tapa": 0},
    ]
    print("caqui listo")
    return partes, vacio


def cortes(n=38, a=-0.82, b=0.45):
    return [a + i * (b - a) / (n - 1) for i in range(n)]
