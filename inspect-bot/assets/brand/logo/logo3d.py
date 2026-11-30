"""DPGS logo in 3D: extrude the traced vector, front face = upscaled logo art, sides = candy-pink chrome."""
import bpy, json, math, os, sys
from mathutils import Vector
a = sys.argv[sys.argv.index("--") + 1:]; MODE, RES, SAMPLES, OUT = a[0], a[1], int(a[2]), a[3]
HERE = os.path.dirname(os.path.abspath(__file__))
bpy.ops.wm.read_factory_settings(use_empty=True); sc = bpy.context.scene
data = json.load(open(os.path.join(HERE, "logo_trace.json"))); S = data["size"]
P = lambda x, y: Vector(((x / S - .5) * 2, -(y / S - .5) * 2, 0))

cu = bpy.data.curves.new("DPGS", "CURVE"); cu.dimensions = "2D"; cu.fill_mode = "BOTH"
cu.extrude = 0.10; cu.bevel_depth = 0.006; cu.bevel_resolution = 3; cu.resolution_u = 6
for spl in data["splines"]:
    pts = [P(*spl["start"])]; hl = [None]; hr = []
    for s in spl["segs"]:
        prev = pts[-1]
        if s[0] == "L":
            p = P(*s[1]); hr.append(prev + (p - prev) / 3); hl.append(p - (p - prev) / 3); pts.append(p)
        else:
            c1, c2, p = P(*s[1]), P(*s[2]), P(*s[3]); hr.append(c1); hl.append(c2); pts.append(p)
    # closed: last point == start, fold it back
    hl[0] = hl[-1]; pts.pop(); hl.pop()
    sp = cu.splines.new("BEZIER"); sp.bezier_points.add(len(pts) - 1); sp.use_cyclic_u = True
    for bp, co, l, r in zip(sp.bezier_points, pts, hl, hr):
        bp.co = co; bp.handle_left_type = bp.handle_right_type = "FREE"; bp.handle_left = l; bp.handle_right = r
ob = bpy.data.objects.new("DPGS", cu); sc.collection.objects.link(ob)
ob.rotation_euler = (math.radians(90), 0, 0); ob.location = (0, 0, 1.0)

