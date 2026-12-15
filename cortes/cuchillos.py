"""Cuchillos realistas. La hoja está en el plano YZ (corta en planos x = cte),
con el FILO HACIA ABAJO a lo largo de Y: la punta mira a -Y (hacia cámara) y
el mango queda detrás (+Y). Origen: punto medio del filo.

crear(tipo, mats) -> objeto raíz (la hoja); tipos: chef, sierra, katana, carnicero, damasco
"""
import math
import bmesh
import bpy
from mathutils import Vector
from escena import material_base, nodo, entrada

TIPOS = ["chef", "sierra", "katana", "carnicero", "damasco"]


# ------------------------------------------------------------------ materiales
def mat_acero(nombre, base=(0.80, 0.81, 0.82), rugosidad=0.14, damasco=False, hamon=False):
    m, nt, b = material_base(nombre)
    tc = nodo(nt, "ShaderNodeTexCoord", (-1400, 0))
    entrada(b, "Metallic").default_value = 1.0
    try:
        entrada(b, "Anisotropic").default_value = 0.6
    except KeyError:
        pass
    # pulido cepillado a lo largo de la hoja (Y)
    mp = nodo(nt, "ShaderNodeMapping", (-1200, 0)); mp.inputs["Scale"].default_value = (40, 1.5, 40)
    nt.links.new(tc.outputs["Object"], mp.inputs[0])
    nz = nodo(nt, "ShaderNodeTexNoise", (-1000, 0)); nz.inputs["Scale"].default_value = 6; nz.inputs["Detail"].default_value = 3
    nt.links.new(mp.outputs[0], nz.inputs[0])
    rr = nodo(nt, "ShaderNodeMapRange", (-800, 0)); rr.inputs[3].default_value = rugosidad * 0.6; rr.inputs[4].default_value = rugosidad * 1.4
    nt.links.new(nz.outputs["Fac"], rr.inputs[0])
    color = nodo(nt, "ShaderNodeRGB", (-800, 300)); color.outputs[0].default_value = (*base, 1)
    col_out = color.outputs[0]
    rough_out = rr.outputs[0]
    at = nodo(nt, "ShaderNodeAttribute", (-1400, -400)); at.attribute_name = "bisel"     # 0 filo .. 1 lomo
    if damasco:
        mp2 = nodo(nt, "ShaderNodeMapping", (-1200, 400)); mp2.inputs["Scale"].default_value = (1, 1.0, 3.0)
        nt.links.new(tc.outputs["Object"], mp2.inputs[0])
        wv = nodo(nt, "ShaderNodeTexWave", (-1000, 400)); wv.wave_type = "BANDS"; wv.bands_direction = "Z"
        wv.inputs["Scale"].default_value = 9; wv.inputs["Distortion"].default_value = 14; wv.inputs["Detail"].default_value = 6
        nt.links.new(mp2.outputs[0], wv.inputs[0])
        rp = nodo(nt, "ShaderNodeValToRGB", (-800, 500)); e = rp.color_ramp.elements
        e[0].position = 0.35; e[0].color = (0.30, 0.31, 0.33, 1); e[1].position = 0.65; e[1].color = (0.86, 0.87, 0.88, 1)
        nt.links.new(wv.outputs["Fac"], rp.inputs[0])
        # el bisel pulido no muestra el patrón
        mx = nodo(nt, "ShaderNodeMix", (-500, 400)); mx.data_type = "RGBA"
        cl = nodo(nt, "ShaderNodeMapRange", (-700, -400)); cl.inputs[1].default_value = 0.30; cl.inputs[2].default_value = 0.36
        nt.links.new(at.outputs["Fac"], cl.inputs[0]); nt.links.new(cl.outputs[0], mx.inputs["Factor"])
        mx.inputs[6].default_value = (0.86, 0.87, 0.88, 1); nt.links.new(rp.outputs[0], mx.inputs[7])
        col_out = mx.outputs[2]
    if hamon:
        nh = nodo(nt, "ShaderNodeTexNoise", (-1000, 700)); nh.inputs["Scale"].default_value = 3; nh.inputs["Detail"].default_value = 4
        nt.links.new(tc.outputs["Object"], nh.inputs[0])
        lim = nodo(nt, "ShaderNodeMath", (-800, 700), operation="MULTIPLY_ADD"); lim.inputs[1].default_value = 0.25; lim.inputs[2].default_value = 0.22
        nt.links.new(nh.outputs["Fac"], lim.inputs[0])
        cmp = nodo(nt, "ShaderNodeMath", (-600, 700), operation="LESS_THAN")
        nt.links.new(at.outputs["Fac"], cmp.inputs[0]); nt.links.new(lim.outputs[0], cmp.inputs[1])
        mx = nodo(nt, "ShaderNodeMix", (-400, 600)); mx.data_type = "RGBA"
        nt.links.new(cmp.outputs[0], mx.inputs["Factor"]); nt.links.new(col_out, mx.inputs[6]); mx.inputs[7].default_value = (0.93, 0.93, 0.95, 1)
        col_out = mx.outputs[2]
        rh = nodo(nt, "ShaderNodeMix", (-400, 200)); rh.data_type = "FLOAT"
        nt.links.new(cmp.outputs[0], rh.inputs[0]); nt.links.new(rough_out, rh.inputs[2]); rh.inputs[3].default_value = 0.32
        rough_out = rh.outputs[0]
    # el filo (bisel) está más pulido y brilla más
    fi = nodo(nt, "ShaderNodeMapRange", (-600, -400)); fi.inputs[1].default_value = 0.0; fi.inputs[2].default_value = 0.3
    fi.inputs[3].default_value = 0.6; fi.inputs[4].default_value = 1.0
    nt.links.new(at.outputs["Fac"], fi.inputs[0])
    rf = nodo(nt, "ShaderNodeMath", (-300, -200), operation="MULTIPLY"); nt.links.new(rough_out, rf.inputs[0]); nt.links.new(fi.outputs[0], rf.inputs[1])
    nt.links.new(col_out, entrada(b, "Base Color")); nt.links.new(rf.outputs[0], entrada(b, "Roughness"))
    return m


