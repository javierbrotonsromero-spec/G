"""Escena 3D de corte ASMR: fruta gigante + cuchillo sobre mesa de madera.

Se usa como módulo de Python con `bpy` (Blender como librería).
build_scene(cfg) crea todo; la animación la añade animar.py.
"""
import math
import random
import bmesh
import bpy
from mathutils import Vector, Matrix


# ------------------------------------------------------------------ utilidades
def limpiar():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def nodo(nt, tipo, loc=(0, 0), **props):
    n = nt.nodes.new(tipo)
    n.location = loc
    for k, v in props.items():
        setattr(n, k, v)
    return n


def material_base(nombre):
    m = bpy.data.materials.new(nombre)
    m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nodo(nt, "ShaderNodeOutputMaterial", (900, 0))
    bsdf = nodo(nt, "ShaderNodeBsdfPrincipled", (600, 0))
    nt.links.new(bsdf.outputs[0], out.inputs[0])
    return m, nt, bsdf


def entrada(bsdf, *nombres):
    for n in nombres:
        if n in bsdf.inputs:
            return bsdf.inputs[n]
    raise KeyError(nombres)


# ------------------------------------------------------------------ materiales
def mat_madera():
    """Tablones de madera con veta fina y juntas."""
    m, nt, b = material_base("Madera")
    tc = nodo(nt, "ShaderNodeTexCoord", (-1400, 0))
    sep = nodo(nt, "ShaderNodeSeparateXYZ", (-1200, -400)); nt.links.new(tc.outputs["Object"], sep.inputs[0])
    mp = nodo(nt, "ShaderNodeMapping", (-1200, 0)); mp.inputs["Scale"].default_value = (0.12, 1.0, 1.0)
    nt.links.new(tc.outputs["Object"], mp.inputs[0])
    wv = nodo(nt, "ShaderNodeTexWave", (-950, 0)); wv.wave_type = "BANDS"; wv.bands_direction = "Y"
    wv.inputs["Scale"].default_value = 14.0; wv.inputs["Distortion"].default_value = 9.0
    wv.inputs["Detail"].default_value = 6; wv.inputs["Detail Scale"].default_value = 1.6
    nt.links.new(mp.outputs[0], wv.inputs[0])
    nz = nodo(nt, "ShaderNodeTexNoise", (-950, 300)); nz.inputs["Scale"].default_value = 1.2; nz.inputs["Detail"].default_value = 4
    nt.links.new(tc.outputs["Object"], nz.inputs[0])
    ramp = nodo(nt, "ShaderNodeValToRGB", (-700, 0)); e = ramp.color_ramp.elements
    e[0].position = 0.0; e[0].color = (0.13, 0.058, 0.024, 1); e[1].position = 1.0; e[1].color = (0.24, 0.115, 0.05, 1)
    nt.links.new(wv.outputs["Fac"], ramp.inputs[0])
    var = nodo(nt, "ShaderNodeMix", (-450, 0)); var.data_type = "RGBA"; var.blend_type = "MULTIPLY"; var.inputs["Factor"].default_value = 0.35
    nt.links.new(ramp.outputs[0], var.inputs[6]); nt.links.new(nz.outputs["Color"], var.inputs[7])
    # juntas entre tablones cada 0.75 m en Y
    dv = nodo(nt, "ShaderNodeMath", (-1000, -400), operation="DIVIDE"); dv.inputs[1].default_value = 0.75
    nt.links.new(sep.outputs[1], dv.inputs[0])
    fr = nodo(nt, "ShaderNodeMath", (-850, -400), operation="FRACT"); nt.links.new(dv.outputs[0], fr.inputs[0])
    pp = nodo(nt, "ShaderNodeMath", (-700, -400), operation="PINGPONG"); pp.inputs[1].default_value = 0.5
    nt.links.new(fr.outputs[0], pp.inputs[0])
    junta = nodo(nt, "ShaderNodeMapRange", (-550, -400)); junta.inputs[1].default_value = 0.004; junta.inputs[2].default_value = 0.012
    nt.links.new(pp.outputs[0], junta.inputs[0])
    col = nodo(nt, "ShaderNodeMix", (-250, 0)); col.data_type = "RGBA"
    nt.links.new(junta.outputs[0], col.inputs["Factor"]); col.inputs[6].default_value = (0.02, 0.01, 0.005, 1); nt.links.new(var.outputs[2], col.inputs[7])
    nt.links.new(col.outputs[2], entrada(b, "Base Color"))
    rr = nodo(nt, "ShaderNodeMapRange", (-250, -250)); rr.inputs[3].default_value = 0.68; rr.inputs[4].default_value = 0.48
    nt.links.new(wv.outputs["Fac"], rr.inputs[0]); nt.links.new(rr.outputs[0], entrada(b, "Roughness"))
    hb = nodo(nt, "ShaderNodeMath", (0, -400), operation="MULTIPLY_ADD"); hb.inputs[1].default_value = 0.4
    nt.links.new(wv.outputs["Fac"], hb.inputs[0]); nt.links.new(junta.outputs[0], hb.inputs[2])
    bump = nodo(nt, "ShaderNodeBump", (200, -400)); bump.inputs["Strength"].default_value = 0.2
    nt.links.new(hb.outputs[0], bump.inputs["Height"]); nt.links.new(bump.outputs[0], entrada(b, "Normal"))
    return m


