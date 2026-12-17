"""Shared helpers for the caster character build (Blender 5.2)."""
import bpy, bmesh, math, os
from mathutils import Vector, Matrix, Quaternion, Euler

V = Vector
D2R = math.radians
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # the Art/ folder

PALETTE = {
    # name: (rgb, metallic, roughness)
    'Skin':        ((0.6, 0.39, 0.28), 0.0, 0.6),     # warmer/darker than spec so the face reads at distance
    'Leather':     ((0.12, 0.08, 0.05), 0.0, 0.55),
    'LeatherDark': ((0.055, 0.037, 0.025), 0.0, 0.5),
    'Cloth':       ((0.08, 0.08, 0.09), 0.0, 0.85),
    'Metal':       ((0.6, 0.6, 0.62), 1.0, 0.35),
    'Hair':        ((0.85, 0.85, 0.82), 0.0, 0.6),
    'Eye':         ((0.035, 0.03, 0.025), 0.0, 0.3),
    'Beard':       ((0.34, 0.33, 0.31), 0.0, 0.8),   # grey, clearly darker than the hair
    'EyeWhite':    ((0.82, 0.8, 0.74), 0.0, 0.3),
    'Iris':        ((0.95, 0.62, 0.08), 0.0, 0.3),
    'Trim':        ((0.26, 0.25, 0.25), 1.0, 0.62),   # toned-down steel for pauldron rims
    'Lip':         ((0.4, 0.19, 0.15), 0.0, 0.5),
    'Strap':       ((0.21, 0.125, 0.065), 0.0, 0.5),  # baldric / harness, lighter than the plates
}
MAT_ORDER = ['Skin', 'Leather', 'LeatherDark', 'Cloth', 'Metal', 'Hair', 'Eye', 'Beard', 'EyeWhite', 'Iris', 'Trim', 'Lip', 'Strap']
MI = {n: i for i, n in enumerate(MAT_ORDER)}


def make_materials():
    mats = {}
    for name in MAT_ORDER:
        col, met, rough = PALETTE[name]
        m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
        try:
            m.use_nodes = True
        except Exception:
            pass
        bsdf = next(n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
        for inp in bsdf.inputs:
            if inp.type == 'RGBA' and inp.name == 'Base Color':
                inp.default_value = (*col, 1.0)
        bsdf.inputs['Metallic'].default_value = met
        bsdf.inputs['Roughness'].default_value = rough
        m.diffuse_color = (*col, 1.0)
        m.metallic = met
        m.roughness = rough
        mats[name] = m
    return mats


def ring_pts(c, a, b, ra, rb, n, p=2.0, phase=0.0):
    pts = []
    for i in range(n):
        th = 2 * math.pi * i / n + phase
        ct, st = math.cos(th), math.sin(th)
        x = math.copysign(abs(ct) ** (2.0 / p), ct)
        y = math.copysign(abs(st) ** (2.0 / p), st)
        pts.append(V(c) + V(a) * (ra * x) + V(b) * (rb * y))
    return pts


def add_loft(bm, rings, mat=0, cap0=True, cap1=True, closed_loop=False):
    """rings: list of point lists (same count). Returns (faces, verts)."""
    vr = [[bm.verts.new(p) for p in r] for r in rings]
    n = len(rings[0])
    faces = []
    pairs = list(zip(vr, vr[1:]))
    if closed_loop:
        pairs.append((vr[-1], vr[0]))
    for r0, r1 in pairs:
        for i in range(n):
            faces.append(bm.faces.new((r0[i], r0[(i + 1) % n], r1[(i + 1) % n], r1[i])))
    verts = [v for r in vr for v in r]
    for cap, r in ((cap0, vr[0]), (cap1, vr[-1])):
        if cap and not closed_loop:
            c = bm.verts.new(sum((v.co for v in r), V()) / n)
            verts.append(c)
            for i in range(n):
                faces.append(bm.faces.new((c, r[(i + 1) % n], r[i])))
    for f in faces:
        f.material_index = mat
        f.smooth = True
    bmesh.ops.recalc_face_normals(bm, faces=faces)
    return faces, verts


def frames_along(path, hint=V((0, 0, 1))):
    """parallel-transport frames (t, a, b) for each point of a polyline."""
    out = []
    a_prev = None
    for i, p in enumerate(path):
        p0 = path[max(i - 1, 0)]
        p1 = path[min(i + 1, len(path) - 1)]
        t = (V(p1) - V(p0)).normalized()
        if a_prev is None:
            h = V(hint)
            if abs(h.dot(t)) > 0.95:
                h = V((1, 0, 0))
            a = t.cross(h).normalized()
        else:
            a = (a_prev - t * a_prev.dot(t)).normalized()
        b = a.cross(t).normalized()
        out.append((t, a, b))
        a_prev = a
    return out


def add_tube(bm, path, radii, n=8, mat=0, cap0=True, cap1=True, hint=V((0, 0, 1)), p=2.0, rb_scale=1.0, closed_loop=False):
    fr = frames_along(path, hint)
    rings = []
    for pt, r, (t, a, b) in zip(path, radii, fr):
        if isinstance(r, (tuple, list)):
            ra, rb = r
        else:
            ra, rb = r, r * rb_scale
        rings.append(ring_pts(pt, a, b, ra, rb, n, p))
    return add_loft(bm, rings, mat, cap0, cap1, closed_loop)


def quat_from_axes(y, zhint):
    y = V(y).normalized()
    x = y.cross(V(zhint)).normalized()
    z = x.cross(y).normalized()
    m = Matrix((x, y, z)).transposed()
    return m.to_quaternion()


def seg_dist(p, a, b):
    ab = b - a
    t = max(0.0, min(1.0, (p - a).dot(ab) / ab.length_squared))
    return (p - (a + ab * t)).length, t


def link(obj):
    bpy.context.scene.collection.objects.link(obj)
    return obj


def new_empty(name, loc=(0, 0, 0), size=0.05, typ='PLAIN_AXES'):
    e = bpy.data.objects.new(name, None)
    e.empty_display_type = typ
    e.empty_display_size = size
    e.location = loc
    link(e)
    return e


def set_active(obj, select=()):
    bpy.context.view_layer.update()
    for o in bpy.context.scene.objects:
        if o is not None:
            o.select_set(False)
    for o in select:
        o.select_set(True)
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