def mat_madera_mango():
    m, nt, b = material_base("MangoMadera")
    tc = nodo(nt, "ShaderNodeTexCoord", (-1000, 0))
    mp = nodo(nt, "ShaderNodeMapping", (-800, 0)); mp.inputs["Scale"].default_value = (6, 0.6, 6)
    nt.links.new(tc.outputs["Object"], mp.inputs[0])
    wv = nodo(nt, "ShaderNodeTexWave", (-600, 0)); wv.bands_direction = "Y"; wv.inputs["Scale"].default_value = 4; wv.inputs["Distortion"].default_value = 8
    wv.bands_direction = "X"
    nt.links.new(mp.outputs[0], wv.inputs[0])
    rp = nodo(nt, "ShaderNodeValToRGB", (-400, 0)); e = rp.color_ramp.elements
    e[0].color = (0.06, 0.025, 0.012, 1); e[1].color = (0.20, 0.08, 0.035, 1)
    nt.links.new(wv.outputs["Fac"], rp.inputs[0]); nt.links.new(rp.outputs[0], entrada(b, "Base Color"))
    entrada(b, "Roughness").default_value = 0.35; entrada(b, "Coat Weight").default_value = 0.5; entrada(b, "Coat Roughness").default_value = 0.15
    return m


def mat_negro(nombre="Polimero", rug=0.4, trenzado=False):
    m, nt, b = material_base(nombre)
    entrada(b, "Base Color").default_value = (0.012, 0.012, 0.014, 1)
    entrada(b, "Roughness").default_value = rug
    if trenzado:
        tc = nodo(nt, "ShaderNodeTexCoord", (-800, 0))
        vo = nodo(nt, "ShaderNodeTexWave", (-600, 0)); vo.wave_type = "RINGS"; vo.inputs["Scale"].default_value = 14
        mp = nodo(nt, "ShaderNodeMapping", (-700, 0)); mp.inputs["Rotation"].default_value = (0, 0, 0.785)
        nt.links.new(tc.outputs["Object"], mp.inputs[0]); nt.links.new(mp.outputs[0], vo.inputs[0])
        bump = nodo(nt, "ShaderNodeBump", (200, -300)); bump.inputs["Strength"].default_value = 0.8
        nt.links.new(vo.outputs["Fac"], bump.inputs["Height"]); nt.links.new(bump.outputs[0], entrada(b, "Normal"))
        entrada(b, "Base Color").default_value = (0.02, 0.018, 0.03, 1)
    return m


