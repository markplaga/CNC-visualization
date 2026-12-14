"""
Spud Buddy -- an original plug-in potato toy, modelled entirely in Blender.

Run with the Blender Python module (pip install bpy) or inside Blender:

    python3 build_spud_buddy.py [out_dir] [--no-render] [--samples N]
    blender -b -P build_spud_buddy.py -- [out_dir] ...

Outputs (in out_dir, default: this folder):
    spud_buddy.blend      every piece, the assembled toy and the kit layout
    viewer/spud_buddy.glb  all pieces in their plugged-in positions (for the web viewer)
    renders/*.png         hero shot, character lineup and the full parts kit
"""
import bpy, bmesh, math, os, sys, random
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree

# --------------------------------------------------------------------------- args
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
OUT = os.path.abspath(next((a for a in argv if not a.startswith("--") and not a.isdigit()),
                           os.path.dirname(os.path.abspath(__file__))))
RENDER = "--no-render" not in argv
SAMPLES = int(argv[argv.index("--samples") + 1]) if "--samples" in argv else 96
os.makedirs(os.path.join(OUT, "renders"), exist_ok=True)
os.makedirs(os.path.join(OUT, "viewer"), exist_ok=True)
random.seed(7)

bpy.ops.wm.read_factory_settings(use_empty=True)
SCN = bpy.context.scene
D2R = math.radians


def R(x=0, y=0, z=0):
    return (D2R(x), D2R(y), D2R(z))


# --------------------------------------------------------------------------- materials
def srgb(h):
    h = h.lstrip("#")
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c)


MATS = {}


def mat(name, hexcol, rough=0.35, metal=0.0, coat=0.0, emit=0.0, transmission=0.0, alpha=1.0):
    if name in MATS:
        return MATS[name]
    m = bpy.data.materials.new(name)
    try:
        m.use_nodes = True
    except Exception:
        pass
    b = m.node_tree.nodes.get("Principled BSDF")
    col = (*srgb(hexcol), 1)
    b.inputs["Base Color"].default_value = col
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    b.inputs["Coat Weight"].default_value = coat
    if emit:
        b.inputs["Emission Color"].default_value = col
        b.inputs["Emission Strength"].default_value = emit
    if transmission:
        b.inputs["Transmission Weight"].default_value = transmission
        b.inputs["IOR"].default_value = 1.45
    if alpha < 1:
        b.inputs["Alpha"].default_value = alpha
    m.diffuse_color = col
    MATS[name] = m
    return m


def potato_mat(name, dark, light, speck):
    m = bpy.data.materials.new(name)
    try:
        m.use_nodes = True
    except Exception:
        pass
    nt = m.node_tree
    N, L = nt.nodes, nt.links
    b = N.get("Principled BSDF")
    tc = N.new("ShaderNodeTexCoord")
    noise = N.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 3.2
    noise.inputs["Detail"].default_value = 8
    ramp = N.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.3
    ramp.color_ramp.elements[0].color = (*srgb(dark), 1)
    ramp.color_ramp.elements[1].position = 0.72
    ramp.color_ramp.elements[1].color = (*srgb(light), 1)
    vor = N.new("ShaderNodeTexVoronoi")
    vor.inputs["Scale"].default_value = 11
    vramp = N.new("ShaderNodeValToRGB")
    vramp.color_ramp.elements[0].position = 0.0
    vramp.color_ramp.elements[0].color = (*srgb(speck), 1)
    vramp.color_ramp.elements[1].position = 0.07
    vramp.color_ramp.elements[1].color = (1, 1, 1, 1)
    mix = N.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.blend_type = "MULTIPLY"
    mix.inputs[0].default_value = 1.0
    a_in = [s for s in mix.inputs if s.name == "A" and s.type == "RGBA"][0]
    b_in = [s for s in mix.inputs if s.name == "B" and s.type == "RGBA"][0]
    out = [s for s in mix.outputs if s.type == "RGBA"][0]
    bump_n = N.new("ShaderNodeTexNoise")
    bump_n.inputs["Scale"].default_value = 28
    bump_n.inputs["Detail"].default_value = 6
    bump = N.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.22
    L.new(tc.outputs["Object"], noise.inputs["Vector"])
    L.new(tc.outputs["Object"], vor.inputs["Vector"])
    L.new(tc.outputs["Object"], bump_n.inputs["Vector"])
    L.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    L.new(vor.outputs["Distance"], vramp.inputs["Fac"])
    L.new(ramp.outputs["Color"], a_in)
    L.new(vramp.outputs["Color"], b_in)
    L.new(out, b.inputs["Base Color"])
    L.new(bump_n.outputs["Fac"], bump.inputs["Height"])
    L.new(bump.outputs["Normal"], b.inputs["Normal"])
    b.inputs["Roughness"].default_value = 0.72
    b.inputs["Subsurface Weight"].default_value = 0.04
    m.diffuse_color = (*srgb(light), 1)
    return m


# toy-plastic palette
WHITE = mat("white_plastic", "#f7f4ee", 0.3)
BLACK = mat("black_gloss", "#141414", 0.15, coat=0.6)
HOLE = mat("socket_hole", "#2a1a0e", 0.8)
TEAL = mat("teal_plastic", "#16a3a0", 0.3)
SUN = mat("sunny_plastic", "#ffbf1f", 0.3)
ORANGE = mat("carrot_orange", "#ff7a1a", 0.4)
PINK = mat("bubblegum", "#ff6fae", 0.3)
BERRY = mat("berry_red", "#e0284f", 0.2, coat=0.5)
LIPRED = mat("lip_red", "#d8263c", 0.3)
MOUTH = mat("mouth_dark", "#4a0f1c", 0.6)
TONGUE = mat("tongue_pink", "#ff8a9a", 0.5)
LILAC = mat("lilac_plastic", "#9b7bea", 0.32)
LEAF = mat("leaf_green", "#4dbb4a", 0.35)
LIME = mat("lime_plastic", "#9ad134", 0.35)
SKY = mat("sky_plastic", "#3d8bff", 0.3)
NAVY = mat("navy_plastic", "#23356e", 0.35)
RED = mat("red_plastic", "#e8332b", 0.3)
CREAM = mat("cream_plastic", "#fff1d0", 0.45)
MUSTARD = mat("mustard_knit", "#f2b134", 0.85)
TOMATO = mat("tomato_knit", "#ec4b3c", 0.85)
BROWN = mat("mustache_brown", "#5b3418", 0.6)
PEACH = mat("ear_peach", "#f4b27c", 0.4)
EARPINK = mat("ear_pink", "#ff8f9c", 0.4)
GOLD = mat("gold", "#ffc94a", 0.25, metal=1.0)
SILVER = mat("silver", "#d9dde3", 0.22, metal=1.0)
BRONZE = mat("bronze", "#c07a3a", 0.3, metal=1.0)
HORN = mat("horn_ivory", "#f3e6c4", 0.45)
PURPLE = mat("wizard_purple", "#5b2bb0", 0.55)
STARGLOW = mat("star_glow", "#ffe066", 0.3, emit=2.0)
GLASS = mat("lens_glass", "#cfefff", 0.05, transmission=1.0)
SHADE = mat("lens_shade", "#3a1030", 0.08, coat=1.0)
GEM_R = mat("gem_ruby", "#e0115f", 0.05, coat=1.0)
GEM_B = mat("gem_sapphire", "#1f5fff", 0.05, coat=1.0)
GEM_G = mat("gem_emerald", "#10b060", 0.05, coat=1.0)
CAPE_R = mat("cape_red", "#c8142c", 0.6)
CAPE_IN = mat("cape_lining", "#ffcf3f", 0.5)
WOOD = mat("wand_wood", "#3b2414", 0.5)
STRING = mat("string", "#eeeeee", 0.7)
BALLOON = mat("balloon_red", "#ff2a4d", 0.12, coat=1.0)
RUSSET = potato_mat("potato_russet", "#8a5a2b", "#d3a466", "#4b2e14")
SWEET = potato_mat("potato_sweet", "#7a2d52", "#c0577e", "#3a1022")


# --------------------------------------------------------------------------- mesh helpers
def link(ob):
    SCN.collection.objects.link(ob)
    return ob


def activate(ob):
    for o in list(bpy.context.selected_objects):
        o.select_set(False)
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)


def smooth(ob, angle=None):
    if ob.type != "MESH":
        return ob
    for p in ob.data.polygons:
        p.use_smooth = True
    if angle is not None:
        activate(ob)
        try:
            bpy.ops.object.shade_smooth_by_angle(angle=D2R(angle))
        except Exception:
            pass
    return ob


def apply_scale(ob):
    activate(ob)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    return ob


def apply_all(ob):
    activate(ob)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    return ob


def apply_mods(ob):
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
    ob.modifiers.clear()
    ob.data = me
    return ob


