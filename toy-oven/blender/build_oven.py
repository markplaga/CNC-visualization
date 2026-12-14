"""Builds the toy oven, baking pan and mixing bowl, and exports them as oven.glb
(for Blender and other tools) and oven.json (embedded glTF, which the game loads).

Run with Blender:   blender -b -P build_oven.py
or with the bpy module:   python build_oven.py
Open the result in Blender to tweak it: File > Import > glTF 2.0.
Object names matter: the game looks up Body, Window, Dial, Indicator,
SlotIn, SlotOut, Pan and Bowl.
"""
import bpy, bmesh, os, math, json, struct, base64

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "oven.glb")

bpy.ops.wm.read_factory_settings(use_empty=True)
mats = {}

def setp(o, p):
    bpy.context.view_layer.update()
    o.parent = p
    o.matrix_parent_inverse = p.matrix_world.inverted()
    return o

def mat(name, rgb, rough=0.45, metal=0.0, emit=None):
    if name in mats:
        return mats[name]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*rgb, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if emit:
        b.inputs["Emission Color"].default_value = (*emit, 1)
        b.inputs["Emission Strength"].default_value = 1.0
    mats[name] = m
    return m

def hexc(h):
    h = h.lstrip("#")
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(((x + 0.055) / 1.055) ** 2.4 if x > 0.04045 else x / 12.92 for x in c)

MINT = mat("Mint", hexc("#5fcfb8"), 0.35)
PINK = mat("Candy", hexc("#ff5f8f"), 0.3)
CREAM = mat("Cream", hexc("#fff4dc"), 0.5)
SUN = mat("Sun", hexc("#ffc93c"), 0.35)
GLASS = mat("Glass", hexc("#2b2233"), 0.08)
SLOT = mat("Slot", hexc("#1d1720"), 0.8)
RED = mat("Indicator", hexc("#c9384a"), 0.3)
STEEL = mat("Steel", hexc("#c9ced6"), 0.25, 0.9)

def finish(obj, name, material, bevel=0.0, segs=4, smooth=True):
    obj.name = name
    obj.data.name = name
    obj.data.materials.append(material)
    if bevel:
        mod = obj.modifiers.new("Bevel", "BEVEL")
        mod.width = bevel
        mod.segments = segs
        mod.limit_method = "ANGLE"
    if smooth:
        bpy.ops.object.select_all(action="DESELECT")
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        bpy.ops.object.shade_auto_smooth()
    return obj

def box(name, size, loc, material, bevel=0.0, segs=4, parent=None):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    o = bpy.context.object
    o.scale = size
    bpy.ops.object.transform_apply(scale=True)
    finish(o, name, material, bevel, segs)
    if parent:
        setp(o, parent)
    return o

def cyl(name, r, depth, loc, material, rot=(0, 0, 0), bevel=0.0, verts=48, parent=None, fill="NGON"):
    bpy.ops.mesh.primitive_cylinder_add(radius=r, depth=depth, location=loc, rotation=rot, vertices=verts, end_fill_type=fill)
    o = bpy.context.object
    finish(o, name, material, bevel, 3)
    if parent:
        setp(o, parent)
    return o

# ---- Oven (Blender is Z-up, front faces -Y; glTF export turns that into Y-up, front +Z)
W, D, H, LIFT = 3.2, 2.0, 2.0, 0.16
body = box("Body", (W, D, H), (0, 0, LIFT + H / 2), MINT, bevel=0.22, segs=6)
box("Lid", (W - 0.2, D - 0.2, 0.18), (0, 0, LIFT + H + 0.06), CREAM, bevel=0.08, parent=body)
for i in range(5):
    box(f"Vent{i}", (0.09, 1.2, 0.04), (-0.9 + i * 0.25, 0, LIFT + H + 0.16), SLOT, bevel=0.02, parent=body)
# carry handle
for x in (-0.55, 0.55):
    cyl(f"HandlePost{'L' if x < 0 else 'R'}", 0.07, 0.3, (x, 0, LIFT + H + 0.28), SUN, parent=body)