# ------------------------------------------------------------------ geometría de la hoja
def hoja(nombre, perfil_filo, perfil_lomo, largo, grosor, alto_bisel=0.35, n=120, m=14, sierra=None, agujero=None):
    """Hoja en YZ. perfil_filo(u)/perfil_lomo(u) dan la Z del filo y del lomo para
    u in [0,1] (0 = talón en +Y, 1 = punta en -Y). El grosor va de casi 0 en el filo
    a `grosor` a partir de alto_bisel (fracción de la altura)."""
    bm = bmesh.new()
    lados = []
    capa_bisel = []
    for lado in (1, -1):
        filas = []
        for i in range(n + 1):
            u = i / n
            y = largo / 2 - u * largo
            z0 = perfil_filo(u)
            if sierra:
                paso, prof = sierra
                fase = (y / paso) % 1.0
                z0 += prof * (1 - abs(math.sin(math.pi * fase))) * (1 - max(0, u - 0.9) * 10)
            z1 = perfil_lomo(u)
            col = []
            for j in range(m + 1):
                v = j / m
                z = z0 + (z1 - z0) * v
                t = min(1.0, v / alto_bisel)
                x = lado * max(0.0004, grosor / 2 * (t ** 0.85)) * (1 - 0.6 * u ** 3)
                col.append(bm.verts.new((x, y, z)))
                if lado == 1:
                    capa_bisel.append(v)
            filas.append(col)
        lados.append(filas)
    A, B = lados
    for i in range(n):
        for j in range(m):
            bm.faces.new((A[i][j], A[i + 1][j], A[i + 1][j + 1], A[i][j + 1]))
            bm.faces.new((B[i][j + 1], B[i + 1][j + 1], B[i + 1][j], B[i][j]))
    for i in range(n):                                     # lomo y filo
        bm.faces.new((A[i][m], A[i + 1][m], B[i + 1][m], B[i][m]))
        bm.faces.new((B[i][0], B[i + 1][0], A[i + 1][0], A[i][0]))
    for i in (0, n):                                       # talón y punta
        for j in range(m):
            f = (A[i][j], A[i][j + 1], B[i][j + 1], B[i][j])
            try:
                bm.faces.new(f if i == 0 else tuple(reversed(f)))
            except ValueError:
                pass
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
    me = bpy.data.meshes.new(nombre); bm.to_mesh(me); bm.free()
    # atributo "bisel": 0 en el filo, 1 en el lomo
    at = me.attributes.new("bisel", "FLOAT", "POINT")
    zs = [v.co.z for v in me.vertices]
    for k, v in enumerate(me.vertices):
        at.data[k].value = min(1.0, abs(v.co.x) / max(1e-6, grosor / 2))
    for p in me.polygons:
        p.use_smooth = True
    o = bpy.data.objects.new(nombre, me); bpy.context.collection.objects.link(o)
    if agujero:
        cy, cz, r = agujero
        bpy.ops.mesh.primitive_cylinder_add(vertices=48, radius=r, depth=grosor * 4, location=(0, cy, cz), rotation=(0, math.pi / 2, 0))
        cut = bpy.context.active_object
        mod = o.modifiers.new("agujero", "BOOLEAN"); mod.object = cut; mod.operation = "DIFFERENCE"
        cut.hide_render = True; cut.hide_viewport = True
        bpy.context.view_layer.objects.active = o
        bpy.ops.object.modifier_apply(modifier="agujero")
        bpy.data.objects.remove(cut)
    return o


def cilindro(nombre, radio, largo, pos, mat, eje="Y", seg=48, escala=(1, 1, 1)):
    rot = {"Y": (math.pi / 2, 0, 0), "X": (0, math.pi / 2, 0), "Z": (0, 0, 0)}[eje]
    bpy.ops.mesh.primitive_cylinder_add(vertices=seg, radius=radio, depth=largo, location=pos, rotation=rot)
    o = bpy.context.active_object; o.name = nombre; o.scale = escala
    o.data.materials.append(mat)
    bv = o.modifiers.new("bev", "BEVEL"); bv.width = min(radio, largo) * 0.25; bv.segments = 4
    bpy.ops.object.shade_smooth()
    return o


def caja(nombre, dims, pos, mat, bevel=0.02):
    bpy.ops.mesh.primitive_cube_add(size=1, location=pos)
    o = bpy.context.active_object; o.name = nombre; o.scale = dims
    o.data.materials.append(mat)
    bv = o.modifiers.new("bev", "BEVEL"); bv.width = bevel; bv.segments = 4
    bpy.ops.object.shade_smooth()
    return o