def setmat(ob, m):
    ob.data.materials.clear()
    ob.data.materials.append(m)
    return ob


PRIMS = {
    "sphere": lambda **k: bpy.ops.mesh.primitive_uv_sphere_add(**k),
    "ico": lambda **k: bpy.ops.mesh.primitive_ico_sphere_add(**k),
    "cyl": lambda **k: bpy.ops.mesh.primitive_cylinder_add(**k),
    "cone": lambda **k: bpy.ops.mesh.primitive_cone_add(**k),
    "torus": lambda **k: bpy.ops.mesh.primitive_torus_add(**k),
    "cube": lambda **k: bpy.ops.mesh.primitive_cube_add(**k),
}


def P(kind, m, loc=(0, 0, 0), rot=(0, 0, 0), scale=(1, 1, 1), flat=False, **kw):
    if kind == "sphere":
        kw.setdefault("segments", 40)
        kw.setdefault("ring_count", 20)
    if kind in ("cyl", "cone"):
        kw.setdefault("vertices", 40)
    if kind == "torus":
        kw.setdefault("major_segments", 48)
        kw.setdefault("minor_segments", 16)
    PRIMS[kind](location=loc, rotation=rot, **kw)
    ob = bpy.context.active_object
    ob.scale = scale
    setmat(ob, m)
    if not flat:
        smooth(ob, 35 if kind in ("cyl", "cone", "cube") else None)
    return ob


def box(size, loc, m, bevel=0.03, rot=(0, 0, 0), segs=4):
    ob = P("cube", m, loc=loc, rot=rot, scale=(size[0] / 2, size[1] / 2, size[2] / 2), size=2, flat=True)
    apply_scale(ob)
    if bevel:
        bv = ob.modifiers.new("bev", "BEVEL")
        bv.width = bevel
        bv.segments = segs
        apply_mods(ob)
    smooth(ob, 35)
    return ob


def tube(pts, radius, m, radii=None, cyclic=False, res=16, caps=True, name="tube"):
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth = radius
    cu.bevel_resolution = 5
    cu.resolution_u = res
    cu.use_fill_caps = caps
    sp = cu.splines.new("BEZIER")
    sp.bezier_points.add(len(pts) - 1)
    for i, (bp, p) in enumerate(zip(sp.bezier_points, pts)):
        bp.co = p
        bp.handle_left_type = bp.handle_right_type = "AUTO"
        if radii:
            bp.radius = radii[i]
    sp.use_cyclic_u = cyclic
    ob = link(bpy.data.objects.new(name, cu))
    cu.materials.append(m)
    activate(ob)
    bpy.ops.object.convert(target="MESH")
    ob = bpy.context.active_object
    return smooth(ob)


def shape2d(pts, depth, m, rot=(D2R(90), 0, 0), name="shape"):
    """Closed, filled 2D bezier outline (XY) extruded by depth, rotated into place."""
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "2D"
    cu.fill_mode = "BOTH"
    cu.extrude = depth
    cu.bevel_depth = 0.008
    cu.resolution_u = 16
    sp = cu.splines.new("BEZIER")
    sp.bezier_points.add(len(pts) - 1)
    for bp, p in zip(sp.bezier_points, pts):
        bp.co = (p[0], p[1], 0)
        bp.handle_left_type = bp.handle_right_type = "AUTO"
    sp.use_cyclic_u = True
    ob = link(bpy.data.objects.new(name, cu))
    ob.rotation_euler = rot
    cu.materials.append(m)
    activate(ob)
    bpy.ops.object.convert(target="MESH")
    return smooth(bpy.context.active_object, 40)


def star(r_out, r_in, depth, m, n=5, loc=(0, 0, 0), rot=(0, 0, 0), bevel=0.01):
    bm = bmesh.new()
    vs = []
    for i in range(2 * n):
        a = math.pi / 2 + i * math.pi / n
        r = r_out if i % 2 == 0 else r_in
        vs.append(bm.verts.new((r * math.cos(a), r * math.sin(a), -depth / 2)))
    f = bm.faces.new(vs)
    ext = bmesh.ops.extrude_face_region(bm, geom=[f])
    bmesh.ops.translate(bm, verts=[e for e in ext["geom"] if isinstance(e, bmesh.types.BMVert)],
                        vec=(0, 0, depth))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new("star")
    bm.to_mesh(me)
    bm.free()
    ob = link(bpy.data.objects.new("star", me))
    ob.location, ob.rotation_euler = loc, rot
    setmat(ob, m)
    if bevel:
        bv = ob.modifiers.new("bev", "BEVEL")
        bv.width = bevel
        bv.segments = 3
        bv.limit_method = "ANGLE"
        apply_mods(ob)
    return smooth(ob, 40)


def cut(ob, co, no):
    """Keep the half of a mesh on the +no side of the plane, and cap the cut."""
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    geom = list(bm.verts) + list(bm.edges) + list(bm.faces)
    bmesh.ops.bisect_plane(bm, geom=geom, plane_co=co, plane_no=no, clear_inner=True)
    bmesh.ops.holes_fill(bm, edges=bm.edges, sides=0)
    bm.to_mesh(ob.data)
    bm.free()
    return ob


def join(name, parts):
    tgt = link(bpy.data.objects.new(name, bpy.data.meshes.new(name)))
    activate(tgt)
    for p in parts:
        p.select_set(True)
    bpy.ops.object.join()
    tgt.name = name
    tgt.data.name = name
    return tgt


def stripes(ob, mats, fn):
    """Assign alternating materials per face; fn(face_center)->index."""
    ob.data.materials.clear()
    for m in mats:
        ob.data.materials.append(m)
    for p in ob.data.polygons:
        p.material_index = fn(p.center) % len(mats)
    return ob


def peg_y():
    return P("cyl", WHITE, loc=(0, 0.13, 0), rot=R(90), radius=0.045, depth=0.26, vertices=20)


def peg_z():
    return P("cyl", WHITE, loc=(0, 0, -0.12), radius=0.05, depth=0.26, vertices=20)


# --------------------------------------------------------------------------- the body
BZ = 1.55


def make_body():
    bpy.ops.mesh.primitive_uv_sphere_add(segments=112, ring_count=56, radius=1, location=(0, 0, BZ))
    body = bpy.context.active_object
    body.scale = (0.95, 0.85, 1.2)
    apply_all(body)
    t1 = bpy.data.textures.new("lumps", "CLOUDS")
    t1.noise_scale = 0.75
    t2 = bpy.data.textures.new("bulge", "CLOUDS")
    t2.noise_scale = 1.8
    d1 = body.modifiers.new("lumps", "DISPLACE")
    d1.texture, d1.strength = t1, 0.07
    d2 = body.modifiers.new("bulge", "DISPLACE")
    d2.texture, d2.strength = t2, 0.10
    apply_mods(body)
    # a few shallow potato "eyes" pressed into the skin
    bm = bmesh.new()
    bm.from_mesh(body.data)
    bm.verts.ensure_lookup_table()
    c = Vector((0, 0, BZ))
    for d in [(0.8, 0.5, 0.6), (-0.7, 0.8, -0.2), (0.6, 0.9, -0.7), (-0.9, 0.3, 0.9), (0.2, 1, 0.3),
              (0.95, -0.25, -0.75), (-0.6, -0.4, -0.95)]:
        d = Vector(d).normalized()
        for v in bm.verts:
            w = (v.co - c).normalized().dot(d)
            if w > 0.995:
                v.co -= (v.co - c).normalized() * 0.035 * (w - 0.995) / 0.005
    bm.to_mesh(body.data)
    bm.free()
    setmat(body, RUSSET)
    smooth(body)
    body.name = "body_core"
    return body


body_core = make_body()
_dg = bpy.context.evaluated_depsgraph_get()
BVH = BVHTree.FromObject(body_core, _dg)
CENTER = Vector((0, 0, BZ))


def surf_from(origin, d):
    d = Vector(d).normalized()
    hit, n, _, _ = BVH.ray_cast(Vector(origin), d)
    if hit is None:
        raise RuntimeError(f"no surface hit along {d}")
    n = n if n.dot(d) > 0 else -n
    return hit, (n + d * 2).normalized()


def surf(d):
    return surf_from(CENTER, d)


def face_matrix(d, inset=0.035, scale=1.0):
    p, n = surf(d)
    q = Vector((0, -1, 0)).rotation_difference(n)
    return Matrix.Translation(p - n * inset) @ q.to_matrix().to_4x4() @ Matrix.Scale(scale, 4)


