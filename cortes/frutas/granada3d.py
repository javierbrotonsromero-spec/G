"""Granada gigante con interior 3D real (para cortes con sección verdadera).

Partes (cada una se corta con planos reales):
  piel      cáscara con grosor (superficie exterior + interior), anillo de corteza en el corte
  arilos    ~3500 granos facetados en forma de gota, rubí translúcido
  semillas  semillita blanca dentro de cada grano (corte ligeramente hundido)
  membranas tabiques blancos translúcidos entre cámaras
  relleno   pulpa de fondo entre granos (corte ligeramente hundido)
crear_partes(cfg) -> lista de dicts {obj, eps, relleno: 'anillo'|'agujeros', interior: bool}
"""
import math
import random

import bmesh
import bpy
import numpy as np
from mathutils import Vector, Matrix, noise

from escena import material_base, nodo, entrada

NOMBRE = "Pomegranate"
LARGO = 1.0           # semieje X (compatibilidad con el resto del código)
RADIO = 1.0
APLASTE = 0.9
GROSOR_PIEL = 0.075


# ------------------------------------------------------------------ materiales
def mat_piel():
    m, nt, b = material_base("GranadaPiel3D")
    at = nodo(nt, "ShaderNodeAttribute", (-1500, 0)); at.attribute_name = "pos0"
    nz = nodo(nt, "ShaderNodeTexNoise", (-1200, 250)); nz.inputs["Scale"].default_value = 1.8; nz.inputs["Detail"].default_value = 8
    nt.links.new(at.outputs["Vector"], nz.inputs[0])
    rp = nodo(nt, "ShaderNodeValToRGB", (-950, 250)); e = rp.color_ramp.elements
    e[0].position = 0.25; e[0].color = (0.07, 0.004, 0.005, 1)
    e[1].position = 0.60; e[1].color = (0.20, 0.010, 0.010, 1)
    for p_, c_ in [(0.76, (0.40, 0.07, 0.03, 1)), (0.9, (0.55, 0.26, 0.10, 1))]:
        x = e.new(p_); x.color = c_
    nt.links.new(nz.outputs["Fac"], rp.inputs[0])
    # manchas/imperfecciones marrones
    mc = nodo(nt, "ShaderNodeTexNoise", (-1200, -50)); mc.inputs["Scale"].default_value = 7; mc.inputs["Detail"].default_value = 6
    nt.links.new(at.outputs["Vector"], mc.inputs[0])
    mm = nodo(nt, "ShaderNodeMapRange", (-950, -50)); mm.inputs[1].default_value = 0.64; mm.inputs[2].default_value = 0.7
    nt.links.new(mc.outputs["Fac"], mm.inputs[0])
    mx = nodo(nt, "ShaderNodeMix", (-700, 150)); mx.data_type = "RGBA"
    nt.links.new(mm.outputs[0], mx.inputs["Factor"]); nt.links.new(rp.outputs[0], mx.inputs[6]); mx.inputs[7].default_value = (0.22, 0.09, 0.04, 1)
    # poros / lenticelas
    po = nodo(nt, "ShaderNodeTexVoronoi", (-1200, -300)); po.inputs["Scale"].default_value = 85
    nt.links.new(at.outputs["Vector"], po.inputs[0])
    pm = nodo(nt, "ShaderNodeMapRange", (-950, -300)); pm.inputs[1].default_value = 0.0; pm.inputs[2].default_value = 0.10
    pm.inputs[3].default_value = 1.9; pm.inputs[4].default_value = 1.0
    nt.links.new(po.outputs["Distance"], pm.inputs[0])
    mul = nodo(nt, "ShaderNodeMix", (-450, 150)); mul.data_type = "RGBA"; mul.blend_type = "MULTIPLY"; mul.inputs["Factor"].default_value = 1.0
    nt.links.new(mx.outputs[2], mul.inputs[6]); nt.links.new(pm.outputs[0], mul.inputs[7])
    nt.links.new(mul.outputs[2], entrada(b, "Base Color"))
    rr = nodo(nt, "ShaderNodeMapRange", (-450, -150)); rr.inputs[3].default_value = 0.30; rr.inputs[4].default_value = 0.55
    nt.links.new(mc.outputs["Fac"], rr.inputs[0]); nt.links.new(rr.outputs[0], entrada(b, "Roughness"))
    entrada(b, "Coat Weight").default_value = 0.08; entrada(b, "Coat Roughness").default_value = 0.35
    fine = nodo(nt, "ShaderNodeTexNoise", (-450, -450)); fine.inputs["Scale"].default_value = 140; fine.inputs["Detail"].default_value = 5
    nt.links.new(at.outputs["Vector"], fine.inputs[0])
    hb = nodo(nt, "ShaderNodeMath", (-200, -450), operation="MULTIPLY_ADD"); hb.inputs[1].default_value = 0.6
    nt.links.new(po.outputs["Distance"], hb.inputs[0]); nt.links.new(fine.outputs["Fac"], hb.inputs[2])
    bump = nodo(nt, "ShaderNodeBump", (100, -450)); bump.inputs["Strength"].default_value = 0.22
    nt.links.new(hb.outputs[0], bump.inputs["Height"]); nt.links.new(bump.outputs[0], entrada(b, "Normal"))
    return m


