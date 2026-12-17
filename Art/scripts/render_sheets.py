"""Contact sheets (Workbench). Usage: Blender -b <blend> --python render_sheets.py -- [rest] [cast] [deform] [idle] [castside]"""
import bpy, sys, os, math
import numpy as np
from mathutils import Vector as V, Matrix, Quaternion

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # the Art/ folder
OUT = ROOT + "/_work"
TILES = OUT + "/tiles"
os.makedirs(TILES, exist_ok=True)
args = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
sheets = args or ['rest', 'close', 'cast', 'castside', 'idle', 'deform']

sc = bpy.context.scene
arm = bpy.data.objects["Caster"]
for o in sc.objects:
    if o.type == 'EMPTY' and o.name != 'FireballSocket':
        o.hide_render = True

sc.render.engine = 'BLENDER_WORKBENCH'
sc.render.resolution_x = 512
sc.render.resolution_y = 512
sc.render.resolution_percentage = 100
sh = sc.display.shading
sh.light = 'STUDIO'
sh.color_type = 'MATERIAL'
sh.show_cavity = True
sh.cavity_type = 'BOTH'
sh.show_object_outline = True
sh.object_outline_color = (0.05, 0.05, 0.05)
sh.show_specular_highlight = True
if sc.world is None:
    sc.world = bpy.data.worlds.new('W')
sc.world.color = (0.32, 0.34, 0.38)
r = sc.render
r.use_stamp = True
for p in dir(r):
    if p.startswith('use_stamp_') and p not in ('use_stamp_note', 'use_stamp_labels'):
        try:
            setattr(r, p, False)
        except Exception:
            pass
r.use_stamp_note = True
r.stamp_font_size = 18
r.image_settings.file_format = 'PNG'
r.film_transparent = False

cam_data = bpy.data.cameras.new('Cam')
cam = bpy.data.objects.new('Cam', cam_data)
sc.collection.objects.link(cam)
sc.camera = cam
cam_data.lens = 60


def place_cam(direction, target=(0, 0, 0.93), dist=4.3, lens=60):
    d = V(direction).normalized()
    cam.location = V(target) + d * dist
    cam.rotation_euler = (-d).to_track_quat('-Z', 'Y').to_euler()
    cam_data.lens = lens


def render_tile(name, label):
    r.stamp_note_text = label
    r.filepath = f"{TILES}/{name}.png"
    bpy.ops.render.render(write_still=True)
    return r.filepath


def compose(paths, cols, out):
    imgs = []
    for p in paths:
        im = bpy.data.images.load(p)
        a = np.array(im.pixels[:], dtype=np.float32).reshape(im.size[1], im.size[0], 4)
        imgs.append(a)
        bpy.data.images.remove(im)
    h, w = imgs[0].shape[:2]
    rows = []
    for i in range(0, len(imgs), cols):
        row = imgs[i:i + cols]
        while len(row) < cols:
            row.append(np.ones_like(imgs[0]) * 0.2)
        rows.append(np.hstack(row))
    grid = np.vstack(rows[::-1])
    gi = bpy.data.images.new('sheet', grid.shape[1], grid.shape[0], alpha=True)
    gi.pixels[:] = grid.ravel()
    gi.filepath_raw = out
    gi.file_format = 'PNG'
    gi.save()
    print("SHEET", out)


def set_action(name):
    act = bpy.data.actions[name]
    ad = arm.animation_data or arm.animation_data_create()
    ad.action = act
    if act.slots and ad.action_slot is None:
        ad.action_slot = act.slots[0]


def clear_pose():
    if arm.animation_data:
        arm.animation_data.action = None
    for pb in arm.pose.bones:
        pb.matrix_basis = Matrix.Identity(4)
    bpy.context.view_layer.update()


VIEWS = {'front': (0, -1, 0.12), 'side': (1, 0, 0.12), 'back': (0, 1, 0.12), 'q34': (-0.75, -1, 0.25)}

