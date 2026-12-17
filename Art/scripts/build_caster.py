"""Build the caster character: mesh, armature, weights, accessories.
Animations are added by anim_caster.py (imported and run at the end).
Run: Blender -b --factory-startup --python-exit-code 1 --python build_caster.py
"""
import bpy, bmesh, math, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import *

print("BLENDER VERSION", bpy.app.version)
assert bpy.app.version >= (5, 0, 0)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.fps = 30
scene.unit_settings.system = 'METRIC'
scene.unit_settings.scale_length = 1.0
MATS = make_materials()

# ---------------------------------------------------------------- skeleton
S2 = math.sqrt(0.5)


def mirror(p):
    return (-p[0], p[1], p[2])


SHO = (0.19, 0.012, 1.47)      # shoulder joint (left)
ELB = (0.40, 0.03, 1.272)      # elbow
WRI = (0.585, 0.0, 1.088)      # wrist
HND = (0.665, -0.004, 1.008)   # hand tail
HIP = (0.097, 0.01, 0.925)
KNE = (0.105, -0.016, 0.52)
ANK = (0.105, 0.028, 0.092)
BAL = (0.105, -0.11, 0.026)
TOE = (0.105, -0.19, 0.026)

BONES = [
    # name, head, tail, parent, roll-vector (Z axis hint), connected
    ('Hips', (0, 0.01, 0.95), (0, 0.01, 1.06), None, (0, -1, 0), False),
    ('Spine', (0, 0.01, 1.06), (0, 0.005, 1.18), 'Hips', (0, -1, 0), True),
    ('Chest', (0, 0.005, 1.18), (0, 0.0, 1.30), 'Spine', (0, -1, 0), True),
    ('UpperChest', (0, 0.0, 1.30), (0, 0.012, 1.49), 'Chest', (0, -1, 0), True),
    ('Neck', (0, 0.012, 1.49), (0, 0.02, 1.62), 'UpperChest', (0, -1, 0), True),
    ('Head', (0, 0.02, 1.62), (0, 0.02, 1.84), 'Neck', (0, -1, 0), True),
]
for side, s in (('Left', 1), ('Right', -1)):
    m = (lambda p: p) if s > 0 else mirror
    BONES += [
        (side + 'Shoulder', m((0.03, 0.012, 1.455)), m((0.17, 0.012, 1.47)), 'UpperChest', (0, 1, 0), False),
        (side + 'UpperArm', m(SHO), m(ELB), side + 'Shoulder', (0, 1, 0), False),
        (side + 'LowerArm', m(ELB), m(WRI), side + 'UpperArm', (0, 1, 0), True),
        (side + 'Hand', m(WRI), m(HND), side + 'LowerArm', (s * S2, 0, S2), True),
        (side + 'UpperLeg', m(HIP), m(KNE), 'Hips', (0, -1, 0), False),
        (side + 'LowerLeg', m(KNE), m(ANK), side + 'UpperLeg', (0, -1, 0), True),
        (side + 'Foot', m(ANK), m(BAL), side + 'LowerLeg', (0, 0, 1), True),
        (side + 'Toes', m(BAL), m(TOE), side + 'Foot', (0, 0, 1), True),
    ]

arm_data = bpy.data.armatures.new('CasterRig')
arm = bpy.data.objects.new("Caster", arm_data)
link(arm)
arm_data.display_type = 'STICK'
set_active(arm)
bpy.ops.object.mode_set(mode='EDIT')
for name, h, t, par, roll, con in BONES:
    eb = arm_data.edit_bones.new(name)
    eb.head = h
    eb.tail = t
    eb.align_roll(V(roll))
    if par:
        eb.parent = arm_data.edit_bones[par]
        eb.use_connect = con
    eb.use_deform = True
bpy.ops.object.mode_set(mode='OBJECT')
BONE_NAMES = [b[0] for b in BONES]

# ---------------------------------------------------------------- base body (skin modifier)
nodes, edges = [], []


def node(p, r):
    nodes.append((V(p), r))
    return len(nodes) - 1


def chain(ids):
    for a, b in zip(ids, ids[1:]):
        edges.append((a, b))


P0 = node((0, 0.012, 0.93), (0.15, 0.112))
P1 = node((0, 0.012, 1.02), (0.138, 0.1))
P2 = node((0, 0.006, 1.12), (0.12, 0.09))
P3 = node((0, 0.0, 1.22), (0.148, 0.105))
P4 = node((0, -0.004, 1.32), (0.18, 0.12))
P5 = node((0, 0.006, 1.42), (0.188, 0.112))
P6 = node((0, 0.012, 1.49), (0.12, 0.09))
N0 = node((0, 0.02, 1.55), (0.054, 0.054))   # neck ~60% of face width
N1 = node((0, 0.024, 1.635), (0.047, 0.049))
chain([P0, P1, P2, P3, P4, P5, P6, N0, N1])


def lerp(a, b, t):
    return V(a).lerp(V(b), t)


for s in (1, -1):
    m = (lambda p: V(p)) if s > 0 else (lambda p: V(mirror(p)))
    sh0 = node(m((0.11, 0.012, 1.478)), (0.075, 0.078))
    sh = node(m(SHO), (0.078, 0.074))
    dl = node(m(lerp(SHO, ELB, 0.2)), (0.07, 0.066))
    ua = node(m(lerp(SHO, ELB, 0.5)), (0.057, 0.056))
    e0 = node(m(lerp(SHO, ELB, 0.86)), (0.046, 0.045))
    e1 = node(m(ELB), (0.043, 0.044))
    e2 = node(m(lerp(ELB, WRI, 0.14)), (0.048, 0.047))
    fa = node(m(lerp(ELB, WRI, 0.33)), (0.051, 0.046))
    fb = node(m(lerp(ELB, WRI, 0.62)), (0.041, 0.036))
    w0 = node(m(lerp(ELB, WRI, 0.9)), (0.032, 0.026))
    w1 = node(m(lerp(ELB, WRI, 1.03)), (0.031, 0.025))
    chain([P6, sh0, sh, dl, ua, e0, e1, e2, fa, fb, w0, w1])
    h0 = node(m((0.098, 0.012, 0.9)), (0.088, 0.092))
    th = node(m(lerp(HIP, KNE, 0.4)), (0.088, 0.09))
    k0 = node(m(lerp(HIP, KNE, 0.85)), (0.068, 0.07))
    k1 = node(m(KNE), (0.063, 0.067))
    k2 = node(m(lerp(KNE, ANK, 0.13)), (0.063, 0.067))
    ca = node(m(lerp(KNE, ANK, 0.4)), (0.067, 0.072))
    a0 = node(m(lerp(KNE, ANK, 0.78)), (0.048, 0.053))
    a1 = node(m(lerp(KNE, ANK, 1.0)), (0.044, 0.05))
    chain([P0, h0, th, k0, k1, k2, ca, a0, a1])

