"""GoldTextures material library + studio template (Blender / Cycles).

    gold(params)      polished gold of the reference: warm, saturated, broad
                      soft highlights, dark brown in the shadows
    concrete(params)  dark worn concrete: CC0 PBR maps (pores) + procedural
                      crinkled stucco relief + large tone stains + cavity
                      darkening (pointiness / AO)
    trim(params)      gold profiles on block edges and holes
    Studio(cfg)       mauve seamless backdrop, softbox key top-left, weak
                      fill right, studio HDRI (reflections only), AgX,
                      camera, Cycles settings.

Every value can be overridden from the video YAML (keys `gold`, `concrete`,
`lighting`, `camera`, `render`)."""
import math
import os

import bpy
import mathutils

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(ROOT, "assets")

GOLD_DEFAULT = {
    "color": "#F7C548",        # sRGB base (F0) colour
    "roughness": 0.16,
    "roughness_var": 0.05,     # large-scale variation (+-)
    "var_scale": 1.2,
    "coat": 0.0,
    "edge": None,              # sRGB edge (F82) tint of the metal, e.g. warmer at grazing angles
}
CONCRETE_DEFAULT = {
    "color": "#6A6866",        # sRGB mean albedo
    "roughness": 0.86,
    "pore_strength": 0.55,     # PBR normal map strength (fine pores)
    "relief_strength": 0.9,    # procedural crinkle relief
    "relief_scale": 14.0,
    "stain_strength": 0.35,    # large tone variation
    "texture_scale": 1.6,      # PBR tiles per metre
    "cavity": 0.55,            # darkening of corners / crevices
}


