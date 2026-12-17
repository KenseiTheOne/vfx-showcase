"""Wireframe sheets of the rest pose (Workbench). Usage: Blender -b Caster.blend --python render_wire.py"""
import bpy, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mathutils import Vector as V, Matrix

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "_work", "wire")
sc = bpy.context.scene
arm = bpy.data.objects["Caster"]
if arm.animation_data: arm.animation_data.action = None
for pb in arm.pose.bones: pb.matrix_basis = Matrix.Identity(4)
for o in sc.objects:
    if o.type == 'EMPTY': o.hide_render = True

meshes = [o for o in sc.objects if o.type == 'MESH' and not o.hide_render]
dg = bpy.context.evaluated_depsgraph_get()
tris = quads = ngons = 0
for o in meshes:
    m = o.evaluated_get(dg).data
    for p in m.polygons:
        n = len(p.vertices); tris += n == 3; quads += n == 4; ngons += n > 4
    print("MESH", o.name, len(m.vertices), len(m.polygons))
print("STATS tris", tris, "quads", quads, "ngons", ngons)

for o in meshes:
    o.color = (0.72, 0.72, 0.74, 1)
    w = o.copy(); w.data = o.data; sc.collection.objects.link(w)
    w.color = (0.02, 0.02, 0.03, 1)
    mod = w.modifiers.new('Wire', 'WIREFRAME')
    mod.thickness = 0.0025; mod.use_even_offset = False; mod.use_replace = True; mod.use_relative_offset = False

sc.render.engine = 'BLENDER_WORKBENCH'
sc.render.resolution_x = sc.render.resolution_y = 1400
sh = sc.display.shading
sh.light = 'STUDIO'; sh.color_type = 'OBJECT'
sh.show_cavity = False; sh.show_object_outline = False; sh.show_specular_highlight = False
if sc.world is None: sc.world = bpy.data.worlds.new('W')
sc.world.color = (0.2, 0.21, 0.24)
sc.render.image_settings.file_format = 'PNG'
sc.render.use_stamp = False

cd = bpy.data.cameras.new('WCam'); cam = bpy.data.objects.new('WCam', cd); sc.collection.objects.link(cam); sc.camera = cam
def shot(name, d, target, dist, lens=60):
    d = V(d).normalized(); cam.location = V(target) + d * dist
    cam.rotation_euler = (-d).to_track_quat('-Z', 'Y').to_euler(); cd.lens = lens
    sc.render.filepath = f"{OUT}/{name}.png"; bpy.ops.render.render(write_still=True)

shot('1_front', (0, -1, 0.1), (0, 0, 0.93), 4.0)
shot('2_q34', (-0.75, -1, 0.25), (0, 0, 0.93), 4.0)
shot('3_back', (0.4, 1, 0.15), (0, 0, 0.93), 4.0)
shot('4_face', (-0.5, -1, 0.1), (0, 0, 1.66), 1.0)
shot('5_torso', (-0.6, -1, 0.2), (0, 0, 1.3), 1.9)
shot('6_hand', (-1, -0.6, 0.0), (-0.62, 0, 1.05), 0.8, 50)