ASSETS = __import__("os").path.join(__import__("os").path.dirname(__import__("os").path.abspath(__file__)), "assets")


def mat_madera_pbr(nombre_tex="wood_table_001", escala=0.35):
    import os
    dif = os.path.join(ASSETS, f"{nombre_tex}_Diffuse_2k.jpg")
    if not os.path.exists(dif):
        return None
    m, nt, b = material_base("MaderaPBR")
    tc = nodo(nt, "ShaderNodeTexCoord", (-1200, 0))
    mp = nodo(nt, "ShaderNodeMapping", (-1000, 0)); mp.inputs["Scale"].default_value = (escala, escala, escala)
    nt.links.new(tc.outputs["Object"], mp.inputs[0])
    def img(fichero, loc, no_color=False):
        n = nodo(nt, "ShaderNodeTexImage", loc); n.image = bpy.data.images.load(os.path.join(ASSETS, fichero))
        n.projection = "BOX"; n.projection_blend = 0.2
        if no_color:
            n.image.colorspace_settings.name = "Non-Color"
        nt.links.new(mp.outputs[0], n.inputs[0])
        return n
    d = img(f"{nombre_tex}_Diffuse_2k.jpg", (-700, 200))
    r = img(f"{nombre_tex}_Rough_2k.jpg", (-700, -100), True)
    nm = img(f"{nombre_tex}_nor_gl_2k.jpg", (-700, -400), True)
    hsv = nodo(nt, "ShaderNodeHueSaturation", (-400, 200)); hsv.inputs["Value"].default_value = 0.85; hsv.inputs["Saturation"].default_value = 1.1
    nt.links.new(d.outputs["Color"], hsv.inputs["Color"]); nt.links.new(hsv.outputs[0], entrada(b, "Base Color"))
    nt.links.new(r.outputs["Color"], entrada(b, "Roughness"))
    nmap = nodo(nt, "ShaderNodeNormalMap", (-400, -400)); nmap.inputs["Strength"].default_value = 0.8
    nt.links.new(nm.outputs["Color"], nmap.inputs["Color"]); nt.links.new(nmap.outputs[0], entrada(b, "Normal"))
    return m


def mat_pared():
    m, nt, b = material_base("Pared")
    entrada(b, "Base Color").default_value = (0.36, 0.345, 0.33, 1)
    entrada(b, "Roughness").default_value = 0.9
    return m


def mat_metal():
    m, nt, b = material_base("Acero")
    entrada(b, "Base Color").default_value = (0.78, 0.79, 0.80, 1)
    entrada(b, "Metallic").default_value = 1.0
    entrada(b, "Roughness").default_value = 0.16
    tc = nodo(nt, "ShaderNodeTexCoord", (-800, 0))
    nz = nodo(nt, "ShaderNodeTexNoise", (-600, 0)); nz.inputs["Scale"].default_value = 3; nz.inputs["Detail"].default_value = 2
    mp = nodo(nt, "ShaderNodeMapping", (-700, 0)); mp.inputs["Scale"].default_value = (1, 1, 60)   # pulido cepillado
    nt.links.new(tc.outputs["Object"], mp.inputs[0]); nt.links.new(mp.outputs[0], nz.inputs[0])
    mr = nodo(nt, "ShaderNodeMapRange", (-300, 0)); mr.inputs[3].default_value = 0.06; mr.inputs[4].default_value = 0.16
    nt.links.new(nz.outputs["Fac"], mr.inputs[0]); nt.links.new(mr.outputs[0], entrada(b, "Roughness"))
    return m


def mat_mango():
    m, nt, b = material_base("Mango")
    entrada(b, "Base Color").default_value = (0.02, 0.02, 0.022, 1)
    entrada(b, "Roughness").default_value = 0.35
    return m