m = bpy.data.materials.new("Logo"); nt = m.node_tree; nodes = nt.nodes
out = next(n for n in nodes if n.type == "OUTPUT_MATERIAL"); front = next(n for n in nodes if n.type == "BSDF_PRINCIPLED")
tc = nodes.new("ShaderNodeTexCoord"); mp = nodes.new("ShaderNodeMapping")
mp.inputs["Location"].default_value = (.5, .5, 0); mp.inputs["Scale"].default_value = (.5, .5, 1)
img = nodes.new("ShaderNodeTexImage"); img.image = bpy.data.images.load(os.path.join(HERE, "logo_x4_anime.png")); img.extension = "EXTEND"
nt.links.new(tc.outputs["Object"], mp.inputs["Vector"]); nt.links.new(mp.outputs["Vector"], img.inputs["Vector"])
nt.links.new(img.outputs["Color"], front.inputs["Base Color"])
front.inputs["Roughness"].default_value = .32; front.inputs["Coat Weight"].default_value = 1.0; front.inputs["Coat Roughness"].default_value = .05
nt.links.new(img.outputs["Color"], front.inputs["Emission Color"]); front.inputs["Emission Strength"].default_value = .55
side = nodes.new("ShaderNodeBsdfPrincipled"); side.inputs["Base Color"].default_value = (1, .06, .25, 1)
side.inputs["Metallic"].default_value = 1; side.inputs["Roughness"].default_value = .16
nt.links.new(front.outputs[0], out.inputs["Surface"])
ms = bpy.data.materials.new("Side"); sb = next(n for n in ms.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
sb.inputs["Base Color"].default_value = (1, .06, .25, 1); sb.inputs["Metallic"].default_value = 1; sb.inputs["Roughness"].default_value = .16
if False:
  geo = nodes.new("ShaderNodeNewGeometry"); sep = nodes.new("ShaderNodeSeparateXYZ"); nt.links.new(geo.outputs["True Normal"], sep.inputs[0])
  # object rotated: front faces -Y in world; use object-space normal via vector transform
  vt = nodes.new("ShaderNodeVectorTransform"); vt.vector_type = "NORMAL"; vt.convert_from = "WORLD"; vt.convert_to = "OBJECT"
  nt.links.new(geo.outputs["True Normal"], vt.inputs[0]); nt.links.new(vt.outputs[0], sep.inputs[0])
  ab = nodes.new("ShaderNodeMath"); ab.operation = "ABSOLUTE"; nt.links.new(sep.outputs["Z"], ab.inputs[0])
  ramp = nodes.new("ShaderNodeMath"); ramp.operation = "GREATER_THAN"; ramp.inputs[1].default_value = .9
  nt.links.new(ab.outputs[0], ramp.inputs[0])
  mix = nodes.new("ShaderNodeMixShader"); nt.links.new(ramp.outputs[0], mix.inputs["Fac"])
  nt.links.new(side.outputs[0], mix.inputs[1]); nt.links.new(front.outputs[0], mix.inputs[2]); nt.links.new(mix.outputs[0], out.inputs["Surface"])
dg = bpy.context.evaluated_depsgraph_get(); me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
rot = ob.rotation_euler.copy(); loc = ob.location.copy(); bpy.data.objects.remove(ob)
ob = bpy.data.objects.new("DPGS", me); sc.collection.objects.link(ob); ob.rotation_euler = rot; ob.location = loc
me.materials.append(ms); me.materials.append(m)
front_n = 0
for poly in me.polygons:
    if abs(poly.normal.z) > .9: poly.material_index = 1; front_n += 1
print("front faces", front_n, "of", len(me.polygons))

def area(name, loc, size, power, col, target=(0, 0, 1)):
    L = bpy.data.lights.new(name, "AREA"); L.size = size; L.energy = power; L.color = col
    o = bpy.data.objects.new(name, L); sc.collection.objects.link(o); o.location = loc
    if name in ("Key", "Top", "RimPurple"): o.visible_glossy = False
    o.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
area("Key", (-2.6, -2.6, 3.4), 3, 380, (1, .94, .97)); area("RimPink", (3.0, 1.2, 1.8), 2, 700, (1, .15, .45))
area("RimPurple", (-3.0, 1.5, 1.4), 2, 450, (.5, .25, 1)); area("Top", (0, -.5, 4.5), 4, 120, (1, 1, 1))
wd = bpy.data.worlds.new("W"); sc.world = wd; bg = next(n for n in wd.node_tree.nodes if n.type == "BACKGROUND")
bg.inputs["Color"].default_value = (.004, .003, .005, 1)
if MODE == "hero":  # glossy black floor for a reflection
    fm = bpy.data.materials.new("Floor"); fb = next(n for n in fm.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    fb.inputs["Base Color"].default_value = (.008, .006, .008, 1); fb.inputs["Roughness"].default_value = .18
    me = bpy.data.meshes.new("Floor"); me.from_pydata([(-20, -20, 0), (20, -20, 0), (20, 20, 0), (-20, 20, 0)], [], [(0, 1, 2, 3)])
    fl = bpy.data.objects.new("Floor", me); sc.collection.objects.link(fl); me.materials.append(fm)
    ob.location = (0, 0, 1.02)
cam = bpy.data.objects.new("Cam", bpy.data.cameras.new("Cam")); sc.collection.objects.link(cam); sc.camera = cam
if MODE == "hero":
    cam.location = (1.7, -6.4, 0.75); tgt = Vector((0, 0, 0.98)); cam.data.lens = 46
else:
    cam.location = (1.5, -5.2, 1.6); tgt = Vector((0, 0, 1.0)); cam.data.lens = 70; sc.render.film_transparent = True
cam.rotation_euler = (tgt - cam.location).to_track_quat("-Z", "Y").to_euler()
w, h = map(int, RES.split("x")); r = sc.render; r.resolution_x, r.resolution_y = w, h
r.engine = "CYCLES"; sc.cycles.device = "CPU"; sc.cycles.samples = SAMPLES; sc.cycles.use_denoising = True
sc.view_settings.view_transform = "Standard"; sc.view_settings.look = "None"
r.filepath = OUT; r.image_settings.file_format = "PNG"; r.image_settings.color_mode = "RGBA"
bpy.ops.render.render(write_still=True); print("@@JSON@@", {"faces": len(me.polygons), "out": OUT})