DIRS = {
    "eye_L": (0.34, -1, 0.42), "eye_R": (-0.34, -1, 0.42), "nose": (0, -1, 0.08),
    "mouth": (0, -1, -0.33), "ear_L": (1, 0.05, 0.3), "ear_R": (-1, 0.05, 0.3),
    "arm_L": (1, 0.0, -0.2), "arm_R": (-1, 0.0, -0.2), "neck": (0, -1, -0.72),
    "badge": (0.5, -1, -0.5), "back": (0, 1, 0.05),
}
TOP_P, _ = surf((0, 0, 1))
TOP_M = Matrix.Translation(TOP_P - Vector((0, 0, 0.3)))
FEET_M = Matrix.Identity(4)

# socket holes in the potato for every peg
holes = []
for key, d in list(DIRS.items()) + [("top", (0, 0, 1))]:
    p, n = surf(d)
    h = P("cyl", HOLE, radius=0.06, depth=0.03, vertices=24)
    h.matrix_world = Matrix.Translation(p - n * 0.008) @ Vector((0, 0, 1)).rotation_difference(n).to_matrix().to_4x4()
    holes.append(h)
for x in (-0.3, 0.3):  # foot pegs underneath
    p, n = surf_from((x, 0, BZ), (0, 0, -1))
    h = P("cyl", HOLE, loc=p, radius=0.06, depth=0.03, vertices=24)
    holes.append(h)

# --------------------------------------------------------------------------- part registry
PARTS = []  # each: dict(slot, key, label, obj, placements=[Matrix], kind)


def reg(slot, key, label, ob, placements, kind="face"):
    ob.name = f"PART_{slot}_{key}"
    ob.data.name = ob.name
    PARTS.append(dict(slot=slot, key=key, label=label, obj=ob, placements=placements, kind=kind))
    return ob


# ================================================================ EYES (outward = -Y, peg +Y)
def eye_base(iris_mat):
    sclera = P("sphere", WHITE, loc=(0, -0.02, 0), scale=(1, 0.6, 1), radius=0.2)
    iris = P("sphere", iris_mat, loc=(0, -0.128, -0.015), scale=(1, 0.42, 1), radius=0.1)
    pupil = P("sphere", BLACK, loc=(0, -0.152, -0.015), scale=(1, 0.42, 1), radius=0.058)
    glint = P("sphere", mat("glint", "#ffffff", 0.1, emit=0.6), loc=(0.035, -0.172, 0.025), radius=0.022)
    return [sclera, iris, pupil, glint, peg_y()]


def make_goggle_eye():
    parts = eye_base(TEAL)
    parts.append(P("torus", SUN, loc=(0, -0.035, 0), rot=R(90), major_radius=0.2, minor_radius=0.038))
    return join("goggle_eye", parts)


def make_sleepy_eye():
    parts = eye_base(SKY)
    lid = P("sphere", LILAC, radius=0.215, segments=48, ring_count=24)
    cut(lid, (0, 0, -0.01), (0, 0, 1))
    lid.location, lid.scale, lid.rotation_euler = (0, -0.02, 0), (1, 0.66, 1), R(-14)
    parts.append(lid)
    for i, x in enumerate((-0.12, 0, 0.12)):
        parts.append(P("cone", BLACK, loc=(x, -0.15, -0.025), rot=R(150, x * 160, 0),
                       radius1=0.018, radius2=0.002, depth=0.09, vertices=10))
    return join("sleepy_eye", parts)


ge = make_goggle_eye()
reg("eyes", "goggle", "Goggle Eyes", ge, [face_matrix(DIRS["eye_L"]), face_matrix(DIRS["eye_R"])])
se = make_sleepy_eye()
reg("eyes", "sleepy", "Sleepy Eyes", se, [face_matrix(DIRS["eye_L"]), face_matrix(DIRS["eye_R"])])


# ================================================================ NOSES
def make_carrot():
    cone = P("cone", ORANGE, loc=(0, -0.19, 0), rot=R(90), radius1=0.105, radius2=0.012, depth=0.44)
    rings = [P("torus", mat("carrot_ridge", "#e65f0a", 0.5), loc=(0, -0.06 - i * 0.09, 0), rot=R(90),
               major_radius=0.1 - i * 0.022 - 0.008, minor_radius=0.008, major_segments=32, minor_segments=8)
             for i in range(3)]
    return join("carrot_nose", [cone, *rings, peg_y()])


def make_berry():
    berry = P("sphere", BERRY, loc=(0, -0.09, 0), scale=(1, 0.95, 0.92), radius=0.15)
    seeds = []
    n = 40
    for i in range(n):
        y = 1 - 2 * (i + 0.5) / n
        r = math.sqrt(1 - y * y)
        a = i * 2.399963
        v = Vector((r * math.cos(a), y, r * math.sin(a)))
        if v.y < 0.1:
            p = Vector((0, -0.09, 0)) + Vector((v.x * 0.15, v.y * 0.143, v.z * 0.138))
            s = P("sphere", SUN, loc=p, radius=0.011, segments=10, ring_count=6)
            seeds.append(s)
    leaf = star(0.09, 0.03, 0.02, LEAF, n=5, loc=(0, 0.03, 0.08), rot=R(-60))
    return join("berry_nose", [berry, *seeds, leaf, peg_y()])


reg("nose", "carrot", "Carrot Nose", make_carrot(), [face_matrix(DIRS["nose"], 0.02)])
reg("nose", "berry", "Berry Nose", make_berry(), [face_matrix(DIRS["nose"], 0.03)])


# ================================================================ MOUTHS
def curve_back(ob, k):
    for v in ob.data.vertices:
        v.co.y += k * v.co.x * v.co.x
    return ob


def make_grin():
    outline = [(-0.32, 0.07), (0, -0.01), (0.32, 0.07), (0.17, -0.12), (0, -0.18), (-0.17, -0.12)]
    inner = shape2d(outline, 0.03, MOUTH)
    lip = tube([(x, -0.03, z) for x, z in outline], 0.034, LIPRED, cyclic=True)
    teeth = [box((0.062, 0.03, 0.06), (sx * 0.042, -0.04, -0.04), WHITE, 0.012) for sx in (-1, 1)]
    tongue = P("sphere", TONGUE, loc=(0.04, -0.02, -0.12), scale=(1.3, 0.5, 0.6), radius=0.08)
    m = join("grin_mouth", [inner, lip, *teeth, tongue])
    curve_back(m, 0.7)
    return join("grin_mouth", [m, peg_y()])


def make_whoa():
    ring = P("torus", LIPRED, loc=(0, -0.03, 0), rot=R(90), scale=(1, 1, 1.25), major_radius=0.11,
             minor_radius=0.045)
    hole = P("cyl", MOUTH, loc=(0, -0.01, 0), rot=R(90), scale=(1, 1.25, 1), radius=0.1, depth=0.04)
    return join("whoa_mouth", [ring, hole, peg_y()])


def make_mustache():
    pts = [(-0.33, 0.0, 0.2), (-0.4, -0.02, 0.09), (-0.3, -0.05, -0.02), (-0.14, -0.08, 0.0),
           (0, -0.09, -0.03), (0.14, -0.08, 0.0), (0.3, -0.05, -0.02), (0.4, -0.02, 0.09), (0.33, 0.0, 0.2)]
    rad = [0.12, 0.3, 0.75, 1.0, 0.75, 1.0, 0.75, 0.3, 0.12]
    m = tube(pts, 0.085, BROWN, radii=rad, res=24)
    for v in m.data.vertices:  # flatten front-to-back
        v.co.y = -0.05 + (v.co.y + 0.05) * 0.55
    curve_back(m, 0.45)
    return join("handlebar_mustache", [m, peg_y()])


reg("mouth", "grin", "Gap-Tooth Grin", make_grin(), [face_matrix(DIRS["mouth"], 0.02)])
reg("mouth", "whoa", "Whoa Mouth", make_whoa(), [face_matrix(DIRS["mouth"], 0.02)])
reg("mouth", "mustache", "Handlebar Mustache", make_mustache(), [face_matrix(DIRS["mouth"], 0.03)])


# ================================================================ EARS
def make_elf_ear():
    outer = P("cone", PEACH, loc=(0, -0.16, 0.12), rot=R(55), scale=(0.42, 1, 1), radius1=0.15,
              radius2=0.008, depth=0.5)
    inner = P("cone", EARPINK, loc=(0, -0.15, 0.1), rot=R(55), scale=(0.5, 1, 1), radius1=0.1,
              radius2=0.006, depth=0.36)
    stud = P("sphere", GOLD, loc=(0, -0.08, -0.06), radius=0.03, segments=16, ring_count=8)
    return join("elf_ear", [outer, inner, stud, peg_y()])


reg("ears", "elf", "Pointy Ears", make_elf_ear(),
    [face_matrix(DIRS["ear_L"], 0.03), face_matrix(DIRS["ear_R"], 0.03)])