me = bpy.data.meshes.new('SkinSrc')
me.from_pydata([n[0] for n in nodes], edges, [])
skin_obj = link(bpy.data.objects.new('SkinSrc', me))
bm = bmesh.new()
bm.from_mesh(me)
sk = bm.verts.layers.skin.verify()
bm.verts.ensure_lookup_table()
for i, (p, r) in enumerate(nodes):
    bm.verts[i][sk].radius = r
    bm.verts[i][sk].use_root = (i == P0)
bm.to_mesh(me)
bm.free()
mod = skin_obj.modifiers.new('Skin', 'SKIN')
mod.branch_smoothing = 0.6
sub = skin_obj.modifiers.new('Sub', 'SUBSURF')
sub.levels = 2
sub.render_levels = 2
dg = bpy.context.evaluated_depsgraph_get()
body_me = bpy.data.meshes.new_from_object(skin_obj.evaluated_get(dg))
body_me.name = 'Caster_Body'
bpy.data.objects.remove(skin_obj)
body = link(bpy.data.objects.new('Caster_Body', body_me))
for n in MAT_ORDER:
    body_me.materials.append(MATS[n])
print("base body verts", len(body_me.vertices), "polys", len(body_me.polygons))

# ---------------------------------------------------------------- auto weights on base body
set_active(arm, [body])
bpy.ops.object.parent_set(type='ARMATURE_AUTO')
unweighted = sum(1 for v in body_me.vertices if not any(g.weight > 1e-4 for g in v.groups))
print("heat: unweighted verts", unweighted)
if unweighted > 0:
    # proxy method: voxel remesh copy -> auto weights -> data transfer
    print("HEAT FAILED -> proxy weights")
    for vg in list(body.vertex_groups):
        body.vertex_groups.remove(vg)
    proxy = body.copy()
    proxy.data = body_me.copy()
    link(proxy)
    proxy.modifiers.clear()
    rm = proxy.modifiers.new('R', 'REMESH')
    rm.mode = 'VOXEL'
    rm.voxel_size = 0.012
    set_active(proxy)
    bpy.ops.object.modifier_apply(modifier='R')
    set_active(arm, [proxy])
    bpy.ops.object.parent_set(type='ARMATURE_AUTO')
    dt = body.modifiers.new('DT', 'DATA_TRANSFER')
    dt.object = proxy
    dt.use_vert_data = True
    dt.data_types_verts = {'VGROUP_WEIGHTS'}
    dt.vert_mapping = 'POLYINTERP_NEAREST'
    set_active(body)
    bpy.ops.object.datalayout_transfer(modifier='DT')
    bpy.ops.object.modifier_move_to_index(modifier='DT', index=0)
    bpy.ops.object.modifier_apply(modifier='DT')
    bpy.data.objects.remove(proxy)

for n in BONE_NAMES:
    if n not in body.vertex_groups:
        body.vertex_groups.new(name=n)
VG = {g.name: g.index for g in body.vertex_groups}

# ---------------------------------------------------------------- detailing in bmesh
bm = bmesh.new()
bm.from_mesh(body_me)
dl = bm.verts.layers.deform.verify()
nrm = bm.verts.layers.float_vector.new('nrm')
part_l = bm.faces.layers.int.new('part')
t_l = bm.faces.layers.float.new('tpar')
wall_l = bm.faces.layers.int.new('wall')
bm.normal_update()
for v in bm.verts:
    v[nrm] = v.normal.copy()

bones_rest = {b.name: (b.head_local.copy(), b.tail_local.copy()) for b in arm_data.bones}
TORSO = {'Hips', 'Spine', 'Chest', 'UpperChest', 'LeftShoulder', 'RightShoulder'}
for f in bm.faces:
    c = f.calc_center_median()
    best = None
    for i, n in enumerate(BONE_NAMES):
        if n.endswith(('Hand', 'Foot', 'Toes', 'Head')):
            continue
        h, t = bones_rest[n]
        d, tp = seg_dist(c, h, t)
        if best is None or d < best[0]:
            best = (d, i, tp)
    f[part_l] = best[1]
    f[t_l] = best[2]
    f[wall_l] = 0


def fpart(f):
    return BONE_NAMES[f[part_l]]


def fside(f):
    return 1 if f.calc_center_median().x >= 0 else -1


def is_jacket(f):
    p, t, c = fpart(f), f[t_l], f.calc_center_median()
    if p in TORSO:
        return c.z > 0.90
    if p.endswith('UpperArm'):
        return True
    if p.endswith('LowerArm'):
        return t < 0.55
    return False


for f in bm.faces:
    p, t = fpart(f), f[t_l]
    if is_jacket(f):
        f.material_index = MI['Leather']
    elif p == 'Neck':
        f.material_index = MI['Skin']
    elif p.endswith('LowerArm'):
        f.material_index = MI['LeatherDark']
    elif p.endswith('LowerLeg') and t > 0.32:
        f.material_index = MI['LeatherDark']
    else:
        f.material_index = MI['Cloth']


def extrude(pred, offset, mat=None):
    faces = [f for f in bm.faces if f[wall_l] == 0 and pred(f)]
    if not faces:
        print("extrude: no faces")
        return []
    old = set(bm.verts)
    ret = bmesh.ops.extrude_face_region(bm, geom=faces)
    newv = [e for e in ret['geom'] if isinstance(e, bmesh.types.BMVert)]
    newf = [e for e in ret['geom'] if isinstance(e, bmesh.types.BMFace)]
    for v in newv:
        v.co += v[nrm] * offset
    tops = []
    for f in newf:
        if any(v in old for v in f.verts):
            f[wall_l] = 1
        else:
            tops.append(f)
        if mat is not None:
            f.material_index = MI[mat]
    # walls take the material of the region
    dead = [f for f in faces if f.is_valid]
    if dead:
        bmesh.ops.delete(bm, geom=dead, context='FACES')
    print("extruded", len(faces), "faces, tops", len(tops))
    return tops


extrude(lambda f: fpart(f).endswith('LowerArm') and 0.55 <= f[t_l] < 0.70, 0.011, 'LeatherDark')
extrude(lambda f: fpart(f).endswith('LowerLeg') and 0.32 <= f[t_l] < 0.42, 0.011, 'LeatherDark')


def _chest_plate(f):
    c = f.calc_center_median()
    return fpart(f) in ('Chest', 'UpperChest', 'Spine') and c.y < -0.05 and 1.17 < c.z < 1.40 and abs(c.x) < 0.125



# weight transfer source: the base body as it is now
from mathutils.kdtree import KDTree
from mathutils.bvhtree import BVHTree
_src = [(v.co.copy(), {g: w for g, w in v[dl].items()}) for v in bm.verts]
KD = KDTree(len(_src))
for i, (co, _) in enumerate(_src):
    KD.insert(co, i)
KD.balance()