# ------------------------------------------------------------------ cuchillo
def crear_cuchillo(mats):
    """Cuchillo vertical de hoja ancha: la hoja está en el plano YZ (corta en
    planos x = cte), con la punta hacia abajo. Origen en la punta."""
    H, Wd, T = 3.4, 0.62, 0.016
    pts = [(0.0, 0.0), (Wd * 0.55, 0.18), (Wd * 0.62, H * 0.45), (Wd * 0.55, H), (-Wd * 0.38, H), (-Wd * 0.38, 0.55)]
    bm = bmesh.new()
    capas = []
    for sx in (-T / 2, T / 2):
        capas.append([bm.verts.new((sx * (0.2 if (y < 0.3 or x > Wd * 0.5) else 1.0), x, y)) for (x, y) in pts])
    bm.faces.new(capas[1]); bm.faces.new(list(reversed(capas[0])))
    m = len(pts)
    for i in range(m):
        a_, b_ = capas[0][i], capas[0][(i + 1) % m]
        c_, d_ = capas[1][(i + 1) % m], capas[1][i]
        bm.faces.new((a_, b_, c_, d_))
    me = bpy.data.meshes.new("Hoja"); bm.to_mesh(me); bm.free()
    hoja = bpy.data.objects.new("Hoja", me); bpy.context.collection.objects.link(hoja)
    hoja.data.materials.append(mats["acero"])
    bev = hoja.modifiers.new("bev", "BEVEL"); bev.width = 0.006; bev.segments = 3
    bpy.ops.mesh.primitive_cylinder_add(vertices=32, radius=0.09, depth=1.3, location=(0, 0.05, H + 0.62))
    mango = bpy.context.active_object; mango.name = "Mango"; mango.scale = (0.75, 1.6, 1)
    mango.data.materials.append(mats["mango"])
    bv = mango.modifiers.new("bev", "BEVEL"); bv.width = 0.03; bv.segments = 3
    bpy.ops.object.shade_smooth()
    mango.parent = hoja
    hoja.rotation_euler = (0, 0, math.radians(-12))
    return hoja