# ------------------------------------------------------------------ modelos
def crear(tipo="chef", mats=None):
    tipo = tipo if tipo in TIPOS else "chef"
    piezas = []
    if tipo in ("chef", "damasco", "sierra"):
        L, Hh = 2.9, 0.62
        filo = lambda u: 0.0 + 0.32 * max(0, u - 0.62) ** 2 / 0.38 ** 2 * (1 if tipo != "sierra" else 0.35)
        lomo = lambda u: Hh * (1 - max(0, u - 0.55) / 0.45) ** 0.8 + filo(u) * max(0, u - 0.55) / 0.45 if tipo != "sierra" else Hh * 0.55 * (1 - max(0, u - 0.8) / 0.2 * 0.6)
        acero = mat_acero("Acero_" + tipo, damasco=(tipo == "damasco"), rugosidad=0.12 if tipo != "sierra" else 0.18)
        h = hoja("Hoja", filo, lomo, L, 0.026, sierra=(0.07, 0.022) if tipo == "sierra" else None)
        h.data.materials.append(acero)
        # virola + mango de madera con remaches (o polímero negro en la de sierra)
        top = (Hh if tipo != "sierra" else Hh * 0.55)
        mango_mat = mat_madera_mango() if tipo != "sierra" else mat_negro("MangoSierra", 0.55)
        vir = caja("Virola", (0.05, 0.10, top * 0.55), (0, L / 2 + 0.05, top * 0.55), acero, 0.015)
        mg = caja("Mango", (0.085, 1.0, 0.19), (0, L / 2 + 0.6, top * 0.62), mango_mat, 0.045)
        piezas += [vir, mg]
        if tipo != "sierra":
            for k in range(3):
                piezas.append(cilindro(f"Remache{k}", 0.022, 0.095, (0, L / 2 + 0.3 + k * 0.28, top * 0.62), acero, eje="X"))
    elif tipo == "katana":
        L = 3.6
        curva = lambda u: 0.10 * math.sin(math.pi * u)
        filo = lambda u: curva(u) + (0.0 if u < 0.92 else (u - 0.92) / 0.08 * 0.30)
        lomo = lambda u: curva(u) + 0.34 - (0.0 if u < 0.88 else (u - 0.88) / 0.12 * 0.04)
        acero = mat_acero("AceroKatana", base=(0.72, 0.73, 0.75), rugosidad=0.07, hamon=True)
        h = hoja("Hoja", filo, lomo, L, 0.034, alto_bisel=0.55)
        h.data.materials.append(acero)
        oro = material_base("Habaki")[0]
        b = oro.node_tree.nodes["Principled BSDF"]; entrada(b, "Base Color").default_value = (0.85, 0.6, 0.25, 1); entrada(b, "Metallic").default_value = 1; entrada(b, "Roughness").default_value = 0.25
        piezas.append(caja("Habaki", (0.05, 0.12, 0.38), (0, L / 2 + 0.06, 0.18), oro, 0.01))
        piezas.append(cilindro("Tsuba", 0.34, 0.05, (0, L / 2 + 0.15, 0.17), mat_negro("Tsuba", 0.3), eje="Y", escala=(1, 1, 0.8)))
        piezas.append(caja("Tsuka", (0.10, 1.25, 0.20), (0, L / 2 + 0.82, 0.19), mat_negro("Tsuka", 0.7, trenzado=True), 0.05))
    else:  # carnicero
        L, Hh = 2.3, 1.05
        filo = lambda u: 0.0
        lomo = lambda u: Hh
        acero = mat_acero("AceroCarnicero", rugosidad=0.2)
        h = hoja("Hoja", filo, lomo, L, 0.05, alto_bisel=0.18, agujero=(-L / 2 + 0.25, Hh - 0.22, 0.09))
        h.data.materials.append(acero)
        piezas.append(caja("Mango", (0.10, 1.0, 0.2), (0, L / 2 + 0.5, Hh * 0.72), mat_negro("MangoCarnicero", 0.45), 0.05))
        for k in range(3):
            piezas.append(cilindro(f"Remache{k}", 0.024, 0.11, (0, L / 2 + 0.2 + k * 0.3, Hh * 0.72), acero, eje="X"))
    for p in piezas:
        p.parent = h
    h["tipo"] = tipo
    return h