def make_headphones():
    parts = []
    tops = []
    for sx in (1, -1):
        p, n = surf((sx, 0.05, 0.3))
        q = Vector((0, 0, 1)).rotation_difference(n).to_matrix().to_4x4()
        cup = P("cyl", NAVY, radius=0.21, depth=0.16, vertices=40)
        cup.matrix_world = Matrix.Translation(p + n * 0.06) @ q
        pad = P("torus", BLACK, major_radius=0.17, minor_radius=0.05)
        pad.matrix_world = Matrix.Translation(p + n * 0.0) @ q
        cap = P("cyl", SUN, radius=0.12, depth=0.03, vertices=32)
        cap.matrix_world = Matrix.Translation(p + n * 0.145) @ q
        parts += [cup, pad, cap]
        tops.append(p + n * 0.06 + Vector((0, 0, 0.2)))
    zt = TOP_P.z
    band = tube([tops[0], (0.82, 0, zt - 0.3), (0.45, 0, zt + 0.02), (0, 0, zt + 0.1),
                 (-0.45, 0, zt + 0.02), (-0.82, 0, zt - 0.3), tops[1]], 0.045, NAVY)
    pad = tube([(0.32, 0, zt + 0.06), (0, 0, zt + 0.13), (-0.32, 0, zt + 0.06)], 0.06, BLACK)
    mic = tube([tops[1] + Vector((-0.08, -0.05, -0.28)), (-0.85, -0.45, BZ - 0.05),
                (-0.5, -0.75, BZ - 0.25)], 0.018, BLACK)
    mtip = P("sphere", BLACK, loc=(-0.5, -0.75, BZ - 0.25), radius=0.05)
    return join("headphones", parts + [band, pad, mic, mtip])


reg("ears", "headphones", "Headphones", make_headphones(), [Matrix.Identity(4)], kind="world")


# ================================================================ ARMS
def make_arm(side, pose):
    """side: +1 = toy's left (+X), -1 = toy's right. Outward is local -Y."""
    if pose == "down":
        pts = [(0, 0.12, 0), (0, -0.2, -0.03), (0, -0.42, -0.16), (0, -0.52, -0.4), (0, -0.48, -0.62)]
        hand = Vector((0, -0.47, -0.76))
        sgn = 1
    else:
        pts = [(0, 0.12, 0), (0, -0.25, 0.05), (0, -0.46, 0.25), (0, -0.53, 0.55), (0, -0.48, 0.8)]
        hand = Vector((0, -0.47, 0.94))
        sgn = -1
    arm = tube(pts, 0.05, LIME)
    cuff = P("torus", WHITE, loc=Vector(pts[-1]) + Vector((0, 0, -0.02 * sgn)), major_radius=0.07,
             minor_radius=0.03)
    mitt = P("sphere", SUN, loc=hand, scale=(0.75, 0.85, 1.05), radius=0.13)
    tx = -0.1 * side  # thumb always toward the front of the toy
    thumb = P("sphere", SUN, loc=hand + Vector((tx, 0, 0.03 * sgn)), rot=R(0, -25 * side * sgn, 0),
              scale=(1, 1, 1.5), radius=0.05)
    ob = join(f"arm_{pose}", [arm, cuff, mitt, thumb, peg_y()])
    return ob, hand


armL, handL_local = make_arm(1, "down")
armR_down, _ = make_arm(-1, "down")
armR_wave, _ = make_arm(-1, "wave")
ML, MR = face_matrix(DIRS["arm_L"], 0.06), face_matrix(DIRS["arm_R"], 0.06)
HAND_L = ML @ handL_local


# Arms slot: the toy's left arm is always relaxed (it holds things); the right arm changes pose.
def arm_set(name, right):
    a = link(bpy.data.objects.new("tmpL", armL.data.copy()))
    a.matrix_world = ML
    b = link(bpy.data.objects.new("tmpR", right.data.copy()))
    b.matrix_world = MR
    return join(name, [a, b])


_relaxed = arm_set("arms_relaxed", armR_down)
_wave = arm_set("arms_wave", armR_wave)
for o in (armL, armR_down, armR_wave):
    bpy.data.objects.remove(o)
reg("arms", "relaxed", "Bendy Arms", _relaxed, [Matrix.Identity(4)], kind="world")
reg("arms", "wave", "Waving Arms", _wave, [Matrix.Identity(4)], kind="world")


# ================================================================ FEET (stand under the body)
def make_sneakers():
    parts = []
    for sx in (-0.3, 0.3):
        upper = P("sphere", SKY, loc=(sx, -0.12, 0.17), scale=(0.25, 0.42, 0.17), radius=1, segments=48,
                  ring_count=24)
        cut(upper, (0, 0, -0.35), (0, 0, 1))
        sole = box((0.52, 0.92, 0.09), (sx, -0.12, 0.05), WHITE, 0.04)
        toe = P("sphere", WHITE, loc=(sx, -0.42, 0.12), scale=(0.2, 0.14, 0.1), radius=1)
        collar = P("torus", NAVY, loc=(sx, 0.05, 0.3), major_radius=0.15, minor_radius=0.04)
        laces = [P("cyl", WHITE, loc=(sx, -0.38 + i * 0.09, 0.3 - i * 0.0), rot=R(0, 90, 0),
                   radius=0.016, depth=0.2, vertices=12) for i in range(3)]
        for i, l in enumerate(laces):
            l.location.z = 0.255 + i * 0.03
        stripe = P("torus", SUN, loc=(sx, -0.08, 0.16), rot=R(90, 0, 90), scale=(1, 0.75, 1),
                   major_radius=0.13, minor_radius=0.02, major_segments=40)
        peg = P("cyl", WHITE, loc=(sx, 0, 0.42), radius=0.05, depth=0.26, vertices=20)
        parts += [upper, sole, toe, collar, *laces, stripe, peg]
    return join("sneakers", parts)


def make_rain_boots():
    parts = []
    for sx in (-0.3, 0.3):
        leg = P("cyl", SUN, loc=(sx, 0, 0.24), radius=0.18, depth=0.4, vertices=40)
        toe = P("sphere", SUN, loc=(sx, -0.2, 0.12), scale=(0.18, 0.26, 0.12), radius=1)
        sole = box((0.4, 0.72, 0.07), (sx, -0.1, 0.035), NAVY, 0.03)
        rim = P("torus", NAVY, loc=(sx, 0, 0.44), major_radius=0.18, minor_radius=0.03)
        dot = star(0.06, 0.025, 0.02, RED, loc=(sx, -0.18, 0.3), rot=R(90))
        peg = P("cyl", WHITE, loc=(sx, 0, 0.5), radius=0.05, depth=0.2, vertices=20)
        parts += [leg, toe, sole, rim, dot, peg]
    return join("rain_boots", parts)


reg("feet", "sneakers", "Sneakers", make_sneakers(), [FEET_M], kind="world")
reg("feet", "boots", "Rain Boots", make_rain_boots(), [FEET_M], kind="world")


# ================================================================ HATS (origin = top-0.3, +Z up)
def dome(r, m, sx=1.0, sy=0.92, sz=0.82, z=0.0):
    d = P("sphere", m, radius=r, segments=56, ring_count=28)
    cut(d, (0, 0, -0.001), (0, 0, 1))
    d.location, d.scale = (0, 0, z), (sx, sy, sz)
    return d


def make_beanie():
    d = dome(0.68, TOMATO)
    apply_scale(d)
    stripes(d, [TOMATO, CREAM], lambda c: int((c.z + 0.02) / 0.11))
    cuff = P("torus", MUSTARD, loc=(0, 0, 0.04), scale=(1, 0.92, 1), major_radius=0.66, minor_radius=0.1)
    pom = P("ico", MUSTARD, loc=(0, 0, 0.64), radius=0.16, subdivisions=4)
    t = bpy.data.textures.new("fuzz", "CLOUDS")
    t.noise_scale = 0.04
    dm = pom.modifiers.new("f", "DISPLACE")
    dm.texture, dm.strength = t, 0.05
    apply_mods(pom)
    smooth(pom)
    return join("beanie", [d, cuff, pom, peg_z()])


def make_propeller_cap():
    d = dome(0.68, SKY)
    apply_scale(d)
    stripes(d, [SKY, SUN, RED], lambda c: int((math.atan2(c.y, c.x) + math.pi) / (math.pi / 3)))
    brim = P("cyl", SKY, loc=(0, -0.5, 0.03), scale=(1, 0.75, 1), radius=0.48, depth=0.035, vertices=48)
    apply_scale(brim)
    cut(brim, (0, -0.42, 0), (0, -1, 0))
    button = P("sphere", RED, loc=(0, 0, 0.56), radius=0.06)
    stem = P("cyl", WHITE, loc=(0, 0, 0.64), radius=0.02, depth=0.18, vertices=12)
    hub = P("sphere", RED, loc=(0, 0, 0.74), radius=0.045)
    blades = [box((0.42, 0.11, 0.02), (sx * 0.24, 0, 0.74), SUN if sx > 0 else TEAL, 0.008,
                  rot=R(sx * 18, 0, 0)) for sx in (-1, 1)]
    return join("propeller_cap", [d, brim, button, stem, hub, *blades, peg_z()])