def transfer(verts, k=5):
    for v in verts:
        acc = {}
        for co, i, d in KD.find_n(v.co, k):
            wt = 1.0 / max(d, 1e-4) ** 2
            for g, w in _src[i][1].items():
                acc[g] = acc.get(g, 0) + w * wt
        top = sorted(acc.items(), key=lambda kv: -kv[1])[:4]
        s = sum(w for _, w in top) or 1
        dv = v[dl]
        dv.clear()
        for g, w in top:
            dv[g] = w / s


def make_bvh():
    bm.faces.ensure_lookup_table()
    return BVHTree.FromBMesh(bm)


def surf_hit(bvh, center, d, far=0.6):
    """outermost surface point along direction d from center (ray cast inward from outside)."""
    d = V(d).normalized()
    loc, n, i, dist = bvh.ray_cast(V(center) + d * far, -d, far)
    if loc is None:
        return None, None
    return loc, n

# ---------------------------------------------------------------- surface-fitted clothing (separate shells, weights transferred)
RIM_MAT = {'Leather': 'LeatherDark', 'Metal': 'Trim'}


def is_rim(f, thick):
    """rim strip of a solidified shell: one edge ~thickness long and edge-on to a neighbour."""
    if min(e.calc_length() for e in f.edges) > thick * 1.6:
        return False
    nb = [lf for e in f.edges for lf in e.link_faces if lf is not f]
    return bool(nb) and min(abs(f.normal.dot(lf.normal)) for lf in nb) < 0.4


def finish(faces, mat, thick=None, bevel=0.0):
    faces = list(faces)
    rim = set()
    if thick:
        r = bmesh.ops.solidify(bm, geom=faces, thickness=thick)
        faces = list({f for f in r['geom'] if isinstance(f, bmesh.types.BMFace)} | set(faces))
        # rim faces are not in r['geom']; collect every face of the shell
        faces = list({lf for f in faces for v in f.verts for lf in v.link_faces})
        for f in faces:
            f.normal_update()
        rim = {f for f in faces if is_rim(f, thick)}
        for f in faces:   # materials first: faces rebuilt by the bevel copy them
            f.material_index = MI[RIM_MAT.get(mat, mat) if f in rim else mat]
            f.smooth = True
            f[wall_l] = 1
        if bevel > 0:
            # soften the slab look: chamfer the edges between the rim strip and the plate faces
            bed = list({e for f in rim for e in f.edges
                        if any(lf not in rim and lf in set(faces) for lf in e.link_faces)})
            if bed:
                br = bmesh.ops.bevel(bm, geom=bed, offset=bevel, segments=1, profile=0.5,
                                     affect='EDGES', clamp_overlap=True)
                newf = set(br['faces'])
                for f in newf:
                    f.material_index = MI[RIM_MAT.get(mat, mat)]
                sv = {v for f in faces if f.is_valid for v in f.verts} | set(br['verts'])
                faces = list({lf for v in sv for lf in v.link_faces})
                for f in faces:
                    f.normal_update()
        verts = list({v for f in faces for v in f.verts})
        for f in faces:
            f.smooth = True
            f[wall_l] = 1
        transfer(verts)
        return faces, verts
    verts = list({v for f in faces for v in f.verts})
    for f in faces:
        f.material_index = MI[mat]
        f.smooth = True
        f[wall_l] = 1
    transfer(verts)
    return faces, verts


def add_grid(grid):
    vg = [[bm.verts.new(p) for p in row] for row in grid]
    faces = []
    for r0, r1 in zip(vg, vg[1:]):
        for j in range(len(r0) - 1):
            faces.append(bm.faces.new((r0[j], r0[j + 1], r1[j + 1], r1[j])))
    bmesh.ops.recalc_face_normals(bm, faces=faces)
    return faces


def radial_ring(bvh, c, n, off, inside_out=False, fallback=0.1, smooth_max=False):
    rs, ds = [], []
    for i in range(n):
        a = 2 * math.pi * i / n
        d = V((math.sin(a), -math.cos(a), 0))
        if inside_out:
            loc = bvh.ray_cast(V(c), d, 0.5)[0]
        else:
            loc = surf_hit(bvh, c, d)[0]
        rs.append((loc - V(c)).length if loc else None)
        ds.append(d)
    good = [r for r in rs if r]
    rs = [r if r else (min(good) if good else fallback) for r in rs]
    if smooth_max:
        rs = [max(rs[i - 1], rs[i], rs[(i + 1) % n]) for i in range(n)]
    return [V(c) + d * (r + off) for d, r in zip(ds, rs)]


# skirt: two coat flaps (left / right) with slits front and back
bvh = make_bvh()
ROWS = [1.05, 0.985, 0.91, 0.83, 0.75, 0.68, 0.60]
for s, (th0, th1) in [(s, r) for s in (1, -1) for r in ((0.07, 1.50), (1.66, math.pi - 0.07))]:
    grid = []
    for z in ROWS:
        k = (1.05 - z) / 0.45
        c = V((0, 0.01, z))
        row = []
        for j in range(7):
            th = th0 + (th1 - th0) * j / 6
            d = V((s * math.sin(th), -math.cos(th), 0))
            hit = surf_hit(bvh, c, d)[0]
            r_hit = (hit - c).length + 0.02 if hit else 0.0
            rx, ry = 0.152 + 0.13 * k ** 1.3, 0.118 + 0.085 * k ** 1.3
            r_ell = 1 / math.sqrt((d.x / rx) ** 2 + (d.y / ry) ** 2)
            row.append(c + d * max(r_hit, r_ell))
        grid.append(row)
    _, sv = finish(add_grid(grid), 'Leather', 0.008)
    # coat flap skinning: hangs from the hips, front/side of the flap follows its own thigh with depth
    leg = ('Left' if s > 0 else 'Right') + 'UpperLeg'
    for v in sv:
        k = max(0.0, min(1.0, (1.03 - v.co.z) / 0.43))
        d = V((v.co.x, v.co.y - 0.01, 0)).normalized()
        front = max(0.0, -d.y)
        wl = min(0.95, (k ** 0.7) * (0.3 + 0.7 * front))
        dv = v[dl]
        dv.clear()
        dv[VG['Hips']] = 1.0 - wl
        if wl > 1e-4:
            dv[VG[leg]] = wl

bvh = make_bvh()
# belt over the skirt top
b0 = radial_ring(bvh, (0, 0.01, 0.995), 28, 0.004, smooth_max=True)
b1 = radial_ring(bvh, (0, 0.01, 1.065), 28, 0.004, smooth_max=True)
C_b = V((0, 0.01, 0))


def outward(pts, z, d):
    return [p + (V((p.x, p.y - 0.01, 0)).normalized() * d) for p in pts]