if 'rest' in sheets:
    clear_pose()
    paths = [render_tile(f"rest_{k}", f"REST {k}") for k, d in VIEWS.items() for _ in [place_cam(d)]]
    compose(paths, 4, OUT + "/sheet_rest.png")
    # face close-up
    place_cam((-0.5, -1, 0.1), target=(0, 0, 1.68), dist=1.2, lens=60)
    p1 = render_tile("face_q34", "FACE 3/4")
    place_cam((0.6, 0.8, 0.2), target=(0, 0.05, 1.45), dist=1.6, lens=50)
    p2 = render_tile("back_detail", "BACK DETAIL")
    place_cam((1, -0.5, 0.2), target=(0.3, 0, 1.3), dist=1.6, lens=50)
    p3 = render_tile("pauldron", "PAULDRON")
    place_cam((-1, -0.6, 0.0), target=(-0.62, 0, 1.05), dist=0.8, lens=50)
    p4 = render_tile("hand", "HAND R")
    compose([p1, p2, p3, p4], 4, OUT + "/sheet_detail.png")


if 'close' in sheets:
    clear_pose()
    shots = [('close_ff', 'CLOSE face front', (0, -1, 0.05), (0, 0, 1.66), 1.0),
             ('close_fq', 'CLOSE face 3/4', (-0.7, -1, 0.1), (0, 0, 1.66), 1.0),
             ('close_ps', 'CLOSE profile +X', (1, 0, 0.05), (0, 0.05, 1.55), 1.5),
             ('close_pf', 'CLOSE back of head', (0.5, 1, 0.25), (0, 0.06, 1.62), 1.1)]
    ps = []
    for n, lab, d, t, dist in shots:
        place_cam(d, target=t, dist=dist, lens=60)
        ps.append(render_tile(n, lab))
    compose(ps, 4, OUT + "/sheet_close.png")


def anim_sheet(action, frames, view, out, dist=3.4, target=(0, -0.15, 0.95)):
    set_action(action)
    place_cam(view, target=target, dist=dist)
    paths = []
    for f in frames:
        sc.frame_set(f)
        paths.append(render_tile(f"{action}_{out}_{f:03d}", f"{action.upper()} f{f}"))
    compose(paths, min(len(frames), 6 if len(frames) <= 6 else 5), OUT + f"/sheet_{action.lower()}_{out}.png")


if 'cast' in sheets:
    anim_sheet('Cast', [0, 10, 16, 20, 30, 50], VIEWS['q34'], 'q34')
if 'castside' in sheets:
    anim_sheet('Cast', [0, 8, 15, 18, 20, 22, 26, 34, 42, 50], VIEWS['side'], 'side')
    anim_sheet('Cast', [0, 8, 15, 18, 20, 22, 26, 34, 42, 50], (0, -1, 0.6), 'top')
if 'idle' in sheets:
    anim_sheet('Idle', [0, 15, 30, 45], VIEWS['q34'], 'q34')


def aim(pbname, world_dir):
    """rotate pose bone so its Y axis points to world_dir (armature space), relative to posed parent."""
    pb = arm.pose.bones[pbname]
    bpy.context.view_layer.update()
    rest = pb.bone.matrix_local.to_quaternion()
    if pb.parent:
        P = pb.parent.matrix.to_quaternion() @ pb.parent.bone.matrix_local.to_quaternion().inverted()
    else:
        P = Quaternion()
    rest_dir = pb.bone.matrix_local.to_3x3().col[1]
    Q = rest_dir.rotation_difference(P.inverted() @ V(world_dir).normalized())
    pb.rotation_mode = 'QUATERNION'
    pb.rotation_quaternion = rest.inverted() @ Q @ rest
    bpy.context.view_layer.update()


if 'deform' in sheets:
    clear_pose()
    hips = arm.pose.bones['Hips']
    hips.location = (0, -0.22, 0)  # bone-local: Hips Y axis is world Z
    aim('Spine', (0, -0.25, 1))
    for s, side in ((1, 'Left'), (-1, 'Right')):
        aim(side + 'Shoulder', (s * 1, 0.02, 0.4))
        aim(side + 'UpperArm', (s * 0.35, 0.05, 1))
        aim(side + 'LowerArm', (s * 0.2, -0.6, 0.8))
        aim(side + 'UpperLeg', (s * 0.15, -0.85, -0.5))
        aim(side + 'LowerLeg', (0, 0.35, -1))
        aim(side + 'Foot', (0, -1, -0.3))
    paths = []
    for k in ('front', 'side', 'q34'):
        place_cam(VIEWS[k], target=(0, 0, 0.95))
        paths.append(render_tile(f"deform_{k}", f"DEFORM {k}"))
    compose(paths, 3, OUT + "/sheet_deform.png")