def mat_corteza():
    """Parte interior de la cáscara (albedo): crema amarillenta, algo translúcida."""
    m, nt, b = material_base("GranadaCorteza")
    at = nodo(nt, "ShaderNodeAttribute", (-900, 0)); at.attribute_name = "pos0"
    nz = nodo(nt, "ShaderNodeTexNoise", (-700, 0)); nz.inputs["Scale"].default_value = 30; nz.inputs["Detail"].default_value = 6
    nt.links.new(at.outputs["Vector"], nz.inputs[0])
    rp = nodo(nt, "ShaderNodeValToRGB", (-450, 0)); e = rp.color_ramp.elements
    e[0].color = (0.72, 0.52, 0.28, 1); e[1].color = (0.90, 0.76, 0.50, 1)
    nt.links.new(nz.outputs["Fac"], rp.inputs[0]); nt.links.new(rp.outputs[0], entrada(b, "Base Color"))
    entrada(b, "Roughness").default_value = 0.45
    entrada(b, "Subsurface Weight").default_value = 0.35; entrada(b, "Subsurface Radius").default_value = (1.0, 0.8, 0.5)
    try:
        entrada(b, "Subsurface Scale").default_value = 0.02
    except KeyError:
        pass
    entrada(b, "Coat Weight").default_value = 0.3; entrada(b, "Coat Roughness").default_value = 0.1
    bump = nodo(nt, "ShaderNodeBump", (100, -300)); bump.inputs["Strength"].default_value = 0.15
    nt.links.new(nz.outputs["Fac"], bump.inputs["Height"]); nt.links.new(bump.outputs[0], entrada(b, "Normal"))
    return m


def mat_arilo():
    m, nt, b = material_base("Arilo")
    oi = nodo(nt, "ShaderNodeObjectInfo", (-900, 0))
    at = nodo(nt, "ShaderNodeAttribute", (-900, -200)); at.attribute_name = "var"; at.attribute_type = "GEOMETRY"
    rp = nodo(nt, "ShaderNodeValToRGB", (-600, 0)); e = rp.color_ramp.elements
    e[0].color = (0.40, 0.002, 0.018, 1); e[1].color = (0.70, 0.012, 0.055, 1)
    nt.links.new(at.outputs["Fac"], rp.inputs[0]); nt.links.new(rp.outputs[0], entrada(b, "Base Color"))
    entrada(b, "Roughness").default_value = 0.05
    entrada(b, "IOR").default_value = 1.36
    entrada(b, "Transmission Weight").default_value = 0.0
    entrada(b, "Subsurface Weight").default_value = 0.55
    entrada(b, "Subsurface Radius").default_value = (1.0, 0.06, 0.1)
    try:
        entrada(b, "Subsurface Scale").default_value = 0.06
    except KeyError:
        pass
    entrada(b, "Coat Weight").default_value = 0.8; entrada(b, "Coat Roughness").default_value = 0.03
    return m


def mat_semilla():
    m, nt, b = material_base("Semilla")
    entrada(b, "Base Color").default_value = (0.92, 0.86, 0.72, 1)
    entrada(b, "Roughness").default_value = 0.35
    entrada(b, "Subsurface Weight").default_value = 0.3; entrada(b, "Subsurface Radius").default_value = (1, 0.9, 0.7)
    return m