def srgb(h):
    h = h.lstrip("#")
    c = [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
    return tuple(x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c)


class _NT:
    def __init__(self, mat):
        mat.use_nodes = True
        self.nt = mat.node_tree
        self.nt.nodes.clear()

    def n(self, kind, x=0, y=0, **inputs):
        nd = self.nt.nodes.new(kind)
        nd.location = (x, y)
        for k, v in inputs.items():
            if k in nd.inputs:
                nd.inputs[k].default_value = v
            else:
                setattr(nd, k, v)
        return nd

    def l(self, a, b):
        self.nt.links.new(a, b)


def _img(path, colorspace="Non-Color"):
    im = bpy.data.images.load(path, check_existing=True)
    im.colorspace_settings.name = colorspace
    return im


def gold(params=None, name="Gold"):
    p = dict(GOLD_DEFAULT, **(params or {}))
    m = bpy.data.materials.new(name)
    t = _NT(m)
    out = t.n("ShaderNodeOutputMaterial", 600, 0)
    b = t.n("ShaderNodeBsdfPrincipled", 300, 0)
    b.inputs["Base Color"].default_value = (*srgb(p["color"]), 1.0)
    b.inputs["Metallic"].default_value = 1.0
    if p.get("edge"):
        b.inputs["Specular Tint"].default_value = (*srgb(p["edge"]), 1.0)
    if p["coat"] > 0:
        b.inputs["Coat Weight"].default_value = p["coat"]
        b.inputs["Coat Roughness"].default_value = 0.05
    tc = t.n("ShaderNodeTexCoord", -900, 0)
    nz = t.n("ShaderNodeTexNoise", -650, 0, Scale=p["var_scale"], Detail=2.0, Roughness=0.5)
    co = tc.outputs["Object"]
    if p.get("wear"):
        at = t.n("ShaderNodeAttribute", -900, -200, attribute_name="rest")
        co = at.outputs["Vector"]
        w = float(p["wear"])
        # cast metal: very slight waviness that bends the reflections
        n1 = t.n("ShaderNodeTexNoise", -650, -300, Scale=5.0, Detail=1.0)
        # hairline polishing marks, in two directions
        hs = []
        for j, (sx, ry) in enumerate(((9.0, 0.5), (7.0, 1.9))):
            mp = t.n("ShaderNodeMapping", -800, -500 - 200 * j)
            mp.inputs["Rotation"].default_value = (0.4 * j, ry, 0.7 + 1.1 * j)
            mp.inputs["Scale"].default_value = (sx, 230.0, 230.0)
            t.l(co, mp.inputs["Vector"])
            n2 = t.n("ShaderNodeTexNoise", -650, -500 - 200 * j, Scale=1.0, Detail=1.0)
            t.l(mp.outputs["Vector"], n2.inputs["Vector"])
            hs.append(n2)
        t.l(co, n1.inputs["Vector"])
        b1 = t.n("ShaderNodeBump", -350, -300)
        b1.inputs["Strength"].default_value = 0.5 * w
        b1.inputs["Distance"].default_value = 0.012
        t.l(n1.outputs["Fac"], b1.inputs["Height"])
        nrm = b1.outputs["Normal"]
        for n2 in hs:
            b2 = t.n("ShaderNodeBump", -150, -500)
            b2.inputs["Strength"].default_value = 0.10 * w
            b2.inputs["Distance"].default_value = 0.0006
            t.l(n2.outputs["Fac"], b2.inputs["Height"])
            t.l(nrm, b2.inputs["Normal"])
            nrm = b2.outputs["Normal"]
        t.l(nrm, b.inputs["Normal"])
        nz.inputs["Detail"].default_value = 6.0
    t.l(co, nz.inputs["Vector"])
    mr = t.n("ShaderNodeMapRange", -350, 0)
    mr.inputs["From Min"].default_value = 0.3
    mr.inputs["From Max"].default_value = 0.7
    mr.inputs["To Min"].default_value = p["roughness"] - p["roughness_var"]
    mr.inputs["To Max"].default_value = p["roughness"] + p["roughness_var"]
    t.l(nz.outputs["Fac"], mr.inputs["Value"])
    t.l(mr.outputs["Result"], b.inputs["Roughness"])
    t.l(b.outputs["BSDF"], out.inputs["Surface"])
    return m


def concrete(params=None, name="Concrete"):
    p = dict(CONCRETE_DEFAULT, **(params or {}))
    d = os.path.join(ASSETS, "concrete")
    m = bpy.data.materials.new(name)
    t = _NT(m)
    out = t.n("ShaderNodeOutputMaterial", 900, 0)
    b = t.n("ShaderNodeBsdfPrincipled", 600, 0)
    b.inputs["Specular IOR Level"].default_value = 0.4
    tc = t.n("ShaderNodeTexCoord", -1400, 0)
    mp = t.n("ShaderNodeMapping", -1200, 0)
    mp.inputs["Scale"].default_value = (p["texture_scale"],) * 3
    t.l(tc.outputs["Object"], mp.inputs["Vector"])

    def tex(fn, cs, y):
        n = t.n("ShaderNodeTexImage", -950, y)
        n.image = _img(os.path.join(d, fn), cs)
        n.projection = "BOX"
        n.projection_blend = 0.3
        t.l(mp.outputs["Vector"], n.inputs["Vector"])
        return n

    diff = tex("granular_concrete_diff_2k.jpg", "sRGB", 400)
    rough = tex("granular_concrete_rough_2k.jpg", "Non-Color", 100)
    nor = tex("granular_concrete_nor_gl_2k.jpg", "Non-Color", -200)
    stain_mp = t.n("ShaderNodeMapping", -1200, -500)
    stain_mp.inputs["Scale"].default_value = (0.35,) * 3
    t.l(tc.outputs["Object"], stain_mp.inputs["Vector"])
    stain = t.n("ShaderNodeTexImage", -950, -500)
    stain.image = _img(os.path.join(d, "concrete_floor_02_diff_1k.jpg"), "sRGB")
    stain.projection = "BOX"
    stain.projection_blend = 0.3
    t.l(stain_mp.outputs["Vector"], stain.inputs["Vector"])
    # albedo: desaturated PBR diffuse, normalised to the target mean colour
    bw = t.n("ShaderNodeRGBToBW", -650, 400)
    t.l(diff.outputs["Color"], bw.inputs["Color"])
    sbw = t.n("ShaderNodeRGBToBW", -650, -500)
    t.l(stain.outputs["Color"], sbw.inputs["Color"])
    tgt = srgb(p["color"])
    base = t.n("ShaderNodeMath", -450, 400, operation="DIVIDE")
    t.l(bw.outputs["Val"], base.inputs[0])
    base.inputs[1].default_value = 0.22          # mean of the PBR map (linear)
    st = t.n("ShaderNodeMapRange", -450, -500)
    st.inputs["From Min"].default_value = 0.05
    st.inputs["From Max"].default_value = 0.35
    st.inputs["To Min"].default_value = 1.0 - p["stain_strength"]
    st.inputs["To Max"].default_value = 1.0 + p["stain_strength"] * 0.6
    t.l(sbw.outputs["Val"], st.inputs["Value"])
    # crinkled stucco relief (procedural, layer 2)
    rid = t.n("ShaderNodeTexNoise", -950, -850, noise_type="RIDGED_MULTIFRACTAL")
    rid.inputs["Scale"].default_value = p["relief_scale"]
    rid.inputs["Detail"].default_value = 7.0
    rid.inputs["Roughness"].default_value = 0.62
    rid.inputs["Lacunarity"].default_value = 2.1
    rid.inputs["Distortion"].default_value = 0.4
    t.l(tc.outputs["Object"], rid.inputs["Vector"])
    # cavity: pointiness (concave edges darker) and crevices of the relief
    geo = t.n("ShaderNodeNewGeometry", -950, 700)
    cav = t.n("ShaderNodeMapRange", -650, 700)
    cav.inputs["From Min"].default_value = 0.42
    cav.inputs["From Max"].default_value = 0.5
    cav.inputs["To Min"].default_value = 1.0 - p["cavity"]
    cav.inputs["To Max"].default_value = 1.0
    t.l(geo.outputs["Pointiness"], cav.inputs["Value"])
    relc = t.n("ShaderNodeMapRange", -650, -850)
    relc.inputs["From Min"].default_value = 0.2
    relc.inputs["From Max"].default_value = 0.9
    relc.inputs["To Min"].default_value = 0.7
    relc.inputs["To Max"].default_value = 1.12
    t.l(rid.outputs["Fac"], relc.inputs["Value"])
    mul = None
    for src in (base.outputs[0], st.outputs["Result"], cav.outputs["Result"],
                relc.outputs["Result"]):
        if mul is None:
            mul = src
            continue
        mm = t.n("ShaderNodeMath", -200, 0, operation="MULTIPLY")
        t.l(mul, mm.inputs[0])
        t.l(src, mm.inputs[1])
        mul = mm.outputs[0]
    col = t.n("ShaderNodeCombineColor", 100, 400)
    for i, ch in enumerate(("Red", "Green", "Blue")):
        mm = t.n("ShaderNodeMath", -50, 400 - 80 * i, operation="MULTIPLY")
        t.l(mul, mm.inputs[0])
        mm.inputs[1].default_value = tgt[i]
        t.l(mm.outputs[0], col.inputs[ch])
    t.l(col.outputs["Color"], b.inputs["Base Color"])
    rr = t.n("ShaderNodeMapRange", -450, 100)
    rr.inputs["To Min"].default_value = p["roughness"] - 0.08
    rr.inputs["To Max"].default_value = min(1.0, p["roughness"] + 0.08)
    t.l(rough.outputs["Color"], rr.inputs["Value"])
    t.l(rr.outputs["Result"], b.inputs["Roughness"])
    nm = t.n("ShaderNodeNormalMap", -450, -200)
    nm.inputs["Strength"].default_value = p["pore_strength"]
    t.l(nor.outputs["Color"], nm.inputs["Color"])
    bump = t.n("ShaderNodeBump", 200, -400)
    bump.inputs["Strength"].default_value = p["relief_strength"]
    bump.inputs["Distance"].default_value = 0.02
    t.l(rid.outputs["Fac"], bump.inputs["Height"])
    t.l(nm.outputs["Normal"], bump.inputs["Normal"])
    t.l(bump.outputs["Normal"], b.inputs["Normal"])
    t.l(b.outputs["BSDF"], out.inputs["Surface"])
    return m


CONCRETE_HQ_DEFAULT = {
    "set": "concrete_floor_worn_001",   # 4K Poly Haven maps in assets/concrete4k
    "tint": "#8A8682",                  # sRGB colour the albedo is pulled towards
    "tint_amount": 0.35,
    "brightness": 1.0,
    "texture_scale": 0.9,               # map tiles per metre (4K -> ~0.25 mm/px)
    "roughness": 0.82,
    "normal_strength": 1.0,
    "bump_strength": 0.35,              # fine relief from the displacement map
    "ao_strength": 0.8,
    "edge_radius": 0.004,               # rendered rounding of every edge (Bevel node)
    "dust": 0.12,                       # lighter dust on up-facing surfaces
    "tone_var": 0.18,                   # large-scale tone variation
    "specular": 0.35,                   # sheen of the surface; low = deep black slabs
    "pores": 0.0,                       # air pockets of cast concrete (0..1)
}


def concrete_hq(params=None, name="ConcreteHQ"):
    """High-quality concrete: 4K CC0 PBR maps (albedo, AO, roughness, normal,
    displacement-as-bump), box projection, rounded rendered edges, dust on top
    faces and large-scale tone variation."""
    p = dict(CONCRETE_HQ_DEFAULT, **(params or {}))
    d = os.path.join(ASSETS, "concrete4k")
    st = p["set"]
    m = bpy.data.materials.new(name)
    t = _NT(m)
    out = t.n("ShaderNodeOutputMaterial", 1000, 0)
    b = t.n("ShaderNodeBsdfPrincipled", 700, 0)
    b.inputs["Specular IOR Level"].default_value = p["specular"]
    tc = t.n("ShaderNodeTexCoord", -1500, 0)
    mp = t.n("ShaderNodeMapping", -1300, 0)
    mp.inputs["Scale"].default_value = (p["texture_scale"],) * 3
    mp.inputs["Location"].default_value = (0.37, 0.61, 0.13)
    t.l(tc.outputs["Object"], mp.inputs["Vector"])

    def tex(kind, cs, y):
        n = t.n("ShaderNodeTexImage", -1050, y)
        n.image = _img(os.path.join(d, f"{st}_{kind}_4k.jpg"), cs)
        n.projection = "BOX"
        n.projection_blend = 0.25
        n.interpolation = "Cubic"
        t.l(mp.outputs["Vector"], n.inputs["Vector"])
        return n

    diff = tex("diff", "sRGB", 500)
    ao = tex("ao", "Non-Color", 250)
    rough = tex("rough", "Non-Color", 0)
    nor = tex("nor_gl", "Non-Color", -250)
    disp = tex("disp", "Non-Color", -500)
    # albedo = diffuse pulled towards the tint, x AO, x large tone variation, + dust
    mix = t.n("ShaderNodeMix", -700, 500)
    mix.data_type = "RGBA"
    mix.blend_type = "COLOR"
    mix.inputs["Factor"].default_value = p["tint_amount"]
    t.l(diff.outputs["Color"], mix.inputs["A"])
    mix.inputs["B"].default_value = (*srgb(p["tint"]), 1.0)
    aom = t.n("ShaderNodeMapRange", -700, 250)
    aom.inputs["To Min"].default_value = 1.0 - p["ao_strength"]
    t.l(ao.outputs["Color"], aom.inputs["Value"])
    nz = t.n("ShaderNodeTexNoise", -1050, 800, Scale=0.6, Detail=3.0, Roughness=0.55)
    t.l(tc.outputs["Object"], nz.inputs["Vector"])
    tv = t.n("ShaderNodeMapRange", -700, 800)
    tv.inputs["From Min"].default_value = 0.3
    tv.inputs["From Max"].default_value = 0.7
    tv.inputs["To Min"].default_value = (1 - p["tone_var"]) * p["brightness"]
    tv.inputs["To Max"].default_value = (1 + p["tone_var"] * 0.5) * p["brightness"]
    t.l(nz.outputs["Fac"], tv.inputs["Value"])
    k = t.n("ShaderNodeMath", -450, 400, operation="MULTIPLY")
    t.l(aom.outputs["Result"], k.inputs[0])
    t.l(tv.outputs["Result"], k.inputs[1])
    alb = t.n("ShaderNodeMix", -250, 500)
    alb.data_type = "RGBA"
    alb.blend_type = "MULTIPLY"
    alb.inputs["Factor"].default_value = 1.0
    t.l(mix.outputs["Result"], alb.inputs["A"])
    t.l(k.outputs[0], alb.inputs["B"])
    geo = t.n("ShaderNodeNewGeometry", -700, 1050)
    sep = t.n("ShaderNodeSeparateXYZ", -450, 1050)
    t.l(geo.outputs["Normal"], sep.inputs["Vector"])
    dz = t.n("ShaderNodeMapRange", -250, 1050)
    dz.inputs["From Min"].default_value = 0.5
    dz.inputs["From Max"].default_value = 1.0
    dz.inputs["To Max"].default_value = p["dust"]
    t.l(sep.outputs["Z"], dz.inputs["Value"])
    dust = t.n("ShaderNodeMix", 0, 600)
    dust.data_type = "RGBA"
    dust.blend_type = "SCREEN"
    t.l(dz.outputs["Result"], dust.inputs["Factor"])
    t.l(alb.outputs["Result"], dust.inputs["A"])
    dust.inputs["B"].default_value = (0.75, 0.72, 0.68, 1.0)
    pit = None
    if p["pores"]:
        for j, (sc, rmax) in enumerate(((9.0, 0.17), (24.0, 0.20))):
            vo = t.n("ShaderNodeTexVoronoi", -1050, -800 - 250 * j)
            vo.inputs["Scale"].default_value = sc
            nd = t.n("ShaderNodeTexNoise", -1250, -800 - 250 * j, Scale=sc * 2.5, Detail=2.0)
            t.l(tc.outputs["Object"], nd.inputs["Vector"])
            wa = t.n("ShaderNodeMix", -1150, -900 - 250 * j)
            wa.data_type = "RGBA"
            wa.blend_type = "LINEAR_LIGHT"
            wa.inputs["Factor"].default_value = 0.012
            t.l(tc.outputs["Object"], wa.inputs["A"])
            t.l(nd.outputs["Color"], wa.inputs["B"])
            t.l(wa.outputs["Result"], vo.inputs["Vector"])
            # each cell has its own pocket size; most have none
            sx = t.n("ShaderNodeSeparateColor", -900, -900 - 250 * j)
            t.l(vo.outputs["Color"], sx.inputs["Color"])
            sz = t.n("ShaderNodeMapRange", -750, -900 - 250 * j)
            sz.inputs["From Min"].default_value = 0.55
            sz.inputs["To Min"].default_value = 0.001
            sz.inputs["To Max"].default_value = rmax
            t.l(sx.outputs["Red"], sz.inputs["Value"])
            dv = t.n("ShaderNodeMath", -600, -800 - 250 * j, operation="DIVIDE")
            t.l(vo.outputs["Distance"], dv.inputs[0])
            t.l(sz.outputs["Result"], dv.inputs[1])
            m1 = t.n("ShaderNodeMapRange", -450, -800 - 250 * j)
            m1.interpolation_type = "SMOOTHSTEP"
            m1.inputs["From Min"].default_value = 0.6
            m1.inputs["From Max"].default_value = 1.05
            t.l(dv.outputs[0], m1.inputs["Value"])       # 0 in the pocket, 1 outside
            if pit is None:
                pit = m1.outputs["Result"]
            else:
                mn = t.n("ShaderNodeMath", -250, -800, operation="MINIMUM")
                t.l(pit, mn.inputs[0])
                t.l(m1.outputs["Result"], mn.inputs[1])
                pit = mn.outputs[0]
        pk = t.n("ShaderNodeMapRange", -100, -800)
        pk.inputs["To Min"].default_value = 1.0 - 0.62 * p["pores"]
        t.l(pit, pk.inputs["Value"])
        pm = t.n("ShaderNodeMix", 200, 700)
        pm.data_type = "RGBA"
        pm.blend_type = "MULTIPLY"
        pm.inputs["Factor"].default_value = 1.0
        t.l(dust.outputs["Result"], pm.inputs["A"])
        t.l(pk.outputs["Result"], pm.inputs["B"])
        t.l(pm.outputs["Result"], b.inputs["Base Color"])
    else:
        t.l(dust.outputs["Result"], b.inputs["Base Color"])
    # roughness
    rr = t.n("ShaderNodeMapRange", -700, 0)
    rr.inputs["To Min"].default_value = p["roughness"] - 0.12
    rr.inputs["To Max"].default_value = min(1.0, p["roughness"] + 0.08)
    t.l(rough.outputs["Color"], rr.inputs["Value"])
    t.l(rr.outputs["Result"], b.inputs["Roughness"])
    # normal: normal map -> rounded edges (Bevel) -> fine bump from displacement
    nm = t.n("ShaderNodeNormalMap", -700, -250)
    nm.inputs["Strength"].default_value = p["normal_strength"]
    t.l(nor.outputs["Color"], nm.inputs["Color"])
    bev = t.n("ShaderNodeBevel", -400, -250)
    bev.samples = 4
    bev.inputs["Radius"].default_value = p["edge_radius"]
    t.l(nm.outputs["Normal"], bev.inputs["Normal"])
    bump = t.n("ShaderNodeBump", 300, -350)
    bump.inputs["Strength"].default_value = p["bump_strength"]
    bump.inputs["Distance"].default_value = 0.003
    t.l(disp.outputs["Color"], bump.inputs["Height"])
    t.l(bev.outputs["Normal"], bump.inputs["Normal"])
    nout = bump.outputs["Normal"]
    if pit is not None:
        pb = t.n("ShaderNodeBump", 500, -350)
        pb.inputs["Strength"].default_value = p["pores"]
        pb.inputs["Distance"].default_value = 0.008
        t.l(pit, pb.inputs["Height"])
        t.l(nout, pb.inputs["Normal"])
        nout = pb.outputs["Normal"]
    t.l(nout, b.inputs["Normal"])
    t.l(b.outputs["BSDF"], out.inputs["Surface"])
    return m


def trim(params=None, name="Trim"):
    q = dict(GOLD_DEFAULT, **(params or {}))
    q["roughness"] = q["roughness"] + 0.04
    q["wear"] = 0
    return gold(q, name)


# ====================================================================== studio
STUDIO_DEFAULT = {
    "lighting": {
        "background": "#A58E94",
        "backdrop_top": 1.0,       # brightness of the wall
        "backdrop_floor": 0.72,    # floor darker, like the reference
        "key": 1500.0, "key_size": [4.0, 3.0], "key_loc": [-3.6, -2.6, 5.2],
        "key_color": [1.0, 0.94, 0.86],
        "fill": 120.0, "fill_loc": [4.0, -3.0, 2.2],
        "top": 260.0,
        "rim": 220.0,
        "hdri": "hdri/studio_small_09_1k.hdr", "hdri_strength": 0.35,
        "hdri_rotation": 200.0,
    },
    "camera": {"focal_length": 60.0, "location": [0.0, -5.2, 3.6],
               "target": [0.0, 0.0, 1.15], "shift_y": 0.0},
    "render": {"resolution": [1080, 1920], "render_scale": 0.6, "fps": 30,
               "samples": 32, "adaptive_threshold": 0.02, "denoise": True,
               "view_transform": "AgX", "look": "AgX - Medium High Contrast",
               "exposure": 0.0, "motion_blur": True, "shutter": 0.3, "threads": 0},
}


def mesh_object(name, verts, faces, mat=None, smooth=True):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(map(float, v)) for v in verts], [], [tuple(map(int, f)) for f in faces])
    me.update()
    if smooth:
        me.shade_smooth()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    if mat:
        me.materials.append(mat)
    return ob