# ------------------------------------------------------------------ escena
def build_scene(cfg, fruta_mod):
    limpiar()
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.samples = cfg.get("samples", 48)
    sc.cycles.use_denoising = True
    try:
        sc.cycles.denoiser = "OPENIMAGEDENOISE"
    except Exception:
        pass
    sc.cycles.max_bounces = cfg.get("bounces", 4)
    sc.cycles.caustics_reflective = False; sc.cycles.caustics_refractive = False
    sc.cycles.use_adaptive_sampling = True; sc.cycles.adaptive_threshold = cfg.get("adaptive", 0.03)
    sc.view_settings.exposure = cfg.get("exposure", -0.25)
    sc.cycles.transparent_max_bounces = 6
    sc.render.resolution_x, sc.render.resolution_y = cfg.get("res", (1080, 1920))
    sc.render.resolution_percentage = cfg.get("scale", 100)
    sc.render.fps = cfg.get("fps", 30)
    sc.view_settings.view_transform = cfg.get("view", "AgX")
    try:
        sc.view_settings.look = cfg.get("look", "AgX - Medium High Contrast")
    except Exception:
        pass
    sc.render.film_transparent = False

    mats = {"madera": mat_madera_pbr(cfg.get("madera", "wood_table_001")) or mat_madera(), "pared": mat_pared(), "acero": mat_metal(), "mango": mat_mango()}

    # mesa
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, -0.4, -0.15))
    mesa = bpy.context.active_object; mesa.name = "Mesa"; mesa.scale = (16, 7.2, 0.3)
    bpy.ops.object.transform_apply(scale=True)
    mesa.data.materials.append(mats["madera"])
    bv = mesa.modifiers.new("bev", "BEVEL"); bv.width = 0.02; bv.segments = 3
    # pared (fondo)
    bpy.ops.mesh.primitive_plane_add(size=1, location=(0, 3.2, 3.0), rotation=(math.pi / 2, 0, 0))
    pared = bpy.context.active_object; pared.name = "Pared"; pared.scale = (20, 12, 1)
    pared.data.materials.append(mats["pared"])

    # luz: ventana grande a la izquierda + relleno + mundo gris suave
    bpy.ops.object.light_add(type="AREA", location=(-4.5, -2.5, 4.2))
    key = bpy.context.active_object; key.data.energy = cfg.get("key", 750); key.data.size = 4.0
    key.rotation_euler = (math.radians(55), 0, math.radians(-60))
    bpy.ops.object.light_add(type="AREA", location=(4.5, -3.5, 2.5))
    fill = bpy.context.active_object; fill.data.energy = 220; fill.data.size = 6
    fill.rotation_euler = (math.radians(70), 0, math.radians(55))
    bpy.ops.object.light_add(type="AREA", location=(0.5, 2.6, 4.5))
    rim = bpy.context.active_object; rim.data.energy = 450; rim.data.size = 3
    rim.rotation_euler = (math.radians(-40), 0, 0)
    world = bpy.data.worlds.new("Mundo"); sc.world = world; world.use_nodes = True
    wnt = world.node_tree; bg = wnt.nodes["Background"]
    import os
    hdri = os.path.join(ASSETS, cfg.get("hdri", "brown_photostudio_02") + "_2k.exr")
    usar_hdri = os.path.exists(hdri) and cfg.get("usar_hdri", True)
    tc = wnt.nodes.new("ShaderNodeTexCoord"); sepw = wnt.nodes.new("ShaderNodeSeparateXYZ")
    rw = wnt.nodes.new("ShaderNodeValToRGB"); rw.color_ramp.elements[0].color = (0.10, 0.09, 0.085, 1); rw.color_ramp.elements[1].color = (1.0, 0.97, 0.92, 1)
    rw.color_ramp.elements[0].position = 0.45; rw.color_ramp.elements[1].position = 0.62
    wnt.links.new(tc.outputs["Generated"], sepw.inputs[0]); wnt.links.new(sepw.outputs[2], rw.inputs[0]); wnt.links.new(rw.outputs[0], bg.inputs[0])
    bg.inputs[1].default_value = 0.30
    if usar_hdri:
        env = wnt.nodes.new("ShaderNodeTexEnvironment"); env.image = bpy.data.images.load(hdri)
        mpw = wnt.nodes.new("ShaderNodeMapping"); mpw.inputs["Rotation"].default_value = (0, 0, math.radians(cfg.get("hdri_rot", 120)))
        tcw = wnt.nodes.new("ShaderNodeTexCoord")
        wnt.links.new(tcw.outputs["Generated"], mpw.inputs[0]); wnt.links.new(mpw.outputs[0], env.inputs[0])
        wnt.links.new(env.outputs["Color"], bg.inputs[0]); bg.inputs[1].default_value = cfg.get("hdri_fuerza", 0.9)
        key.data.energy *= cfg.get("key_factor", 0.55); fill.data.energy *= 0.3; rim.data.energy *= 0.6
    # tira de luz alargada para que la hoja del cuchillo tenga un reflejo limpio
    bpy.ops.object.light_add(type="AREA", location=(2.5, -2.2, 3.2))
    tira = bpy.context.active_object; tira.data.shape = "RECTANGLE"; tira.data.size = 0.25; tira.data.size_y = 5; tira.data.energy = 260
    tira.rotation_euler = (math.radians(60), 0, math.radians(40))

    # cámara vertical, ligeramente picada
    cam_data = bpy.data.cameras.new("Cam"); cam_data.lens = cfg.get("lens", 38)
    cam = bpy.data.objects.new("Cam", cam_data); bpy.context.collection.objects.link(cam)
    cam.location = Vector(cfg.get("cam", (3.1, -4.6, 3.3)))
    objetivo = Vector(cfg.get("target", (0.35, 0, 0.62)))
    cam.rotation_euler = (objetivo - cam.location).to_track_quat("-Z", "Y").to_euler()
    sc.camera = cam
    cam_data.dof.use_dof = True; cam_data.dof.focus_distance = (objetivo - cam.location).length; cam_data.dof.aperture_fstop = cfg.get("fstop", 4.0)

    fruta = fruta_mod.crear(cfg) if hasattr(fruta_mod, "crear") else None
    import cuchillos
    cuchillo = cuchillos.crear(cfg.get("cuchillo", "chef"), mats)
    return {"fruta": fruta, "cuchillo": cuchillo, "cam": cam, "mats": mats}