def mat_membrana():
    m, nt, b = material_base("Membrana")
    entrada(b, "Base Color").default_value = (0.86, 0.70, 0.48, 1)
    entrada(b, "Roughness").default_value = 0.3
    entrada(b, "Subsurface Weight").default_value = 0.6; entrada(b, "Subsurface Radius").default_value = (1, 0.85, 0.6)
    try:
        entrada(b, "Subsurface Scale").default_value = 0.02
    except KeyError:
        pass
    entrada(b, "Coat Weight").default_value = 0.4; entrada(b, "Coat Roughness").default_value = 0.08
    return m


def mat_relleno():
    m, nt, b = material_base("PulpaFondo")
    entrada(b, "Base Color").default_value = (0.20, 0.006, 0.016, 1)
    entrada(b, "Roughness").default_value = 0.15
    entrada(b, "Coat Weight").default_value = 0.8; entrada(b, "Coat Roughness").default_value = 0.05
    return m


def mat_corona():
    m, nt, b = material_base("GranadaCorona3D")
    entrada(b, "Base Color").default_value = (0.10, 0.025, 0.015, 1)
    entrada(b, "Roughness").default_value = 0.7
    return m


# ------------------------------------------------------------------ geometría
def forma_exterior(p, off):
    """Punto de la esfera unidad -> superficie exterior de la granada."""
    phi = math.atan2(p.y, p.x)
    lob = 1 + 0.028 * math.cos(6 * phi) * (1 - abs(p.z))
    bul = 1 + 0.03 * noise.noise(p * 1.6 + off) + 0.008 * noise.noise(p * 6 + off)
    r = RADIO * lob * bul
    z = p.z * APLASTE
    if z < -0.6:
        z = -0.6 - (z + 0.6) * 0.5
    if p.z > 0.93:
        z -= (p.z - 0.93) * 0.9
    return Vector((p.x * r, p.y * r, z * r))


def malla_desde(nombre, verts, caras, mats, attrs=None, plano=True):
    me = bpy.data.meshes.new(nombre)
    me.from_pydata(verts, [], caras)
    me.update()
    for m in mats:
        me.materials.append(m)
    if attrs:
        for nom, (dominio, tipo, vals) in attrs.items():
            a = me.attributes.new(nom, tipo, dominio)
            if tipo == "FLOAT":
                a.data.foreach_set("value", vals)
            else:
                a.data.foreach_set("vector", vals)
    for p in me.polygons:
        p.use_smooth = not plano
    o = bpy.data.objects.new(nombre, me); bpy.context.collection.objects.link(o)
    return o


def plantilla_arilo(rnd):
    """Gota facetada: icosfera de 42 vértices estirada y afinada por un extremo."""
    bm = bmesh.new(); bmesh.ops.create_icosphere(bm, subdivisions=1, radius=1.0)
    vs = np.array([v.co[:] for v in bm.verts]); fs = [[v.index for v in f.verts] for f in bm.faces]
    bm.free()
    z = vs[:, 2].copy()
    vs[:, 2] = z * 1.12
    k = 1 - 0.22 * np.clip(z, 0, 1)
    vs[:, 0] *= k; vs[:, 1] *= k
    vs += (np.array([[rnd.uniform(-1, 1) for _ in range(3)] for _ in range(len(vs))]) * 0.05)
    return vs, fs