def bake(ob):
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
    old = ob.data
    ob.modifiers.clear()
    ob.data = me
    bpy.data.meshes.remove(old)
    return ob


class Studio:
    def __init__(self, cfg):
        self.cfg = cfg
        bpy.ops.wm.read_factory_settings(use_empty=True)
        self.scene = bpy.context.scene
        self._render()
        self._world()
        self._backdrop()
        self._camera()
        self._lights()

    def _render(self):
        r = self.cfg["render"]
        s = self.scene
        s.render.engine = "CYCLES"
        s.cycles.device = "CPU"
        s.render.resolution_x, s.render.resolution_y = r["resolution"]
        s.render.resolution_percentage = max(1, int(round(100 * r["render_scale"])))
        if r.get("threads"):
            s.render.threads_mode = "FIXED"
            s.render.threads = int(r["threads"])
        s.render.fps = r["fps"]
        s.cycles.samples = int(r["samples"])
        s.cycles.use_adaptive_sampling = True
        s.cycles.adaptive_threshold = r["adaptive_threshold"]
        s.cycles.use_denoising = r["denoise"]
        s.cycles.denoiser = "OPENIMAGEDENOISE"
        s.cycles.max_bounces = 8
        s.cycles.diffuse_bounces = 2
        s.cycles.glossy_bounces = 5
        s.cycles.caustics_reflective = False
        s.cycles.caustics_refractive = False
        s.cycles.blur_glossy = 1.0
        s.cycles.sample_clamp_indirect = 6.0
        s.render.film_transparent = False
        s.render.image_settings.file_format = "PNG"
        s.render.image_settings.color_mode = "RGB"
        s.view_settings.view_transform = r["view_transform"]
        try:
            s.view_settings.look = r["look"]
        except TypeError:
            s.view_settings.look = "None"
        s.view_settings.exposure = r["exposure"]
        s.render.use_motion_blur = bool(r["motion_blur"])
        s.render.motion_blur_shutter = r["shutter"]

    def _world(self):
        li = self.cfg["lighting"]
        w = bpy.data.worlds.new("World")
        self.scene.world = w
        w.use_nodes = True
        nt = w.node_tree
        bg = nt.nodes["Background"]
        env = nt.nodes.new("ShaderNodeTexEnvironment")
        env.image = bpy.data.images.load(os.path.join(ASSETS, li["hdri"]))
        mp = nt.nodes.new("ShaderNodeMapping")
        mp.inputs["Rotation"].default_value = (0, 0, math.radians(li["hdri_rotation"]))
        tc = nt.nodes.new("ShaderNodeTexCoord")
        nt.links.new(tc.outputs["Generated"], mp.inputs["Vector"])
        nt.links.new(mp.outputs["Vector"], env.inputs["Vector"])
        # tint the HDRI towards the mauve studio
        mix = nt.nodes.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        mix.blend_type = "MULTIPLY"
        mix.inputs["Factor"].default_value = 0.6
        nt.links.new(env.outputs["Color"], mix.inputs["A"])
        mix.inputs["B"].default_value = (*srgb(li["background"]), 1)
        nt.links.new(mix.outputs["Result"], bg.inputs["Color"])
        bg.inputs["Strength"].default_value = li["hdri_strength"]
        if li.get("reflect"):
            # what the gold mirrors: the untinted studio, brighter than what lights the scene
            lp = nt.nodes.new("ShaderNodeLightPath")
            hs = nt.nodes.new("ShaderNodeHueSaturation")
            hs.inputs["Saturation"].default_value = 0.6
            nt.links.new(env.outputs["Color"], hs.inputs["Color"])
            b2 = nt.nodes.new("ShaderNodeBackground")
            b2.inputs["Strength"].default_value = li["reflect"]
            nt.links.new(hs.outputs["Color"], b2.inputs["Color"])
            ms = nt.nodes.new("ShaderNodeMixShader")
            nt.links.new(lp.outputs["Is Glossy Ray"], ms.inputs["Fac"])
            nt.links.new(bg.outputs[0], ms.inputs[1])
            nt.links.new(b2.outputs[0], ms.inputs[2])
            nt.links.new(ms.outputs[0], nt.nodes["World Output"].inputs["Surface"])

    def _backdrop(self):
        li = self.cfg["lighting"]
        prof = []
        y0, y1, R = -40.0, 4.5, 4.0
        for i in range(12):
            prof.append((y0 + (y1 - y0) * i / 11, 0.0))
        for i in range(1, 24):
            a = math.pi / 2 * i / 24
            prof.append((y1 + R * math.sin(a), R - R * math.cos(a)))
        for i in range(1, 8):
            prof.append((y1 + R, R + 30.0 * i / 7))
        verts, faces = [], []
        for (y, z) in prof:
            verts += [(-40.0, y, z + li.get("backdrop_z", 0.0)), (40.0, y, z + li.get("backdrop_z", 0.0))]
        for i in range(len(prof) - 1):
            a = 2 * i
            faces.append((a, a + 1, a + 3, a + 2))
        mat = bpy.data.materials.new("Backdrop")
        t = _NT(mat)
        out = t.n("ShaderNodeOutputMaterial", 600, 0)
        b = t.n("ShaderNodeBsdfPrincipled", 300, 0)
        b.inputs["Roughness"].default_value = 0.95
        b.inputs["Specular IOR Level"].default_value = 0.2
        geo = t.n("ShaderNodeNewGeometry", -600, 0)
        sep = t.n("ShaderNodeSeparateXYZ", -400, 0)
        t.l(geo.outputs["Position"], sep.inputs["Vector"])
        mr = t.n("ShaderNodeMapRange", -200, 0)
        mr.interpolation_type = "SMOOTHSTEP"
        mr.inputs["From Min"].default_value = li.get("backdrop_z", 0.0)
        mr.inputs["From Max"].default_value = li.get("backdrop_z", 0.0) + 6.0
        t.l(sep.outputs["Z"], mr.inputs["Value"])
        c = srgb(li["background"])
        ramp = t.n("ShaderNodeValToRGB", 0, 0)
        ramp.color_ramp.elements[0].color = (*[x * li["backdrop_floor"] for x in c], 1)
        ramp.color_ramp.elements[1].color = (*[x * li["backdrop_top"] for x in c], 1)
        t.l(mr.outputs["Result"], ramp.inputs["Fac"])
        t.l(ramp.outputs["Color"], b.inputs["Base Color"])
        gl = li.get("glow")
        if gl:  # soft pool of light behind the slab: depth, and the hole reads against it
            sub = t.n("ShaderNodeVectorMath", -400, 300, operation="DISTANCE")
            t.l(geo.outputs["Position"], sub.inputs[0])
            sub.inputs[1].default_value = gl["at"]
            g2 = t.n("ShaderNodeMapRange", -200, 300)
            g2.interpolation_type = "SMOOTHERSTEP"
            g2.inputs["From Max"].default_value = gl["radius"]
            g2.inputs["To Min"].default_value = gl["strength"]
            g2.inputs["To Max"].default_value = 0.0
            t.l(sub.outputs["Value"], g2.inputs["Value"])
            b.inputs["Emission Color"].default_value = (*srgb(gl["color"]), 1)
            t.l(g2.outputs["Result"], b.inputs["Emission Strength"])
        st = li.get("stars")
        if st:  # optional starfield: emissive Voronoi dots on the backdrop
            em = None
            for j, (sc, sz) in enumerate(st.get("layers", [[2.5, 0.05], [7.0, 0.035]])):
                vo = t.n("ShaderNodeTexVoronoi", -400, -300 - 200 * j)
                vo.inputs["Scale"].default_value = sc
                t.l(geo.outputs["Position"], vo.inputs["Vector"])
                r = t.n("ShaderNodeValToRGB", -200, -300 - 200 * j)
                r.color_ramp.interpolation = "EASE"
                r.color_ramp.elements[0].position = 0.0
                r.color_ramp.elements[0].color = (*st.get("color", (1, 1, 1)), 1)
                r.color_ramp.elements[1].position = sz
                r.color_ramp.elements[1].color = (0, 0, 0, 1)
                t.l(vo.outputs["Distance"], r.inputs["Fac"])
                if em is None:
                    em = r.outputs["Color"]
                else:
                    ad = t.n("ShaderNodeMix", 0, -300 - 200 * j)
                    ad.data_type = "RGBA"
                    ad.blend_type = "ADD"
                    ad.inputs["Factor"].default_value = 1.0
                    t.l(em, ad.inputs["A"])
                    t.l(r.outputs["Color"], ad.inputs["B"])
                    em = ad.outputs["Result"]
            t.l(em, b.inputs["Emission Color"])
            b.inputs["Emission Strength"].default_value = st.get("strength", 6.0)
        t.l(b.outputs["BSDF"], out.inputs["Surface"])
        bd = mesh_object("Backdrop", verts, faces, mat)
        if not li.get("mirror_backdrop", True):      # the gold mirrors the studio, not the pale floor
            bd.visible_glossy = False

    def _camera(self):
        c = self.cfg["camera"]
        cam = bpy.data.cameras.new("Camera")
        cam.lens = c["focal_length"]
        cam.sensor_fit = "HORIZONTAL"
        cam.sensor_width = 36.0
        cam.shift_y = c.get("shift_y", 0.0)
        cam.clip_end = 300
        ob = bpy.data.objects.new("Camera", cam)
        self.scene.collection.objects.link(ob)
        ob.location = c["location"]
        d = mathutils.Vector(c["target"]) - mathutils.Vector(c["location"])
        ob.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
        if c.get("fstop"):
            cam.dof.use_dof = True
            cam.dof.aperture_fstop = c["fstop"]
            cam.dof.focus_distance = d.length - c.get("focus_near", 0.25)
        self.scene.camera = ob
        self.cam = ob

    def _area(self, name, loc, target, size, energy, color=(1, 1, 1)):
        L = bpy.data.lights.new(name, "AREA")
        L.shape = "RECTANGLE"
        sx, sy = (size, size) if not isinstance(size, (list, tuple)) else size
        L.size, L.size_y = sx, sy
        L.energy = energy
        L.color = color
        if self.cfg["lighting"].get("softbox"):
            # real softbox: hot centre fading to the edges, no hard white squares on the gold
            L.use_nodes = True
            nt = L.node_tree
            em = nt.nodes["Emission"]
            ge = nt.nodes.new("ShaderNodeNewGeometry")
            sp = nt.nodes.new("ShaderNodeSeparateXYZ")
            nt.links.new(ge.outputs["Parametric"], sp.inputs[0])
            prev = None
            for ax in ("X", "Y"):
                pp = nt.nodes.new("ShaderNodeMath"); pp.operation = "PINGPONG"
                pp.inputs[1].default_value = 0.5
                nt.links.new(sp.outputs[ax], pp.inputs[0])
                mr = nt.nodes.new("ShaderNodeMapRange"); mr.interpolation_type = "SMOOTHSTEP"
                mr.inputs["From Max"].default_value = 0.42
                nt.links.new(pp.outputs[0], mr.inputs["Value"])
                if prev is None:
                    prev = mr.outputs["Result"]
                else:
                    mm = nt.nodes.new("ShaderNodeMath"); mm.operation = "MULTIPLY"
                    nt.links.new(prev, mm.inputs[0]); nt.links.new(mr.outputs["Result"], mm.inputs[1])
                    k = nt.nodes.new("ShaderNodeMath"); k.operation = "MULTIPLY"
                    k.inputs[1].default_value = 2.6
                    nt.links.new(mm.outputs[0], k.inputs[0])
                    nt.links.new(k.outputs[0], em.inputs["Strength"])
        ob = bpy.data.objects.new(name, L)
        self.scene.collection.objects.link(ob)
        ob.location = loc
        d = mathutils.Vector(target) - mathutils.Vector(loc)
        ob.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
        return ob

    def _lights(self):
        li = self.cfg["lighting"]
        tgt = tuple(li.get("light_target", (0, 0, 1.2)))
        self._area("Key", li["key_loc"], tgt, li["key_size"], li["key"], li["key_color"])
        self._area("Fill", li["fill_loc"], tgt, 3.0, li["fill"], (0.95, 0.95, 1.0))
        self._area("Top", (0.3, 0.6, 6.5), (0, 0, 1.0), 2.5, li["top"], (1.0, 0.97, 0.94))
        self._area("Rim", (2.8, 4.5, 4.0), tgt, 2.0, li["rim"], (1.0, 0.95, 0.95))
        if li.get("under"):
            # soft panels low in front of the slab: the camera looks down, so these are
            # what the gold hanging under the slab reflects (its profile reads clearly)
            for x, w, k in ((-1.5, 1.1, 1.0), (1.3, 0.8, 0.7)):
                o = self._area("Under", (x, -2.3, -1.7), (0, 0, 0.35), (w, 1.7), li["under"] * k, (1.0, 0.95, 0.86))
                o.visible_camera = False