# ------------------------------------------------------------------ cortar en rodajas
def rebanar(obj, cortes_x, mat_interior_idx=1):
    """Divide `obj` en rodajas con planos x = cortes_x (ordenados). Devuelve la
    lista de objetos (de -X a +X). Las caras nuevas usan el material interior."""
    src = obj.data
    piezas = []
    bordes = [-1e3] + list(cortes_x) + [1e3]
    for i in range(len(bordes) - 1):
        a, b = bordes[i], bordes[i + 1]
        bm = bmesh.new(); bm.from_mesh(src)
        for co, no, limpiar_lado in ((a, Vector((1, 0, 0)), "inner"), (b, Vector((1, 0, 0)), "outer")):
            if abs(co) > 999:
                continue
            geom = bm.verts[:] + bm.edges[:] + bm.faces[:]
            res = bmesh.ops.bisect_plane(bm, geom=geom, plane_co=(co, 0, 0), plane_no=no,
                                         clear_inner=(limpiar_lado == "inner"), clear_outer=(limpiar_lado == "outer"))
            corte = [e for e in res["geom_cut"] if isinstance(e, bmesh.types.BMEdge)]
            nuevas = bmesh.ops.holes_fill(bm, edges=corte, sides=0)["faces"]
            if nuevas:
                bmesh.ops.triangulate(bm, faces=nuevas)
            for f in bm.faces:
                if all(abs(v.co.x - co) < 1e-5 for v in f.verts):
                    f.material_index = mat_interior_idx
                    f.smooth = False
        if len(bm.verts) == 0:
            bm.free(); continue
        me = bpy.data.meshes.new(f"{obj.name}_r{i}")
        bm.to_mesh(me); bm.free()
        for m in src.materials:
            me.materials.append(m)
        o = bpy.data.objects.new(me.name, me)
        bpy.context.collection.objects.link(o)
        o.matrix_world = obj.matrix_world.copy()
        piezas.append(o)
    return piezas


def resto(obj, xc, mat_interior_idx=1, nombre=None):
    """Copia de `obj` conservando solo x < xc (con la cara del corte tapada)."""
    bm = bmesh.new(); bm.from_mesh(obj.data)
    geom = bm.verts[:] + bm.edges[:] + bm.faces[:]
    res = bmesh.ops.bisect_plane(bm, geom=geom, plane_co=(xc, 0, 0), plane_no=(1, 0, 0), clear_outer=True)
    corte = [e for e in res["geom_cut"] if isinstance(e, bmesh.types.BMEdge)]
    nuevas = bmesh.ops.holes_fill(bm, edges=corte, sides=0)["faces"]
    if nuevas:
        bmesh.ops.triangulate(bm, faces=nuevas)
    for f in bm.faces:
        if all(abs(v.co.x - xc) < 1e-5 for v in f.verts):
            f.material_index = mat_interior_idx; f.smooth = False
    me = bpy.data.meshes.new(nombre or f"{obj.name}_resto")
    bm.to_mesh(me); bm.free()
    for m in obj.data.materials:
        me.materials.append(m)
    o = bpy.data.objects.new(me.name, me); bpy.context.collection.objects.link(o)
    o.matrix_world = obj.matrix_world.copy()
    return o


def cortar_parte(obj, a=None, b=None, relleno="agujeros", mat_tapa=1, nombre=None):
    """Copia de `obj` con solo la geometría a < x < b (en coordenadas locales),
    tapando los cortes: 'agujeros' tapa cada bucle por separado (piezas cerradas
    sueltas), 'anillo' rellena entre bucles anidados (cáscara con grosor)."""
    bm = bmesh.new(); bm.from_mesh(obj.data)
    for co, lado in ((a, "inner"), (b, "outer")):
        if co is None:
            continue
        geom = bm.verts[:] + bm.edges[:] + bm.faces[:]
        res = bmesh.ops.bisect_plane(bm, geom=geom, plane_co=(co, 0, 0), plane_no=(1, 0, 0),
                                     clear_inner=(lado == "inner"), clear_outer=(lado == "outer"))
        corte = [e for e in res["geom_cut"] if isinstance(e, bmesh.types.BMEdge)]
        if not corte:
            continue
        if relleno == "anillo":
            nuevas = [f for f in bmesh.ops.triangle_fill(bm, use_beauty=True, use_dissolve=False, edges=corte)["geom"] if isinstance(f, bmesh.types.BMFace)]
        else:
            nuevas = bmesh.ops.holes_fill(bm, edges=corte, sides=0)["faces"]
            if nuevas:
                nuevas = bmesh.ops.triangulate(bm, faces=nuevas)["faces"]
        normal_ok = Vector((-1, 0, 0)) if lado == "inner" else Vector((1, 0, 0))
        for f in nuevas:
            f.material_index = min(mat_tapa, len(obj.data.materials) - 1)
            f.smooth = False
            f.normal_update()
            if f.normal.dot(normal_ok) < 0:
                f.normal_flip()
    if len(bm.verts) == 0:
        bm.free()
        return None
    me = bpy.data.meshes.new(nombre or obj.name + "_c")
    bm.to_mesh(me); bm.free()
    for m in obj.data.materials:
        me.materials.append(m)
    o = bpy.data.objects.new(me.name, me); bpy.context.collection.objects.link(o)
    o.matrix_world = obj.matrix_world.copy()
    return o