f, _ = add_loft(bm, [b0, outward(b0, 0, 0.012), outward(b1, 0, 0.012), b1], MI['LeatherDark'], False, False, closed_loop=True)
finish(f, 'LeatherDark')
# collar
# chest plate: surface-fitted shell with a V neck, clean outline
_cp = []
for zi in range(7):
    row = []
    for xi in range(9):
        xx = -0.135 + 0.27 * xi / 8
        zb = 1.16
        zt = 1.425 - 0.075 * max(0.0, 1 - abs(xx) / 0.09)
        zz = zb + (zt - zb) * zi / 6
        hit = bvh.ray_cast(V((xx, -0.5, zz)), V((0, 1, 0)), 1.0)[0]
        row.append((hit if hit else V((xx, -0.1, zz))) + V((xx * 0.02, -0.0035, 0)))
    _cp.append(row)
finish(add_grid(_cp), 'LeatherDark', 0.007, bevel=0.0025)
bvh = make_bvh()
BVH_BODY = bvh   # body + plates, no collar: surface for the medallion cord


def radial_arc(c, a0, a1, n, off):
    pts = []
    for i in range(n):
        a = a0 + (a1 - a0) * i / (n - 1)
        d = V((math.sin(a), -math.cos(a), 0))
        loc = bvh.ray_cast(V(c), d, 0.5)[0]
        r = (loc - V(c)).length if loc else 0.06
        pts.append(V(c) + d * (r + off))
    return pts


c_rows = [radial_ring(bvh, (0, 0.02, z), 18, off, inside_out=True, smooth_max=True)
          for z, off in ((1.468, 0.006), (1.52, 0.012), (1.585, 0.02))]
f, _ = add_loft(bm, c_rows, MI['Leather'], False, False)
finish(f, 'Leather', 0.007, bevel=0.002)

# diagonal baldric strap: right shoulder -> left hip, all the way around
bvh = make_bvh()
SP, SQ = V((-0.16, 0, 1.47)), V((0.16, 0, 1.03))
e2 = (SQ - SP).normalized()
e1 = V((0, 1, 0))
SC = V((0, 0.012, 1.26))
pts, nrs = [], []
NS = 40
for i in range(NS):
    a = 2 * math.pi * i / NS
    d = e1 * math.cos(a) + e2 * math.sin(a)
    loc, n = surf_hit(bvh, SC, d)
    if loc is None:
        continue
    pts.append(loc)
    nrs.append((loc - SC).normalized().lerp(n, 0.6).normalized())
nrs = [(nrs[i - 1] + nrs[i] + nrs[(i + 1) % len(nrs)]).normalized() for i in range(len(nrs))]
rings = []
for i, (p, n) in enumerate(zip(pts, nrs)):
    t = (pts[(i + 1) % len(pts)] - pts[i - 1]).normalized()
    w = n.cross(t).normalized()
    p = p + n * 0.003
    rings.append([p - w * 0.027, p + w * 0.027, p + w * 0.027 + n * 0.008, p - w * 0.027 + n * 0.008])
f, _ = add_loft(bm, rings, MI['Strap'], False, False, closed_loop=True)
finish(f, 'Strap')
STRAP_PTS = [(p + n * 0.012, n) for p, n in zip(pts, nrs) if p.y < 0 and 1.12 < p.z < 1.45]

# medallion placement + chain path over the collar
bvh = make_bvh()
hit = bvh.ray_cast(V((0, -0.6, 1.355)), V((0, 1, 0)))[0]
MED_C = hit + V((0, -0.006, 0))
Fp = MED_C + V((0, 0.0, 0.034))
CHAIN = []
for k in range(-6, 7):
    t = abs(k) / 6.0
    sgn = 1 if k >= 0 else -1
    # V from the medallion bail up to under the collar band (z 1.49 is inside the collar)
    x = sgn * 0.058 * math.sin(t * math.pi / 2)
    z = Fp.z + (1.495 - Fp.z) * t ** 1.3
    loc, n = BVH_BODY.ray_cast(V((x, -0.6, z)), V((0, 1, 0)), 1.0)[:2]
    if loc is None:
        continue
    if n.y > 0:
        n = -n
    CHAIN.append(loc + n * 0.0035)
for _ in range(2):
    CHAIN = [CHAIN[0]] + [(CHAIN[i - 1] + CHAIN[i] * 2 + CHAIN[i + 1]) / 4 for i in range(1, len(CHAIN) - 1)] + [CHAIN[-1]]

PAULDRON_VERTS = []
# pauldron: two layered caps over the left deltoid only (short, hugging the shoulder)
Sc = V((0.20, 0.012, 1.47))
A = V((0.8, 0, 0.6)).normalized()
P1 = A.cross(V((0, 1, 0))).normalized()
for amax, off, mat, th in ((46, 0.006, 'Trim', 0.007), (34, 0.014, 'LeatherDark', 0.006)):
    rings = []
    for k in range(5):
        al = D2R(3 + (amax - 3) * k / 4)
        ring = []
        for j in range(14):
            ph = 2 * math.pi * j / 14
            d = A * math.cos(al) + (P1 * math.cos(ph) + V((0, 1, 0)) * math.sin(ph)) * math.sin(al)
            loc = surf_hit(bvh, Sc, d, 0.5)[0]
            r = min((loc - Sc).length, 0.105) if loc else 0.08
            ring.append(Sc + d * (r + off + 0.006 * (k / 4) ** 2))
        rings.append(ring)
    f, _ = add_loft(bm, rings, MI[mat], True, False)
    _, pv = finish(f, mat, th, bevel=0.002)
    PAULDRON_VERTS.extend(pv)