def make_chef_hat():
    band = P("cyl", WHITE, loc=(0, 0, 0.17), scale=(1, 0.92, 1), radius=0.66, depth=0.36, vertices=56)
    puffs = [P("sphere", WHITE, loc=(0.42 * math.cos(a), 0.38 * math.sin(a), 0.5), radius=0.32)
             for a in [i * math.tau / 7 for i in range(7)]]
    top = P("sphere", WHITE, loc=(0, 0, 0.6), radius=0.42)
    trim = P("torus", RED, loc=(0, 0, 0.02), scale=(1, 0.92, 1), major_radius=0.66, minor_radius=0.04)
    return join("chef_hat", [band, *puffs, top, trim, peg_z()])


def make_wizard_hat():
    brim = P("cyl", PURPLE, loc=(0, 0, 0.02), scale=(1, 0.92, 1), radius=1.0, depth=0.04, vertices=64)
    brim2 = P("torus", PURPLE, loc=(0, 0, 0.02), scale=(1, 0.92, 1), major_radius=1.0, minor_radius=0.03,
              major_segments=64)
    band = P("cyl", SUN, loc=(0, 0, 0.08), scale=(1, 0.92, 1), radius=0.67, depth=0.12, vertices=56)
    cone = P("cone", PURPLE, loc=(0, 0, 0.7), scale=(1, 0.92, 1), radius1=0.66, radius2=0.03, depth=1.4,
             vertices=56)
    bm_ = [cone]
    for a, h, s in [(200, 0.35, 0.12), (260, 0.75, 0.09), (320, 0.45, 0.07), (230, 1.05, 0.06), (300, 0.95, 0.05)]:
        r = 0.66 * (1 - h / 1.4) + 0.01
        ang = D2R(a)
        pos = Vector((r * math.cos(ang), r * 0.92 * math.sin(ang), h))
        s_ = star(s, s * 0.42, 0.02, STARGLOW)
        s_.matrix_world = Matrix.Translation(pos) @ Vector((0, 0, 1)).rotation_difference(
            Vector((math.cos(ang), math.sin(ang), 0.45)).normalized()).to_matrix().to_4x4()
        bm_.append(s_)
    tip = join("wiz_cone", bm_)
    apply_all(tip)
    sd = tip.modifiers.new("bend", "SIMPLE_DEFORM")
    sd.deform_method, sd.deform_axis, sd.angle = "BEND", "X", D2R(-55)
    sd.origin = None
    apply_mods(tip)
    smooth(tip, 40)
    return join("wizard_hat", [brim, brim2, band, tip, peg_z()])


def make_crown():
    n = 8
    bm = bmesh.new()
    rings = []
    for z, spiky in ((0.0, False), (1, True)):
        ring = []
        for i in range(n * 2 * 4):
            a = i * math.tau / (n * 8)
            if spiky:
                t = (i % 8) / 8
                zz = 0.28 + 0.2 * (1 - abs(t - 0.5) * 2)
            else:
                zz = 0.0
            ring.append(bm.verts.new((0.6 * math.cos(a), 0.55 * math.sin(a), zz)))
        rings.append(ring)
    k = len(rings[0])
    for i in range(k):
        bm.faces.new([rings[0][i], rings[0][(i + 1) % k], rings[1][(i + 1) % k], rings[1][i]])
    me = bpy.data.meshes.new("crown")
    bm.to_mesh(me)
    bm.free()
    c = link(bpy.data.objects.new("crown_band", me))
    setmat(c, GOLD)
    so = c.modifiers.new("solid", "SOLIDIFY")
    so.thickness = 0.04
    bv = c.modifiers.new("bev", "BEVEL")
    bv.width, bv.segments, bv.limit_method = 0.01, 2, "ANGLE"
    apply_mods(c)
    smooth(c, 35)
    gems, balls = [], []
    for i in range(n):
        a = (i * 8 + 4) * math.tau / (n * 8)
        gm = [GEM_R, GEM_B, GEM_G][i % 3]
        x, y = 0.62 * math.cos(a), 0.57 * math.sin(a)
        g = P("sphere", gm, loc=(x, y, 0.15), radius=0.05, scale=(1, 1, 1.3))
        balls.append(P("sphere", GOLD, loc=(0.6 * math.cos(a), 0.55 * math.sin(a), 0.5), radius=0.035))
        gems.append(g)
    rim = P("torus", GOLD, loc=(0, 0, 0.0), scale=(1, 0.92, 1), major_radius=0.6, minor_radius=0.035)
    return join("crown", [c, *gems, *balls, rim, peg_z()])


def make_viking():
    d = dome(0.7, SILVER)
    band = P("torus", BRONZE, loc=(0, 0, 0.04), scale=(1, 0.92, 1), major_radius=0.7, minor_radius=0.06)
    ridge = P("torus", BRONZE, rot=R(0, 0, 90), scale=(1, 1, 1), major_radius=0.58, minor_radius=0.04)
    ridge.scale = (0.92, 1, 1)
    ridge.rotation_euler = R(90, 0, 90)
    cut_r = ridge
    apply_all(cut_r)
    cut(cut_r, (0, 0, 0.02), (0, 0, 1))
    horns = []
    for sx in (-1, 1):
        horns.append(tube([(sx * 0.5, 0, 0.32), (sx * 0.85, 0, 0.45), (sx * 1.0, 0, 0.75), (sx * 0.92, 0, 1.0)],
                          0.13, HORN, radii=[1.0, 0.75, 0.4, 0.06], res=24))
    rivets = [P("sphere", BRONZE, loc=(0.7 * math.cos(a), 0.65 * math.sin(a), 0.09), radius=0.025,
                segments=12, ring_count=6) for a in [i * math.tau / 16 for i in range(16)]]
    return join("viking_helmet", [d, band, cut_r, *horns, *rivets, peg_z()])


reg("hat", "beanie", "Pom-Pom Beanie", make_beanie(), [TOP_M], kind="top")
reg("hat", "propeller", "Propeller Cap", make_propeller_cap(), [TOP_M], kind="top")
reg("hat", "chef", "Chef's Toque", make_chef_hat(), [TOP_M], kind="top")
reg("hat", "wizard", "Wizard Hat", make_wizard_hat(), [TOP_M], kind="top")
reg("hat", "crown", "Royal Crown", make_crown(), [TOP_M @ Matrix.Translation((0, 0, 0.08))], kind="top")
reg("hat", "viking", "Horned Helmet", make_viking(), [TOP_M], kind="top")

# ================================================================ EYEWEAR (world-built around eye sockets)
EYE_FRONT = []
for k in ("eye_L", "eye_R"):
    p, n = surf(DIRS[k])
    EYE_FRONT.append(p + n * 0.2)
EX = abs(EYE_FRONT[0].x)
GL_ORIGIN = (EYE_FRONT[0] + EYE_FRONT[1]) / 2 + Vector((0, -0.04, 0))


def temples(m, outer):
    parts = []
    for sx in (-1, 1):
        parts.append(tube([(sx * outer, 0, 0.02), (sx * (outer + 0.12), 0.15, 0.02), (sx * 0.86, 0.6, 0.0)],
                          0.02, m))
    return parts


def make_round_glasses():
    parts = []
    for sx in (-1, 1):
        parts.append(P("torus", GOLD, loc=(sx * EX, 0, 0), rot=R(90), major_radius=0.23, minor_radius=0.022,
                       minor_segments=10))
        parts.append(P("cyl", GLASS, loc=(sx * EX, 0, 0), rot=R(90), radius=0.22, depth=0.012))
    parts.append(tube([(-EX + 0.22, 0, 0.02), (0, -0.04, 0.07), (EX - 0.22, 0, 0.02)], 0.018, GOLD))
    parts += temples(GOLD, EX + 0.23)
    return join("round_glasses", parts)


def make_star_shades():
    parts = []
    for sx in (-1, 1):
        parts.append(star(0.3, 0.15, 0.035, PINK, loc=(sx * EX, 0.01, 0.0), rot=R(90)))
        parts.append(star(0.23, 0.11, 0.05, SHADE, loc=(sx * EX, -0.005, 0.0), rot=R(90), bevel=0.006))
    parts.append(box((2 * EX - 0.3, 0.04, 0.05), (0, 0, 0.06), PINK, 0.015))
    parts += temples(PINK, EX + 0.26)
    return join("star_shades", parts)