def crear_partes(cfg):
    rnd = random.Random(cfg.get("seed", 3))
    off = Vector((rnd.random() * 10, rnd.random() * 10, rnd.random() * 10))
    mats = {"piel": mat_piel(), "corteza": mat_corteza(), "arilo": mat_arilo(), "semilla": mat_semilla(),
            "membrana": mat_membrana(), "relleno": mat_relleno()}

    # ---- piel con grosor
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=6, radius=1.0)
    piel = bpy.context.active_object; piel.name = "Piel"
    for v in piel.data.vertices:
        v.co = forma_exterior(v.co.normalized(), off)
    at = piel.data.attributes.new("pos0", "FLOAT_VECTOR", "POINT")
    for i, v in enumerate(piel.data.vertices):
        at.data[i].vector = v.co
    for p in piel.data.polygons:
        p.use_smooth = True
    piel.data.materials.append(mats["piel"]); piel.data.materials.append(mats["corteza"])
    sol = piel.modifiers.new("grosor", "SOLIDIFY"); sol.thickness = GROSOR_PIEL; sol.offset = -1
    sol.material_offset = 1; sol.material_offset_rim = 1
    bpy.context.view_layer.objects.active = piel
    bpy.ops.object.modifier_apply(modifier="grosor")
    zmin = min(v.co.z for v in piel.data.vertices)

    # ---- cavidad (elipsoide interior) y membranas
    a_cav, c_cav = 0.90, 0.90 * APLASTE * 0.97
    n_memb = cfg.get("membranas", 4)
    angs = [i * math.pi / n_memb + rnd.uniform(-0.15, 0.15) for i in range(n_memb)]
    mv, mf = [], []
    for j, th in enumerate(angs):
        nrm = Vector((-math.sin(th), math.cos(th), 0))
        dirr = Vector((math.cos(th), math.sin(th), 0))
        nu, nz_ = 26, 30
        base = len(mv)
        for iz in range(nz_ + 1):
            zz = -c_cav * 0.97 + 2 * c_cav * 0.97 * iz / nz_
            rmax = a_cav * math.sqrt(max(0.0, 1 - (zz / c_cav) ** 2)) * 0.98
            for iu in range(nu + 1):
                rr = -rmax + 2 * rmax * iu / nu
                p = dirr * rr + Vector((0, 0, zz))
                p += nrm * (0.16 * noise.noise(p * 1.3 + off + Vector((j, 0, 0))) + 0.03 * noise.noise(p * 5 + off))
                mv.append(p[:])
        for iz in range(nz_):
            for iu in range(nu):
                a_ = base + iz * (nu + 1) + iu
                mf.append([a_, a_ + 1, a_ + nu + 2, a_ + nu + 1])
    memb = malla_desde("Membranas", mv, mf, [mats["membrana"]], plano=False)
    sm = memb.modifiers.new("g", "SOLIDIFY"); sm.thickness = 0.010; sm.offset = 0
    bpy.context.view_layer.objects.active = memb
    bpy.ops.object.modifier_apply(modifier="g")
    for p in memb.data.polygons:
        p.use_smooth = True

    def dist_membrana(p):
        q = Vector(p)
        return min(abs(-math.sin(th) * p[0] + math.cos(th) * p[1]
                       - (0.16 * noise.noise(q * 1.3 + off + Vector((j, 0, 0))) + 0.03 * noise.noise(q * 5 + off))) for j, th in enumerate(angs))

    # ---- arilos: empaquetado denso por relajación (sin solapes)
    vs0, fs0 = plantilla_arilo(rnd)
    nv = len(vs0)
    ax, ay, az = 0.85, 0.85, c_cav * 0.93
    r_obj = cfg.get("radio_arilo", 0.085)
    rng = np.random.default_rng(cfg.get("seed", 3))
    vol = 4 / 3 * math.pi * ax * ay * az
    N = int(vol * 0.72 / (4 / 3 * math.pi * r_obj ** 3))
    P = np.zeros((0, 3), np.float32)
    while len(P) < N:
        c = rng.uniform(-1, 1, (N * 2, 3)).astype(np.float32) * np.array([ax, ay, az], np.float32)
        c = c[(c[:, 0] / ax) ** 2 + (c[:, 1] / ay) ** 2 + (c[:, 2] / az) ** 2 <= 1]
        P = np.vstack([P, c])[:N]
    escala = np.array([ax, ay, az], np.float32)
    for it in range(30):
        d = P[:, None, :] - P[None, :, :]
        dist = np.sqrt((d ** 2).sum(-1)) + np.eye(len(P), dtype=np.float32) * 9
        sol = np.clip(2 * r_obj - dist, 0, None)
        emp = (d / dist[..., None] * sol[..., None] * 0.5).sum(1)
        P += emp
        q = P / escala
        rq = np.sqrt((q ** 2).sum(1))
        fuera = rq > 1
        P[fuera] = (q[fuera] / rq[fuera, None] * escala)
    del d, dist, sol, emp
    mask = np.array([dist_membrana(p) > r_obj * 0.4 for p in P])
    P = P[mask]
    d = np.sqrt(((P[:, None, :] - P[None, :, :]) ** 2).sum(-1)) + np.eye(len(P), dtype=np.float32) * 9
    nn = d.min(1)
    del d
    puntos = list(P)
    tams = list(np.clip(nn * cfg.get('llenado', 0.68) / 1.12, r_obj * 0.5, r_obj * 1.25))
    # coloreado del grafo de solapes: los arilos de un mismo objeto no se tocan
    Pn = np.array(puntos); T = np.array(tams) * 1.15
    dd = np.sqrt(((Pn[:, None, :] - Pn[None, :, :]) ** 2).sum(-1))
    solapa = dd < (T[:, None] + T[None, :])
    np.fill_diagonal(solapa, False)
    color = [-1] * len(Pn)
    for i in np.argsort(-solapa.sum(1)):
        usados = {color[j] for j in np.nonzero(solapa[i])[0] if color[j] >= 0}
        c = 0
        while c in usados:
            c += 1
        color[i] = c
    ncol = max(color) + 1
    grupos = [dict(v=[], f=[], var=[], sv=[], sf=[]) for _ in range(ncol)]
    bm = bmesh.new(); bmesh.ops.create_icosphere(bm, subdivisions=0, radius=1.0)
    sv0 = np.array([v.co[:] for v in bm.verts]); sf0 = [[v.index for v in f.verts] for f in bm.faces]; bm.free()
    for k, p in enumerate(puntos):
        g = grupos[color[k]]
        radial = p / (np.linalg.norm(p) + 1e-6)
        eje = radial + np.array([rnd.uniform(-0.5, 0.5) for _ in range(3)])
        eje /= np.linalg.norm(eje)
        Rm = np.array(Vector(eje).to_track_quat("Z", "Y").to_matrix())
        s_ = float(tams[k])
        vv = (vs0 * s_) @ Rm.T + p
        base = len(g["v"]); g["v"].extend(vv.tolist()); g["f"].extend([[base + i for i in f] for f in fs0])
        g["var"].extend([rnd.random()] * nv)
        sv = (sv0 * np.array([0.26, 0.20, 0.55]) * s_) @ Rm.T + p + eje * s_ * 0.1
        sb = len(g["sv"]); g["sv"].extend(sv.tolist()); g["sf"].extend([[sb + i for i in f] for f in sf0])
    arilos_objs, semillas_objs = [], []
    for c, g in enumerate(grupos):
        if not g["v"]:
            continue
        arilos_objs.append(malla_desde(f"Arilos{c}", g["v"], g["f"], [mats["arilo"]], {"var": ("POINT", "FLOAT", g["var"])}))
        semillas_objs.append(malla_desde(f"Semillas{c}", g["sv"], g["sf"], [mats["semilla"]]))
    print(f"arilos en {ncol} grupos sin solape interno")

    # ---- relleno de pulpa
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=4, radius=1.0)
    rel = bpy.context.active_object; rel.name = "Relleno"
    rel.scale = (a_cav * 0.995, a_cav * 0.995, c_cav * 0.995)
    bpy.ops.object.transform_apply(scale=True)
    rel.data.materials.append(mats["relleno"])
    bpy.ops.object.shade_smooth()

    partes = [
        {"obj": piel, "eps": 0.0, "relleno": "anillo", "interior": False, "mat_tapa": 1},
        *[{"obj": o, "eps": 0.0005 * i, "relleno": "agujeros", "interior": True, "mat_tapa": 0} for i, o in enumerate(arilos_objs)],
        {"obj": memb, "eps": 0.0, "relleno": "agujeros", "interior": True, "mat_tapa": 0},
        *[{"obj": o, "eps": 0.004, "relleno": "agujeros", "interior": True, "mat_tapa": 0} for o in semillas_objs],
        {"obj": rel, "eps": 0.003, "relleno": "agujeros", "interior": True, "mat_tapa": 0},
    ]
    for pt in partes:
        pt["obj"].location.z = -zmin
    # corona
    bpy.ops.mesh.primitive_cone_add(vertices=12, radius1=0.12, radius2=0.15, depth=0.2)
    cor = bpy.context.active_object; cor.name = "Corona"
    for v in cor.data.vertices:
        if v.co.z > 0:
            ang = math.atan2(v.co.y, v.co.x); kk = int(round(ang / (2 * math.pi / 12))) % 2
            f = 1.0 + 0.55 * kk
            v.co.x *= f; v.co.y *= f; v.co.z += 0.05 * kk - 0.02 * (1 - kk)
    cor.data.materials.append(mat_corona())
    s_ = cor.modifiers.new("sol", "SOLIDIFY"); s_.thickness = 0.015
    ztop = max(v.co.z for v in piel.data.vertices)
    cor.location = (0, 0, -zmin + ztop + 0.04)
    bpy.ops.object.shade_smooth()
    print(f"granada3d: {len(puntos)} arilos")
    return partes, cor


def cortes(n=38, a=-0.88, b=0.45):
    """Posiciones x de los cortes de izquierda a derecha."""
    return [a + i * (b - a) / (n - 1) for i in range(n)]