# strap rivets
for p, n in STRAP_PTS[::max(1, len(STRAP_PTS) // 4)][:4]:
    r = bmesh.ops.create_uvsphere(bm, u_segments=5, v_segments=3, radius=0.008)
    for q in r['verts']:
        q.co = q.co * 1.0 + p
    finish({ff for q in r['verts'] for ff in q.link_faces}, 'Metal')


# pauldron keeps the weights transferred from the deltoid surface under it (finish -> transfer), so it hugs it

# ---------------------------------------------------------------- extra parts with explicit weights
HEAD_VERTS = set()


def weigh(verts, wfn):
    if wfn is HEAD or wfn(V((0, 0.12, 1.7))).get('Head', 0) > 0.5:
        HEAD_VERTS.update(verts)
    for v in verts:
        w = wfn(v.co)
        for k, val in w.items():
            if val > 0:
                v[dl][VG[k]] = val


def mark(faces, wall=1):
    for f in faces:
        f[wall_l] = wall


HEAD = lambda co: {'Head': 1.0}
HC = V((0, -0.004, 1.722))
HR = V((0.088, 0.104, 0.12))


def _g(x, s):
    return math.exp(-(x / s) ** 2)


def head_shape(u):
    """unit-sphere point -> head surface (local, before translation)."""
    x, y, z = u
    az = math.atan2(abs(x), -y)  # 0 = front
    sx = 1.0
    if z < 0:
        sx = 1.0 - 0.22 * (-z) ** 1.3  # narrower jaw
    if y > 0:
        y *= 1.1  # cranium back
    if z > 0.2:
        sx *= 1.03
    # cheekbones out, eye sockets in, brow ridge out
    bump = 0.07 * _g(az - D2R(52), D2R(16)) * _g(z + 0.02, 0.13)
    bump -= 0.035 * _g(az - D2R(22), D2R(10)) * _g(z - 0.1, 0.07)
    bump += 0.03 * _g(az - D2R(20), D2R(22)) * _g(z - 0.27, 0.06)
    p = V((x * HR.x * sx, y * HR.y, z * HR.z)) * (1 + bump)
    if z < -0.5 and u[1] < -0.3:
        p.y -= 0.01 * (-z - 0.5) * 2  # chin forward
    return p


def head_pt(u, scale=1.0, lift=0.0):
    u = V(u).normalized()
    return HC + head_shape(u) * scale + u * lift


def add_sphere_part(scale=1.0, keep=None, mat=0, segs=(20, 12), solid=None, matfn=None, lift=None):
    ret = bmesh.ops.create_uvsphere(bm, u_segments=segs[0], v_segments=segs[1], radius=1.0)
    verts = ret['verts']
    faces = list({f for v in verts for f in v.link_faces})
    unit = {v: v.co.normalized() for v in verts}
    for v in verts:
        v.co = HC + head_shape(unit[v]) * scale + (unit[v] * lift(unit[v]) if lift else V())
    if keep is not None:
        kill = [f for f in faces if not keep(sum((unit[v] for v in f.verts), V()) / len(f.verts))]
        bmesh.ops.delete(bm, geom=kill, context='FACES')
        faces = [f for f in faces if f.is_valid]
    for f in faces:
        f.material_index = mat if matfn is None else matfn(sum((unit[v] for v in f.verts), V()) / len(f.verts))
        f.smooth = True
    bmesh.ops.recalc_face_normals(bm, faces=faces)
    verts = list({v for f in faces for v in f.verts})
    if solid:
        r = bmesh.ops.solidify(bm, geom=faces, thickness=solid)
        verts = list({v for v in r['geom'] if isinstance(v, bmesh.types.BMVert)} | set(verts))
        # rim strips are created with material 0 (skin) -> give the whole shell the part material
        for f in {lf for v in verts for lf in v.link_faces}:
            f.material_index = mat
            f.smooth = True
    weigh(verts, HEAD)
    mark([f for v in verts for f in v.link_faces])
    return verts


def az_of(u):
    return abs(math.atan2(u.x, -u.y))


# head (denser for the face shaping)
add_sphere_part(1.0, None, MI['Skin'], segs=(20, 13))
# hair cap under the strands (pulled back, hairline above the brow)
from mathutils import noise as _noise


def _cap_keep(u):
    az = az_of(u)
    if u.z > 0.5 or (az > D2R(40) and u.z > 0.3) or (az > D2R(78) and u.z > -0.45):
        return True
    # occiput down to the nape hairline (the head is pitched forward later, which lifts the back)
    return az > D2R(108) and u.z > -0.45 - 0.5 * min(1.0, (az - D2R(108)) / D2R(40))


def _cap_lift(u):
    n = _noise.noise(V(u) * 2.6 + V((3.1, 1.7, 0.4)))
    front = max(0.0, -u.y) * max(0.0, u.z)   # fuller swept-back mass above the brow
    return 0.008 + 0.004 * n + 0.006 * max(0.0, u.z) + 0.012 * front   # volume variation, fuller crown


add_sphere_part(1.03, _cap_keep, MI['Hair'], solid=0.005, segs=(14, 11), lift=_cap_lift)
# short beard following the jaw: chin + jawline, mouth left open, cheeks bare
def _beard(u):
    az = az_of(u)
    if az > D2R(100):
        return False
    lower = u.z < -0.5 + 0.28 * (az / D2R(100)) ** 1.5
    jaw = u.z < -0.3 + 0.12 * (az / D2R(100)) and az > D2R(38)
    mouth = az < D2R(13) and -0.5 < u.z < -0.41
    return (lower or jaw) and not mouth


def _beard_lift(u):
    az = az_of(u)
    depth = max(0.0, min(1.0, (-u.z - 0.3) / 0.45))     # 0 at the cheek edge, 1 at chin / under-jaw
    front = 1.0 - 0.45 * min(1.0, az / D2R(100))
    return 0.003 + 0.024 * depth ** 1.2 * front + 0.003 * _noise.noise(V(u) * 5.0)


add_sphere_part(1.012, _beard, MI['Beard'], segs=(22, 14), solid=0.006, lift=_beard_lift)


def add_box(c, ax, ay, az, hx, hy, hz, mat, wfn, p=4.0):
    rings = []
    for k in (-1, -0.6, 0.6, 1):
        s = 1.0 if abs(k) < 1 else 0.82
        rings.append(ring_pts(V(c) + V(az) * (hz * k), ax, ay, hx * s, hy * s, 8, p, math.pi / 8))
    f, v = add_loft(bm, rings, mat)
    weigh(v, wfn)
    mark(f)
    return f, v


def add_ell(c, r, scl, mat, segs=(10, 6), wfn=HEAD):
    rr = bmesh.ops.create_uvsphere(bm, u_segments=segs[0], v_segments=segs[1], radius=r)
    for vv in rr['verts']:
        vv.co = vv.co * V(scl) + V(c)
    ef = list({ff for vv in rr['verts'] for ff in vv.link_faces})
    for ff in ef:
        ff.material_index = mat
        ff.smooth = True
    weigh(rr['verts'], wfn)
    mark(ef)
    return rr['verts']


X, Y, Z = V((1, 0, 0)), V((0, 1, 0)), V((0, 0, 1))
# brows (heavy, slightly angled down to the nose), nose, ears
for s in (1, -1):
    bp = [head_pt((s * math.sin(D2R(a)), -math.cos(D2R(a)), zz), 1.0, 0.002) for a, zz in ((6, 0.2), (14, 0.235), (24, 0.25), (33, 0.24), (41, 0.215))]
    f, v = add_tube(bm, bp, [(0.006, 0.006), (0.009, 0.0065), (0.009, 0.006), (0.008, 0.005), (0.005, 0.004)], n=6, mat=MI['Beard'], hint=Y)
    weigh(v, HEAD); mark(f)
f, v = add_tube(bm, [V((0, -0.1, 1.742)), V((0, -0.111, 1.714)), V((0, -0.12, 1.697)), V((0, -0.113, 1.688))], [0.007, 0.0105, 0.012, 0.008], n=6, mat=MI['Skin'], hint=Y)
weigh(v, HEAD); mark(f)
for s in (1, -1):
    f, v = add_tube(bm, [V((s * 0.08, 0.012, 1.715)), V((s * 0.096, 0.016, 1.715))], [(0.022, 0.032), (0.018, 0.028)], n=8, mat=MI['Skin'], hint=Z)
    weigh(v, HEAD); mark(f)

# eyes: white almond, yellow iris, vertical slit pupil, heavy upper lid
for s in (1, -1):
    ue = V((s * 0.36, -0.92, 0.1)).normalized()
    nrm_e = V((s * 0.25, -1, 0.02)).normalized()
    ec = head_pt(ue, 1.0) + nrm_e * 0.0
    add_ell(ec, 1.0, (0.0125, 0.0062, 0.0085), MI['EyeWhite'], (8, 5))
    ic = ec + V((-s * 0.0012, -0.0058, 0.0004))
    add_ell(ic, 1.0, (0.0058, 0.0016, 0.0062), MI['Iris'], (8, 4))
    add_ell(ic + V((0, -0.0014, 0)), 1.0, (0.0016, 0.0008, 0.0045), MI['Eye'], (4, 3))
    lid = [ec + V((s * dx, -0.0035 - 0.0035 * (1 - abs(dx) / 0.014), 0.0068 - 0.004 * (abs(dx) / 0.014) ** 2)) for dx in (-0.014, -0.007, 0.0, 0.007, 0.014)]
    f, v = add_tube(bm, lid, [(0.0035, 0.0025), (0.0045, 0.0032), (0.005, 0.0034), (0.0045, 0.0032), (0.0035, 0.0025)], n=6, mat=MI['Skin'], hint=Y)
    weigh(v, HEAD); mark(f)
# mouth line and short mustache joining the beard
f, v = add_tube(bm, [head_pt((s * math.sin(D2R(a)), -math.cos(D2R(a)), -0.47), 1.0, 0.0005) for s, a in ((-1, 20), (-1, 8), (1, 0), (1, 8), (1, 20))],
                [0.004, 0.0055, 0.006, 0.0055, 0.004], n=6, mat=MI['Lip'], hint=Y)
weigh(v, HEAD); mark(f)
f, v = add_tube(bm, [head_pt((s * math.sin(D2R(a)), -math.cos(D2R(a)), zz), 1.0, 0.004) for s, a in
                     ((-1, 30), (-1, 22), (-1, 9), (1, 0), (1, 9), (1, 22), (1, 30))
                     for zz in [(-0.4 if a < 25 else -0.5)]],
                [0.005, 0.007, 0.008, 0.008, 0.008, 0.007, 0.005], n=6, mat=MI['Beard'], hint=Y)
weigh(v, HEAD); mark(f)

# hair clumps swept back to the ponytail tie: round tapered locks with uneven tips at the hairline
TIE = V((0, 0.118, 1.735))
u_tie = (TIE - HC).normalized()
# fewer, larger swept-back locks: a clean hairline mass in front, consistent flow to the tie
CLUMPS = []
for i, ax in enumerate((-0.72, -0.42, -0.14, 0.14, 0.42, 0.72)):
    jit = math.sin(i * 2.3) * 0.5 + 0.5
    # locks emerge from the cap a little behind the hairline, so the cap edge forms one clean front mass
    CLUMPS.append((V((ax * 0.85, -0.5 + 0.2 * abs(ax), 0.74 - 0.3 * ax * ax + 0.02 * jit)).normalized(),
                   0.036 - 0.008 * abs(ax), 0.014 + 0.006 * jit))
for s_ in (1, -1):   # side sweeps over the temples, above the ears
    CLUMPS.append((V((s_ * 0.86, -0.36, 0.28)).normalized(), 0.028, 0.012))
    CLUMPS.append((V((s_ * 0.9, 0.05, 0.2)).normalized(), 0.026, 0.01))
for u0, w, hgt in CLUMPS:
    path, radii = [], []
    NP = 6
    for k in range(NP):
        t = k / (NP - 1)
        uu = u0.slerp(u_tie, t)
        lift = 0.009 + hgt * math.sin(math.pi * min(1.0, t * 1.15)) - 0.004 * t
        path.append(head_pt(uu, 1.03, lift))
        r = w * (0.45 + 0.55 * math.sin(math.pi * min(1.0, 0.12 + t * 0.88)))
        radii.append((r, r * 0.68))
    f, v = add_tube(bm, path, radii, n=6, mat=MI['Hair'], hint=(path[2] - HC).normalized())
    weigh(v, HEAD); mark(f)
# nape / side tufts: short tapered locks hanging from the lower hairline, uneven lengths
for i, az in enumerate((-140, -110, 110, 140, 180)):
    a_ = D2R(az)
    ln = 0.035 + 0.025 * (0.5 + 0.5 * math.sin(i * 1.9))
    zz = -0.42 if abs(az) < 115 else (-0.62 if abs(az) < 140 else -0.8)
    ub = V((math.sin(a_), -math.cos(a_), zz + 0.18)).normalized()
    p0 = head_pt(ub, 1.03, 0.014)
    out = (p0 - HC).normalized()
    down = (V((0, 0.25, -1)) - out * 0.15).normalized()
    pts = [p0, p0 + down * ln * 0.5 + out * 0.006, p0 + down * ln]
    f, v = add_tube(bm, pts, [(0.016, 0.009), (0.012, 0.007), (0.002, 0.002)], n=5, mat=MI['Hair'], hint=out)
    weigh(v, HEAD); mark(f)
# loose locks at the temples
for s in (1, -1):
    pts = [head_pt((s * 0.62, -0.62, 0.42), 1.04, 0.006), head_pt((s * 0.78, -0.55, 0.15), 1.04, 0.01),
           head_pt((s * 0.86, -0.46, -0.15), 1.04, 0.012), head_pt((s * 0.84, -0.45, -0.42), 1.04, 0.01)]
    f, v = add_tube(bm, pts, [(0.012, 0.006), (0.014, 0.006), (0.011, 0.005), (0.004, 0.003)], n=5, mat=MI['Hair'], hint=V((s, -0.3, 0)))
    weigh(v, HEAD); mark(f)

# ponytail + hair tie
pt_path = [V((0, 0.105, 1.745)), V((0, 0.135, 1.70)), V((0, 0.152, 1.64)), V((0, 0.158, 1.58)), V((0, 0.152, 1.51)), V((0, 0.14, 1.45))]
f, v = add_tube(bm, pt_path, [0.03, 0.032, 0.03, 0.024, 0.016, 0.006], n=7, mat=MI['Hair'], hint=X)
weigh(v, lambda co: {'Head': 1.0} if co.z > 1.62 else {'Head': 0.6, 'Neck': 0.4})
mark(f)
f, v = add_tube(bm, [V((0, 0.124, 1.722)), V((0, 0.137, 1.70))], [0.035, 0.036], n=10, mat=MI['LeatherDark'], hint=X)
weigh(v, HEAD); mark(f)


# pitch the whole head slightly forward (reads less 'looking up'), then scale it to ~7.5 heads
_rot = Matrix.Rotation(D2R(9), 3, 'X')
_piv = V((0, 0.02, 1.62))
HEAD_SCALE = 0.9
_spiv = V((0, 0.03, 1.63))
HEAD_DROP = 0.022   # shortens the visible neck ~18%
for v in HEAD_VERTS:
    v.co = _spiv + (_piv + _rot @ (v.co - _piv) - _spiv) * HEAD_SCALE - V((0, 0, HEAD_DROP))

# hands (mitten + thumb) and boots
def hand_weights(side):
    return lambda co: {side + 'Hand': 1.0}


for side, s in (('Left', 1), ('Right', -1)):
    b = arm_data.bones[side + 'Hand']
    w = b.head_local.copy()
    mtx = b.matrix_local.to_3x3()
    u, sidev, n = mtx.col[1].normalized(), mtx.col[0].normalized(), mtx.col[2].normalized()
    front = V((0, -1, 0))
    front = (front - u * front.dot(u) - n * front.dot(n)).normalized()
    palm = -n
    # palm block: wrist -> knuckles, slightly cupped (palm side hollow)
    stations = [(-0.012, 0.031, 0.016, 0.0), (0.025, 0.037, 0.017, 0.002), (0.062, 0.042, 0.016, 0.004), (0.088, 0.041, 0.013, 0.006)]
    rings = [ring_pts(w + u * su + palm * (0.004 + cn), front, n, ra, rb, 8, 3.0, math.pi / 8) for su, ra, rb, cn in stations]
    f, v = add_loft(bm, rings, MI['LeatherDark'])
    weigh(v, hand_weights(side)); mark(f)
    # finger groups: index, middle+ring (merged), pinky; spread a little and curled into a casting claw
    for off, wd, th, ln, spread in ((0.027, 0.0105, 0.0095, 0.072, 0.2), (0.0, 0.019, 0.010, 0.08, 0.02), (-0.027, 0.0095, 0.0085, 0.058, -0.26)):
        base = w + u * 0.085 + front * off + palm * 0.005
        d0 = (u + front * spread).normalized()
        pts, dirs = [base], d0
        seglen = [ln * 0.42, ln * 0.33, ln * 0.25]
        cur = base
        for k, ang in enumerate((5, 10, 12)):
            dirs = (Matrix.Rotation(D2R(ang), 3, dirs.cross(palm).normalized()) @ dirs).normalized()
            cur = cur + dirs * seglen[k]
            pts.append(cur)
        f, v = add_tube(bm, pts, [(wd, th), (wd * 0.95, th * 0.92), (wd * 0.88, th * 0.85), (wd * 0.7, th * 0.7)], n=6, mat=MI['LeatherDark'], hint=n)
        weigh(v, hand_weights(side)); mark(f)
    # thumb on the front (-Y) side, opposed toward the palm
    t0 = w + u * 0.022 + front * 0.03 + palm * 0.008
    tdir = (u * 0.55 + front * 0.75 + palm * 0.3).normalized()
    tdir2 = (u * 0.85 + front * 0.35 + palm * 0.25).normalized()
    f, v = add_tube(bm, [t0, t0 + tdir * 0.03, t0 + tdir * 0.03 + tdir2 * 0.028, t0 + tdir * 0.03 + tdir2 * 0.048],
                    [0.015, 0.012, 0.0105, 0.0075], n=6, mat=MI['LeatherDark'], hint=n)
    weigh(v, hand_weights(side)); mark(f)
    # glove cuff
    f, v = add_loft(bm, [ring_pts(w + u * su, front, n, ra, rb, 8, 2.5, math.pi / 8) for su, ra, rb in ((-0.045, 0.037, 0.031), (-0.008, 0.041, 0.031))], MI['Leather'])
    weigh(v, lambda co, side=side: {side + 'Hand': 0.5, side + 'LowerArm': 0.5}); mark(f)

for side, s in (('Left', 1), ('Right', -1)):
    x = s * 0.105
    st = [(0.065, 0.040, 0.085), (0.045, 0.050, 0.125), (0.0, 0.052, 0.12), (-0.06, 0.054, 0.085),
          (-0.12, 0.052, 0.068), (-0.17, 0.045, 0.058), (-0.205, 0.03, 0.04)]
    rings = [ring_pts(V((x, y, h / 2)), X, Z, wd, h / 2, 8, 3.0, math.pi / 8) for y, wd, h in st]
    f, v = add_loft(bm, rings, MI['LeatherDark'])

    def fw(co, side=side):
        t = max(0.0, min(1.0, (-0.09 - co.y) / 0.05))
        return {side + 'Foot': 1 - t, side + 'Toes': t}
    weigh(v, fw); mark(f)

# belt buckle
f, v = add_box((0, -0.128, 1.033), X, Z, Y, 0.032, 0.026, 0.008, MI['Metal'], lambda co: {'Hips': 1.0})
# belt pouches on both hips + buckle on the baldric
for s_ in (1, -1):
    out = V((s_ * 0.85, -0.52, 0)).normalized()
    c0 = V((s_ * 0.118, -0.075, 0.985)) + out * 0.03
    tang = Z.cross(out).normalized()
    add_box(c0, tang, Z, out, 0.042, 0.05, 0.022, MI['LeatherDark'], lambda co: {'Hips': 1.0})
    add_box(c0 + Z * 0.035 + out * 0.012, tang, Z, out, 0.045, 0.022, 0.016, MI['Leather'], lambda co: {'Hips': 1.0})
if STRAP_PTS:
    bp_, bn_ = STRAP_PTS[len(STRAP_PTS) // 2]
    bt = Z.cross(bn_).normalized()
    add_box(bp_ + bn_ * 0.002, bt, bn_.cross(bt).normalized(), bn_, 0.03, 0.03, 0.006, MI['Metal'], lambda co: {'Chest': 0.6, 'UpperChest': 0.4})
bm.verts.layers.float_vector.remove(nrm)
bm.to_mesh(body_me)
bm.free()
body_me.update()

set_active(body)
for p in body_me.polygons:
    p.use_smooth = True
bpy.ops.object.shade_smooth_by_angle(angle=D2R(40))
# hair, beard, lips: fully smooth (stylised locks, not faceted shards)
_soft = {MI['Hair'], MI['Beard'], MI['Lip']}
_ef = {}
for p in body_me.polygons:
    for ek in p.edge_keys:
        _ef.setdefault(ek, []).append(p.material_index)
if 'sharp_edge' in body_me.attributes:
    _sa = body_me.attributes['sharp_edge'].data
    for e in body_me.edges:
        if all(m in _soft for m in _ef.get(e.key, [-1])):
            _sa[e.index].value = False
bpy.ops.object.vertex_group_limit_total(group_select_mode='ALL', limit=4)
bpy.ops.object.vertex_group_normalize_all(group_select_mode='ALL', lock_active=False)
for a in ('part', 'tpar', 'wall'):
    if a in body_me.attributes:
        body_me.attributes.remove(body_me.attributes[a])

# ---------------------------------------------------------------- rigid accessories
def bone_parent(obj, bone):
    """parent obj to bone keeping its world transform; mesh origin moved to geometry center."""
    me = obj.data
    c = sum((v.co for v in me.vertices), V()) / len(me.vertices)
    me.transform(Matrix.Translation(-c))
    obj.parent = arm
    obj.parent_type = 'BONE'
    obj.parent_bone = bone
    bpy.context.view_layer.update()
    obj.matrix_world = Matrix.Translation(c)
    bpy.context.view_layer.update()


def new_mesh_obj(name):
    me = bpy.data.meshes.new(name)
    o = link(bpy.data.objects.new(name, me))
    for n in MAT_ORDER:
        me.materials.append(MATS[n])
    return o


def build_sword(name, s, ydepth):
    o = new_mesh_obj(name)
    b = bmesh.new()
    throat = V((s * 0.085, ydepth, 1.5))
    tip = V((-s * 0.16, ydepth + 0.012, 0.76))
    d = (tip - throat).normalized()  # downwards along scabbard
    wdir = d.cross(Y).normalized()
    L = (tip - throat).length
    # scabbard (leather) + metal throat + chape
    sc = []
    for k, wd, th in ((0.0, 0.032, 0.016), (0.04, 0.03, 0.014), (0.5, 0.027, 0.013), (0.86, 0.023, 0.012)):
        sc.append(ring_pts(throat + d * (L * k), wdir, Y, wd, th, 8, 3.0, math.pi / 8))
    add_loft(b, sc, MI['LeatherDark'])
    add_loft(b, [ring_pts(throat + d * (L * k), wdir, Y, wd, th, 8, 3.0, math.pi / 8)
                 for k, wd, th in ((-0.01, 0.036, 0.019), (0.07, 0.034, 0.018))], MI['Metal'])
    add_loft(b, [ring_pts(throat + d * (L * k), wdir, Y, wd, th, 8, 3.0, math.pi / 8)
                 for k, wd, th in ((0.84, 0.025, 0.014), (0.97, 0.016, 0.011), (1.0, 0.006, 0.006))], MI['Metal'])
    # band straps around scabbard
    for k in (0.15,):
        add_loft(b, [ring_pts(throat + d * (L * kk), wdir, Y, 0.032 - 0.006 * k, 0.017, 8, 3.0, math.pi / 8)
                     for kk in (k, k + 0.035)], MI['Leather'])
    # hilt: crossguard, grip, pommel
    up = -d
    g0 = throat + up * 0.025
    add_loft(b, [ring_pts(g0 + wdir * (0.095 * k), up, Y, 0.012 if abs(k) < 1 else 0.009, 0.012 if abs(k) < 1 else 0.009, 6, 2.0, math.pi / 6)
                 for k in (-1, -0.3, 0.3, 1)], MI['Metal'])
    add_tube(b, [g0 + up * 0.01, g0 + up * 0.1, g0 + up * 0.19], [0.014, 0.0125, 0.0135], n=6, mat=MI['LeatherDark'], hint=Y)
    add_tube(b, [g0 + up * 0.19, g0 + up * 0.21, g0 + up * 0.235], [0.018, 0.022, 0.012], n=6, mat=MI['Metal'], hint=Y)
    b.to_mesh(o.data)
    b.free()
    return o


sword_r = build_sword('Sword_R', -1, 0.158)
sword_l = build_sword('Sword_L', 1, 0.19)

# ---------------------------------------------------------------- rescale to the 1.85 m spec
bpy.context.view_layer.update()
_top = max(max(v.co.z for v in o.data.vertices) for o in (body, sword_r, sword_l))
_bot = min(v.co.z for v in body.data.vertices)
FIT = 1.85 / (_top - _bot)
print("height before fit", round(_top - _bot, 4), "fit scale", round(FIT, 4))
_S = Matrix.Scale(FIT, 4)
for o in (body, sword_r, sword_l):
    o.data.transform(_S)
set_active(arm)
bpy.ops.object.mode_set(mode='EDIT')
for eb in arm_data.edit_bones:
    eb.head = eb.head * FIT
    eb.tail = eb.tail * FIT
bpy.ops.object.mode_set(mode='OBJECT')
MED_C = MED_C * FIT
CHAIN = [p * FIT for p in CHAIN]
bpy.context.view_layer.update()

med = new_mesh_obj('Medallion')
b = bmesh.new()
mc = MED_C.copy()
nrm_m = V((0, -1, 0))
add_loft(b, [ring_pts(mc + nrm_m * dd, X, Z, r, r, 12) for dd, r in ((-0.004, 0.03), (0.003, 0.033), (0.006, 0.031))], MI['Metal'])
# emblem: raised ring + three-bar mark (generic)
ring = [mc + nrm_m * 0.008 + (X * math.cos(a) + Z * math.sin(a)) * 0.022 for a in [2 * math.pi * i / 12 for i in range(12)]]
add_tube(b, ring, [0.0035] * 12, n=4, mat=MI['Metal'], closed_loop=True, cap0=False, cap1=False, hint=Y)
for k in range(3):
    a = math.pi / 2 + k * 2 * math.pi / 3
    dvec = X * math.cos(a) + Z * math.sin(a)
    add_tube(b, [mc + nrm_m * 0.008 + dvec * 0.003, mc + nrm_m * 0.008 + dvec * 0.016], [0.003, 0.002], n=4, mat=MI['Metal'], hint=Y)
# chain loop around the neck
chain_pts = CHAIN
add_tube(b, chain_pts, [0.003] * len(CHAIN), n=4, mat=MI['Trim'], hint=Y)
b.to_mesh(med.data)
b.free()
bone_parent(med, 'Chest')
# sheathed swords are rigid props: parented to the Chest bone, no skinning, so the blades never bend
for o in (sword_r, sword_l):
    bone_parent(o, 'Chest')

for o in (sword_r, sword_l, med):
    set_active(o)
    for p in o.data.polygons:
        p.use_smooth = True
    bpy.ops.object.shade_smooth_by_angle(angle=D2R(40))

# fireball socket at the right palm; local -Y points out of the palm
hb = arm_data.bones['RightHand']
hm = hb.matrix_local.to_3x3()
u, n = hm.col[1].normalized(), hm.col[2].normalized()
palm_pos = hb.head_local + u * 0.065 - n * 0.045
yax = n  # -Y = -n = palm-out
zax = u
xax = yax.cross(zax).normalized()
sock = new_empty('FireballSocket', (0, 0, 0), 0.06, 'ARROWS')
sock.parent = arm
sock.parent_type = 'BONE'
sock.parent_bone = 'RightHand'
bpy.context.view_layer.update()
mw = Matrix((xax, yax, zax)).transposed().to_4x4()
mw.translation = palm_pos
sock.matrix_world = mw
bpy.context.view_layer.update()

print("BUILD STAGE OK")
exec(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'anim_caster.py')).read())