GL_M = Matrix.Translation(GL_ORIGIN)
reg("eyewear", "round", "Round Specs", make_round_glasses(), [GL_M], kind="glasses")
reg("eyewear", "stars", "Star Shades", make_star_shades(), [GL_M], kind="glasses")


# ================================================================ NECKWEAR
def make_bowtie():
    wings = [P("cone", TEAL, loc=(sx * 0.15, -0.05, 0), rot=R(0, -sx * 90, 0), scale=(0.75, 1, 1),
               radius1=0.17, radius2=0.04, depth=0.26, vertices=6) for sx in (-1, 1)]
    for w in wings:
        bv = w.modifiers.new("b", "BEVEL")
        bv.width, bv.segments = 0.02, 3
        apply_mods(w)
        smooth(w, 40)
    knot = P("sphere", TEAL, loc=(0, -0.08, 0), scale=(0.8, 0.6, 1), radius=0.075)
    dots = []
    for sx in (-1, 1):
        for (dx, dz) in ((0.12, 0.05), (0.2, -0.06), (0.24, 0.07)):
            dots.append(P("sphere", WHITE, loc=(sx * dx, -0.105 + dx * 0.15, dz), scale=(1, 0.4, 1),
                          radius=0.022, segments=12, ring_count=6))
    return join("bow_tie", [*wings, knot, *dots, peg_y()])


def make_scarf():
    zs = BZ - 0.6
    rx = (surf_from((0, 0, zs), (1, 0, 0))[0].x - surf_from((0, 0, zs), (-1, 0, 0))[0].x) / 2
    ry = (surf_from((0, 0, zs), (0, 1, 0))[0].y - surf_from((0, 0, zs), (0, -1, 0))[0].y) / 2
    ring = P("torus", TOMATO, loc=(0, 0, zs), scale=(rx + 0.07, ry + 0.07, 1.3), major_radius=1,
             minor_radius=0.1, major_segments=96, minor_segments=20)
    apply_all(ring)
    stripes(ring, [TOMATO, CREAM], lambda c: int((math.atan2(c.y, c.x) + math.pi) / (math.tau / 22)))
    tail = box((0.26, 0.07, 0.75), (0.38, -(ry + 0.17), zs - 0.38), TOMATO, 0.03, rot=R(-8, 8, -6))
    stripes(tail, [TOMATO, CREAM], lambda c: int((c.z - zs + 1) / 0.13))
    fringe = [P("cyl", CREAM, loc=(0.27 + i * 0.045 + 0.06, -(ry + 0.22), zs - 0.8), rot=R(-8, 8, -6),
                radius=0.014, depth=0.13, vertices=8) for i in range(5)]
    return join("knit_scarf", [ring, tail, *fringe])


reg("neck", "bowtie", "Polka Bow Tie", make_bowtie(), [face_matrix(DIRS["neck"], 0.03)])
reg("neck", "scarf", "Knit Scarf", make_scarf(), [Matrix.Identity(4)], kind="world")


# ================================================================ BADGES (chest pins)
def make_daisy():
    petals = [P("sphere", WHITE, loc=(0.1 * math.cos(a), -0.03, 0.1 * math.sin(a)), rot=(0, -a, 0),
                scale=(1, 0.3, 0.42), radius=0.09) for a in [i * math.tau / 10 for i in range(10)]]
    center = P("sphere", SUN, loc=(0, -0.06, 0), scale=(1, 0.5, 1), radius=0.07)
    return join("daisy_pin", [*petals, center, peg_y()])


def make_star_badge():
    s = star(0.17, 0.08, 0.05, GOLD, loc=(0, -0.04, 0), rot=R(90))
    ribbon = [box((0.07, 0.02, 0.2), (sx * 0.05, 0.0, -0.18), RED, 0.01, rot=R(0, sx * 15, 0)) for sx in (-1, 1)]
    return join("star_badge", [s, *ribbon, peg_y()])


reg("badge", "daisy", "Daisy Pin", make_daisy(), [face_matrix(DIRS["badge"], 0.03)])
reg("badge", "star", "Sheriff Star", make_star_badge(), [face_matrix(DIRS["badge"], 0.03)])


# ================================================================ BACK
def make_backpack():
    bag = box((0.66, 0.26, 0.72), (0, -0.14, 0), mat("pack_orange", "#ff8c1a", 0.6), 0.1, segs=6)
    pocket = box((0.46, 0.1, 0.3), (0, -0.3, -0.14), NAVY, 0.05)
    flap = box((0.68, 0.29, 0.16), (0, -0.145, 0.36), NAVY, 0.06)
    zipper = P("torus", SILVER, loc=(0.12, -0.36, -0.02), rot=R(90), major_radius=0.025, minor_radius=0.008,
               major_segments=16, minor_segments=6)
    patch = star(0.07, 0.03, 0.02, SUN, loc=(0, -0.36, -0.14), rot=R(90))
    handle = tube([(-0.1, -0.14, 0.44), (0, -0.14, 0.54), (0.1, -0.14, 0.44)], 0.02, NAVY)
    return join("backpack", [bag, pocket, flap, zipper, patch, handle, peg_y()])


def make_cape():
    cols, rows = 40, 26
    z_top, z_bot = BZ + 0.28, 0.42
    bm = bmesh.new()
    grid = []
    for j in range(rows):
        t = j / (rows - 1)
        z = z_top + (z_bot - z_top) * t
        row = []
        for i in range(cols):
            phi = D2R(108 + (252 - 108) * i / (cols - 1))
            d = Vector((math.sin(phi), -math.cos(phi), 0))
            p, _ = surf_from((0, 0, z), d)
            r = (p - Vector((0, 0, z))).length + 0.05 + 0.32 * t ** 1.4
            wave = 0.04 * t * math.sin(i * 0.9)
            row.append(bm.verts.new((d.x * (r + wave), d.y * (r + wave), z)))
        grid.append(row)
    for j in range(rows - 1):
        for i in range(cols - 1):
            bm.faces.new([grid[j][i], grid[j][i + 1], grid[j + 1][i + 1], grid[j + 1][i]])
    me = bpy.data.meshes.new("cape")
    bm.to_mesh(me)
    bm.free()
    cape = link(bpy.data.objects.new("cape", me))
    cape.data.materials.append(CAPE_R)
    cape.data.materials.append(CAPE_IN)
    so = cape.modifiers.new("s", "SOLIDIFY")
    so.thickness, so.material_offset, so.offset = 0.025, 1, 1
    sub = cape.modifiers.new("sub", "SUBSURF")
    sub.levels = 1
    apply_mods(cape)
    smooth(cape)
    clasps = []
    for sx in (-1, 1):
        phi = D2R(180 + sx * 72)
        d = Vector((math.sin(phi), -math.cos(phi), 0))
        p, n = surf_from((0, 0, z_top - 0.02), d)
        c = P("cyl", GOLD, radius=0.07, depth=0.04, vertices=24)
        c.matrix_world = Matrix.Translation(p + n * 0.02) @ Vector((0, 0, 1)).rotation_difference(n).to_matrix().to_4x4()
        clasps.append(c)
    return join("hero_cape", [cape, *clasps])


reg("back", "backpack", "Explorer Backpack", make_backpack(), [face_matrix(DIRS["back"], 0.03)])
reg("back", "cape", "Hero Cape", make_cape(), [Matrix.Identity(4)], kind="world")


# ================================================================ HELD ITEMS (left hand)
def make_balloon():
    s = tube([(0, 0, -0.05), (0.08, 0.02, 0.5), (0.3, -0.02, 1.1), (0.42, 0, 1.55)], 0.007, STRING)
    b = P("sphere", BALLOON, loc=(0.46, 0, 1.92), scale=(1, 1, 1.18), radius=0.33, segments=48, ring_count=24)
    knot = P("cone", BALLOON, loc=(0.44, 0, 1.53), radius1=0.045, radius2=0.01, depth=0.07)
    hi = P("sphere", mat("balloon_hi", "#ffffff", 0.1, emit=1.0), loc=(0.35, -0.24, 2.08),
           scale=(0.6, 0.3, 1.2), radius=0.05)
    return join("balloon", [s, b, knot, hi])


def make_lollipop():
    stick = P("cyl", WHITE, loc=(0, 0, 0.25), radius=0.022, depth=1.0, vertices=12)
    disc = P("cyl", WHITE, loc=(0, 0, 0.98), rot=R(90), radius=0.3, depth=0.07, vertices=48)
    pts = []
    for i in range(70):
        t = i / 69
        a = t * 3.2 * math.tau
        r = 0.02 + 0.26 * t
        pts.append((r * math.cos(a), -0.04, 0.98 + r * math.sin(a)))
    spiral = tube(pts, 0.032, PINK, res=6)
    spiral2 = tube([(x, 0.04 - 0.0, z) for x, _, z in pts], 0.032, PINK, res=6)
    for v in spiral2.data.vertices:
        v.co.y = -v.co.y * 1 + 0.0
    bow = [P("sphere", SKY, loc=(sx * 0.07, 0, 0.62), scale=(1, 0.5, 0.6), radius=0.07) for sx in (-1, 1)]
    return join("lollipop", [stick, disc, spiral, spiral2, *bow])