cyl("HandleBar", 0.08, 1.3, (0, 0, LIFT + H + 0.43), SUN, rot=(0, math.pi / 2, 0), bevel=0.02, parent=body)
# front: door frame + window
FZ = LIFT + 1.15
box("Door", (2.15, 0.12, 1.25), (-0.35, -D / 2 - 0.02, FZ), PINK, bevel=0.12, segs=5, parent=body)
box("Window", (1.75, 0.08, 0.88), (-0.35, -D / 2 - 0.07, FZ), GLASS, bevel=0.1, segs=5, parent=body)
box("DoorHandle", (1.0, 0.1, 0.1), (-0.35, -D / 2 - 0.12, FZ - 0.5), SUN, bevel=0.04, parent=body)
# control panel
cyl("Dial", 0.3, 0.16, (1.12, -D / 2 - 0.06, FZ + 0.18), SUN, rot=(math.pi / 2, 0, 0), bevel=0.04, parent=body)
box("DialMark", (0.06, 0.04, 0.22), (1.12, -D / 2 - 0.15, FZ + 0.3), PINK, bevel=0.02, parent=body)
bpy.ops.mesh.primitive_uv_sphere_add(radius=0.11, location=(1.12, -D / 2 - 0.02, FZ - 0.42))
setp(finish(bpy.context.object, "Indicator", RED), body)
# badge plate
box("Badge", (1.4, 0.06, 0.26), (-0.35, -D / 2 - 0.01, LIFT + 0.3), CREAM, bevel=0.05, parent=body)
# side slots the pan slides through (in on the left, out on the right)
SZ = LIFT + 0.42
for side, x in (("SlotIn", -W / 2), ("SlotOut", W / 2)):
    box(side + "Lip", (0.08, 1.45, 0.42), (x, 0, SZ), PINK, bevel=0.06, parent=body)
    box(side, (0.1, 1.2, 0.2), (x + (0.02 if x > 0 else -0.02), 0, SZ), SLOT, bevel=0.03, parent=body)
# feet
for i, (x, y) in enumerate(((-1.3, -0.75), (1.3, -0.75), (-1.3, 0.75), (1.3, 0.75))):
    cyl(f"Foot{i}", 0.14, LIFT, (x, y, LIFT / 2), SUN, parent=body)

# ---- Baking pan: square tray with sloped walls, kept at the origin (the game moves it)
bm = bmesh.new()
bmesh.ops.create_cube(bm, size=1.0)
bmesh.ops.scale(bm, vec=(1.0, 1.0, 0.16), verts=bm.verts)
top = [f for f in bm.faces if f.normal.z > 0.9][0]
for v in top.verts:
    v.co.x *= 1.08
    v.co.y *= 1.08
bmesh.ops.delete(bm, geom=[top], context="FACES_ONLY")
me = bpy.data.meshes.new("Pan")
bm.to_mesh(me)
bm.free()
pan = bpy.data.objects.new("Pan", me)
bpy.context.collection.objects.link(pan)
pan.location = (0, 0, 0.08)
me.materials.append(STEEL)
sol = pan.modifiers.new("Solid", "SOLIDIFY")
sol.thickness = 0.035
bev = pan.modifiers.new("Bevel", "BEVEL")
bev.width = 0.03
bev.segments = 3
pan.location = (0, -4, 0.08)  # moved off to the side; game repositions

# ---- Mixing bowl: hemisphere with a foot ring
bpy.ops.mesh.primitive_uv_sphere_add(radius=0.8, segments=48, ring_count=24, location=(0, 0, 0))
bowl = bpy.context.object
bpy.ops.object.mode_set(mode="EDIT")
bm = bmesh.from_edit_mesh(bowl.data)
bmesh.ops.delete(bm, geom=[v for v in bm.verts if v.co.z > 0.001], context="VERTS")
bmesh.update_edit_mesh(bowl.data)
bpy.ops.object.mode_set(mode="OBJECT")
bowl.scale = (1, 1, 0.75)
bpy.ops.object.transform_apply(scale=True)
finish(bowl, "Bowl", CREAM)
s = bowl.modifiers.new("Solid", "SOLIDIFY")
s.thickness = 0.06
bowl.modifiers.move(1, 0)
bowl.location = (-4, 0, 0.6)
cyl("BowlBand", 0.805, 0.08, (-4, 0, 0.52), PINK, verts=64, parent=bowl, fill="NOTHING")
cyl("BowlFoot", 0.32, 0.08, (-4, 0, 0.02), PINK, verts=48, parent=bowl)

bpy.ops.export_scene.gltf(filepath=os.path.abspath(OUT), export_format="GLB",
                          export_apply=True, export_yup=True)
# The game loads the same scene as embedded glTF (plain JSON), which any static host serves.
glb = open(OUT, "rb").read()
jlen = struct.unpack("<I", glb[12:16])[0]
doc = json.loads(glb[20:20 + jlen])
blen = struct.unpack("<I", glb[20 + jlen:24 + jlen])[0]
binary = glb[28 + jlen:28 + jlen + blen]
doc["buffers"][0]["uri"] = "data:application/octet-stream;base64," + base64.b64encode(binary).decode()
with open(OUT[:-4] + ".json", "w") as f:
    json.dump(doc, f, separators=(",", ":"))
print("wrote", os.path.abspath(OUT), "and oven.json")