def make_wand():
    stick = tube([(0, 0, -0.25), (0, -0.02, 0.3), (0, -0.05, 0.85)], 0.025, WOOD)
    band = P("cyl", GOLD, loc=(0, -0.045, 0.78), radius=0.032, depth=0.06, vertices=16)
    st = star(0.16, 0.07, 0.06, STARGLOW, loc=(0, -0.055, 0.98), rot=R(90))
    sparkles = [P("ico", STARGLOW, loc=(x, -0.1, z), radius=r, subdivisions=1)
                for x, z, r in ((0.2, 1.15, 0.025), (-0.22, 1.08, 0.02), (0.12, 1.28, 0.015), (-0.1, 1.25, 0.02))]
    return join("magic_wand", [stick, band, st, *sparkles])


HM = Matrix.Translation(HAND_L.to_3d())
reg("held", "balloon", "Party Balloon", make_balloon(), [HM], kind="world")
reg("held", "lollipop", "Swirl Lollipop", make_lollipop(), [HM], kind="world")
reg("held", "wand", "Magic Wand", make_wand(), [HM], kind="world")

# ================================================================ bodies
body_holes = join("holes", holes)
sweet_core = bpy.data.objects.new("sweet_core", body_core.data.copy())
link(sweet_core)
setmat(sweet_core, SWEET)


def bake_body(ob, tag):
    """Bake the procedural skin to an image so it survives the glTF export."""
    SCN.render.engine = "CYCLES"
    SCN.cycles.samples = 8
    SCN.cycles.device = "CPU"
    img = bpy.data.images.new(f"{tag}_skin", 1024, 1024)
    m = ob.data.materials[0]
    tn = m.node_tree.nodes.new("ShaderNodeTexImage")
    tn.image = img
    m.node_tree.nodes.active = tn
    activate(ob)
    bpy.ops.object.bake(type="DIFFUSE", pass_filter={"COLOR"}, margin=8, use_clear=True)
    path = os.path.join(OUT, "viewer", f"{tag}_skin.jpg")
    img.filepath_raw = path
    img.file_format = "JPEG"
    img.save()
    img.pack()
    m.node_tree.nodes.remove(tn)
    g = bpy.data.materials.new(f"{tag}_skin_baked")
    try:
        g.use_nodes = True
    except Exception:
        pass
    b = g.node_tree.nodes.get("Principled BSDF")
    t = g.node_tree.nodes.new("ShaderNodeTexImage")
    t.image = img
    g.node_tree.links.new(t.outputs["Color"], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = 0.72
    return g


BAKED = {"russet": bake_body(body_core, "russet"), "sweet": bake_body(sweet_core, "sweet")}

hole_copy = bpy.data.objects.new("h2", body_holes.data.copy())
link(hole_copy)
russet = join("russet_body", [body_core, body_holes])
sweet = join("sweet_body", [sweet_core, hole_copy])
reg("body", "russet", "Russet Spud", russet, [Matrix.Identity(4)], kind="world")
reg("body", "sweet", "Sweet Spud", sweet, [Matrix.Identity(4)], kind="world")

# --------------------------------------------------------------------------- collections
def coll(name, parent=None):
    c = bpy.data.collections.new(name)
    (parent or SCN.collection).children.link(c)
    return c


C_PARTS = coll("Parts (masters)")
C_ASM = coll("Assembled (all pieces plugged in)")
C_LINE = coll("Lineup")
C_KIT = coll("Kit")
C_STAGE = coll("Stage")

for pt in PARTS:
    ob = pt["obj"]
    for c in list(ob.users_collection):
        c.objects.unlink(ob)
    C_PARTS.objects.link(ob)
    ob.matrix_world = Matrix.Identity(4)
    ob["slot"], ob["part"], ob["label"] = pt["slot"], pt["key"], pt["label"]
    pt["placed"] = []
    for i, M in enumerate(pt["placements"]):
        inst = bpy.data.objects.new(f"{pt['slot']}__{pt['key']}__{i}", ob.data)
        inst.matrix_world = M
        inst["slot"], inst["part"], inst["label"] = pt["slot"], pt["key"], pt["label"]
        C_ASM.objects.link(inst)
        pt["placed"].append(inst)
C_PARTS.hide_render = True
C_PARTS.hide_viewport = True

print(f"[spud] {len(PARTS)} parts, {sum(len(p['placements']) for p in PARTS)} placed pieces")

# --------------------------------------------------------------------------- glTF for the web viewer
for o in list(bpy.context.selected_objects):
    o.select_set(False)
for pt in PARTS:
    for inst in pt["placed"]:
        inst.select_set(True)
SKIN_IDX = {}
for key, ob, skin in (("russet", russet, RUSSET), ("sweet", sweet, SWEET)):
    SKIN_IDX[key] = list(ob.data.materials).index(skin)
    ob.data.materials[SKIN_IDX[key]] = BAKED[key]
bpy.ops.export_scene.gltf(filepath=os.path.join(OUT, "viewer", "spud_buddy.glb"), export_format="GLB",
                          use_selection=True, export_extras=True, export_apply=True, export_yup=True)
for key, ob, skin in (("russet", russet, RUSSET), ("sweet", sweet, SWEET)):
    ob.data.materials[SKIN_IDX[key]] = skin
for f in ("russet_skin.jpg", "sweet_skin.jpg"):
    try:
        os.remove(os.path.join(OUT, "viewer", f))
    except OSError:
        pass

# --------------------------------------------------------------------------- outfits
OUTFITS = {
    "classic": dict(body="russet", eyes="goggle", nose="carrot", mouth="grin", ears="elf", arms="wave",
                    feet="sneakers", hat="beanie", neck="bowtie", badge="daisy", held="balloon"),
    "wizard": dict(body="sweet", eyes="sleepy", nose="berry", mouth="mustache", ears="elf", arms="wave",
                   feet="boots", hat="wizard", eyewear="round", neck="scarf", back="cape", held="wand"),
    "rockstar": dict(body="russet", eyes="goggle", nose="carrot", mouth="whoa", ears="headphones",
                     arms="relaxed", feet="sneakers", hat="propeller", eyewear="stars", back="backpack",
                     badge="star", held="lollipop"),
    "chef": dict(body="sweet", eyes="goggle", nose="berry", mouth="grin", ears="elf", arms="wave",
                 feet="boots", hat="chef", neck="bowtie", badge="daisy"),
    "royal": dict(body="russet", eyes="sleepy", nose="carrot", mouth="mustache", ears="elf", arms="relaxed",
                  feet="sneakers", hat="crown", neck="scarf", back="cape", badge="star", held="wand"),
    "viking": dict(body="russet", eyes="goggle", nose="berry", mouth="whoa", ears="elf", arms="wave",
                   feet="boots", hat="viking", back="backpack", held="balloon"),
}


def outfit_objects(cfg):
    obs = []
    for pt in PARTS:
        if cfg.get(pt["slot"]) == pt["key"]:
            obs += pt["placed"]
    return obs


def build_lineup(names, spacing=3.0):
    made = []
    x0 = -spacing * (len(names) - 1) / 2
    for i, nm in enumerate(names):
        for src in outfit_objects(OUTFITS[nm]):
            o = bpy.data.objects.new(f"{nm}:{src.name}", src.data)
            o.matrix_world = Matrix.Translation((x0 + i * spacing, (i % 2) * 0.6, 0)) @ Matrix.Rotation(
                D2R(-12 + 24 * i / max(1, len(names) - 1)), 4, "Z") @ src.matrix_world
            C_LINE.objects.link(o)
            made.append(o)
    return made


lineup_obs = build_lineup(["wizard", "rockstar", "chef", "royal", "viking"])


# --------------------------------------------------------------------------- kit layout
def font_mat():
    return mat("label_ink", "#3a2a5a", 0.6)


def build_kit():
    ordered = sorted(PARTS, key=lambda p: ["body", "eyes", "nose", "mouth", "ears", "arms", "feet", "hat",
                                            "eyewear", "neck", "badge", "back", "held"].index(p["slot"]))
    cols, cell = 7, 2.6
    dg = bpy.context.evaluated_depsgraph_get()
    for idx, pt in enumerate(ordered):
        ob = pt["obj"]
        cx = (idx % cols - (cols - 1) / 2) * cell
        cy = -(idx // cols) * cell * 1.05
        if pt["kind"] == "face":
            base = Matrix.Rotation(D2R(-75), 4, "X")
        elif pt["kind"] == "glasses":
            base = Matrix.Rotation(D2R(-75), 4, "X")
        elif pt["kind"] == "top":
            base = Matrix.Rotation(D2R(20), 4, "X")
        else:
            base = Matrix.Identity(4)
        o = bpy.data.objects.new(f"kit:{pt['slot']}:{pt['key']}", ob.data)
        o.matrix_world = base
        C_KIT.objects.link(o)
        bpy.context.view_layer.update()
        pts = [o.matrix_world @ Vector(c) for c in o.bound_box]
        mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
        mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
        size = max(mx.x - mn.x, mx.y - mn.y, (mx.z - mn.z) * 0.8)
        if pt["slot"] == "eyes":
            size *= 2.3
        s = min(3.0, 1.75 / size)
        ctr = (mn + mx) / 2
        o.matrix_world = Matrix.Translation((cx, cy, 0)) @ Matrix.Scale(s, 4) @ Matrix.Translation(
            (-ctr.x, -ctr.y, -mn.z)) @ base
        if pt["slot"] == "eyes":  # show eyes as a pair
            o2 = bpy.data.objects.new(o.name + "_2", ob.data)
            o.matrix_world = Matrix.Translation((-0.28 * s, 0, 0)) @ o.matrix_world
            o2.matrix_world = Matrix.Translation((0.56 * s, 0, 0)) @ o.matrix_world
            C_KIT.objects.link(o2)
        cu = bpy.data.curves.new("lbl", "FONT")
        cu.body = pt["label"]
        cu.size = 0.24
        cu.align_x = "CENTER"
        cu.extrude = 0.005
        lbl = bpy.data.objects.new(f"label:{pt['label']}", cu)
        lbl.location = (cx, cy - 1.12, 0.002)
        cu.materials.append(font_mat())
        C_KIT.objects.link(lbl)
        tray = box((2.35, 2.55, 0.06), (cx, cy - 0.12, -0.03), mat(f"tray_{idx % 4}",
                   ["#fff3d6", "#e3f4ff", "#ffe4ef", "#e9ffe0"][idx % 4], 0.6), 0.05)
        for c in list(tray.users_collection):
            c.objects.unlink(tray)
        C_KIT.objects.link(tray)
    rows = (len(ordered) + cols - 1) // cols
    return cols * cell, rows * cell * 1.05


kit_w, kit_h = build_kit()

# --------------------------------------------------------------------------- stage, lights, cameras
def stage_obj(ob):
    for c in list(ob.users_collection):
        c.objects.unlink(ob)
    C_STAGE.objects.link(ob)
    return ob


floor = stage_obj(P("cyl", mat("floor", "#fde7c7", 0.7), loc=(0, 0, -0.02), radius=40, depth=0.04,
                    vertices=64))
# curved backdrop
bd = bpy.data.meshes.new("backdrop")
bm = bmesh.new()
W = 40
verts = []
for j in range(30):
    t = j / 29
    a = t * math.pi / 2
    y, z = 8 + 4 * math.sin(a), 4 - 4 * math.cos(a)
    if t == 1:
        pass
    verts.append([bm.verts.new((x, y, z)) for x in (-W, W)])
for j in range(29):
    bm.faces.new([verts[j][0], verts[j][1], verts[j + 1][1], verts[j + 1][0]])
top = [bm.verts.new((x, 12, 30)) for x in (-W, W)]
bm.faces.new([verts[-1][0], verts[-1][1], top[1], top[0]])
bm.to_mesh(bd)
bm.free()
backdrop = stage_obj(link(bpy.data.objects.new("backdrop", bd)))
backdrop.location.z = -0.02
setmat(backdrop, MATS["floor"])
smooth(backdrop)

world = bpy.data.worlds.new("sky")
SCN.world = world
try:
    world.use_nodes = True
except Exception:
    pass
bg = world.node_tree.nodes.get("Background")
bg.inputs["Color"].default_value = (*srgb("#cfe6ff"), 1)
bg.inputs["Strength"].default_value = 0.55


def light(name, kind, loc, energy, size=2.0, color="#ffffff", target=(0, 0, 1.5)):
    ld = bpy.data.lights.new(name, kind)
    ld.energy = energy
    ld.color = srgb(color)
    if kind == "AREA":
        ld.size = size
    ob = bpy.data.objects.new(name, ld)
    ob.location = loc
    ob.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    C_STAGE.objects.link(ob)
    return ob


key = light("key", "AREA", (-4, -6, 6), 1800, 4, "#fff1dc")
fill = light("fill", "AREA", (6, -4, 3), 600, 5, "#dbe9ff")
rim = light("rim", "AREA", (2, 5, 5), 900, 3, "#ffffff")

cam_d = bpy.data.cameras.new("cam")
cam = bpy.data.objects.new("camera", cam_d)
C_STAGE.objects.link(cam)
SCN.camera = cam


def aim(loc, target, lens=50, ortho=None):
    cam.location = loc
    cam.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    if ortho:
        cam_d.type, cam_d.ortho_scale = "ORTHO", ortho
    else:
        cam_d.type, cam_d.lens = "PERSP", lens


def show_only(colls_objs):
    for c in (C_ASM, C_LINE, C_KIT):
        for o in c.objects:
            o.hide_render = o.hide_viewport = o not in colls_objs


SCN.render.engine = "CYCLES"
SCN.cycles.device = "CPU"
SCN.cycles.samples = SAMPLES
SCN.cycles.use_denoising = True
SCN.render.film_transparent = False
try:
    SCN.view_settings.view_transform = "AgX"
    for lk in ("AgX - Punchy", "Punchy"):
        try:
            SCN.view_settings.look = lk
            break
        except TypeError:
            pass
except Exception:
    pass
print("[spud] look:", SCN.view_settings.look)
SCN.render.image_settings.file_format = "PNG"


def render(path, w, h):
    SCN.render.resolution_x, SCN.render.resolution_y = w, h
    SCN.render.resolution_percentage = 100
    SCN.render.filepath = path
    if RENDER:
        bpy.ops.render.render(write_still=True)
        print("[spud] rendered", path)


# --- hero
hero = set(outfit_objects(OUTFITS["classic"]))
show_only(hero)
floor.hide_render = backdrop.hide_render = False
aim((3.0, -8.2, 2.9), (0.15, 0, 1.75), lens=55)
cam_d.dof.use_dof = True
cam_d.dof.focus_distance = 8.6
cam_d.dof.aperture_fstop = 5.6
render(os.path.join(OUT, "renders", "hero_classic.png"), 1600, 1600)

# --- lineup
show_only(set(lineup_obs))
cam_d.dof.use_dof = False
key.location, fill.location = (-8, -9, 9), (10, -6, 5)
for l in (key, fill):
    l.data.size = 8
    l.rotation_euler = (Vector((0, 0, 1.5)) - l.location).to_track_quat("-Z", "Y").to_euler()
key.data.energy, fill.data.energy = 5000, 1800
aim((0, -17.5, 3.4), (0, 0, 1.6), lens=33)
render(os.path.join(OUT, "renders", "lineup.png"), 2400, 1200)

# --- kit flat-lay (on a separate patch of floor far from the toys)
KIT_OFF = Vector((120, 0, 0))
for o in C_KIT.objects:
    o.matrix_world = Matrix.Translation(KIT_OFF) @ o.matrix_world
kit_floor = stage_obj(P("cube", mat("kit_mat", "#ffd9a8", 0.8), loc=KIT_OFF + Vector((0, -kit_h / 2 + 1.3, -0.08)),
                        scale=(kit_w / 2 + 1, kit_h / 2 + 1.2, 0.05), flat=True))
show_only(set(C_KIT.objects))
backdrop.hide_render = True
kc = KIT_OFF + Vector((0, -kit_h / 2 + 1.3, 0))
for l, off in ((key, (-6, -6, 14)), (fill, (8, -4, 10)), (rim, (0, 8, 10))):
    l.location = kc + Vector(off)
    l.data.size = 14
    l.rotation_euler = (kc - l.location).to_track_quat("-Z", "Y").to_euler()
key.data.energy, fill.data.energy, rim.data.energy = 9000, 3500, 2000
aim(kc + Vector((0, -6, 24)), kc, ortho=max(kit_w, kit_h * 1.45) + 0.8)
render(os.path.join(OUT, "renders", "parts_kit.png"), 2400, 1700)

# restore a sensible default view in the saved file
show_only(hero)
aim((3.0, -8.2, 2.9), (0.15, 0, 1.75), lens=55)
for c in (C_LINE, C_KIT):
    c.hide_viewport = True
    c.hide_render = True
try:
    bpy.ops.file.pack_all()
except RuntimeError as e:
    print("[spud] pack warning:", e)
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "spud_buddy.blend"), compress=True)
print("[spud] saved", os.path.join(OUT, "spud_buddy.blend"))
