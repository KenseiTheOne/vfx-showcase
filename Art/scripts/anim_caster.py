# Executed inside build_caster.py namespace (arm, body, sword_r, sword_l, med, sock, BONE_NAMES ...).
# Builds a temporary IK control rig, samples it per frame, bakes clean FK keys into actions,
# removes the rig, exports FBX, writes report.json and saves the .blend.
import json

sc = bpy.context.scene
vl = bpy.context.view_layer
pose = arm.pose
for pb in pose.bones:
    pb.rotation_mode = 'QUATERNION'
REST = {b.name: b.matrix_local.copy() for b in arm.data.bones}
RQ = {n: m.to_quaternion() for n, m in REST.items()}
TAIL = {b.name: b.tail_local.copy() for b in arm.data.bones}
HEADP = {b.name: b.head_local.copy() for b in arm.data.bones}

# ---------------------------------------------------------------- control rig
C = {}
for side, s in (('Left', 1), ('Right', -1)):
    C[side + 'Wrist'] = new_empty('CTRL_' + side + 'Wrist', HEADP[side + 'Hand'])
    C[side + 'Elbow'] = new_empty('CTRL_' + side + 'Elbow', (s * 0.5, 0.5, 1.27))
    C[side + 'Ankle'] = new_empty('CTRL_' + side + 'Ankle', TAIL[side + 'LowerLeg'])
    C[side + 'Knee'] = new_empty('CTRL_' + side + 'Knee', (s * 0.105, -0.6, 0.52))
    fr = new_empty('CTRL_' + side + 'FootRot', HEADP[side + 'Foot'])
    fr.rotation_mode = 'QUATERNION'
    fr.rotation_quaternion = RQ[side + 'Foot']
    C[side + 'FootRot'] = fr
hr = new_empty('CTRL_RightHandRot', HEADP['RightHand'])
hr.rotation_mode = 'QUATERNION'
C['RightHandRot'] = hr


def add_ik(bone, tgt, pole):
    c = pose.bones[bone].constraints.new('IK')
    c.target = tgt
    c.pole_target = pole
    c.chain_count = 2
    c.use_tail = True
    c.iterations = 500
    return c


def add_cr(bone, tgt):
    c = pose.bones[bone].constraints.new('COPY_ROTATION')
    c.target = tgt
    c.target_space = 'WORLD'
    c.owner_space = 'WORLD'
    c.mix_mode = 'REPLACE'
    return c


IKS = {}
for side in ('Left', 'Right'):
    IKS[side + 'Arm'] = (add_ik(side + 'LowerArm', C[side + 'Wrist'], C[side + 'Elbow']), side + 'UpperArm')
    IKS[side + 'Leg'] = (add_ik(side + 'LowerLeg', C[side + 'Ankle'], C[side + 'Knee']), side + 'UpperLeg')
    add_cr(side + 'Foot', C[side + 'FootRot'])
HAND_CR = add_cr('RightHand', C['RightHandRot'])
HAND_CR.influence = 0.0
vl.update()


def twist_err(upper):
    vl.update()
    e = 0
    for n in (upper, upper.replace('Upper', 'Lower')):
        a = pose.bones[n].matrix.to_quaternion().rotation_difference(RQ[n]).angle
        e += min(a, 2 * math.pi - a)
    return e


for key, (con, upper) in IKS.items():
    best = None
    for a in range(-180, 180, 5):
        con.pole_angle = D2R(a)
        e = twist_err(upper)
        if best is None or e < best[1]:
            best = (a, e)
    a0 = best[0]
    for a in [a0 + 0.5 * k for k in range(-10, 11)]:
        con.pole_angle = D2R(a)
        e = twist_err(upper)
        if e < best[1]:
            best = (a, e)
    con.pole_angle = D2R(best[0])
    print("pole angle", key, best)


# ---------------------------------------------------------------- control values
def eq(deg):
    return Euler([D2R(a) for a in deg], 'XYZ').to_quaternion()


def lin(a, b, t):
    return [x + (y - x) * t for x, y in zip(a, b)]


def track(keys, f):
    ks = sorted(keys)
    vals = [list(keys[k]) if isinstance(keys[k], (tuple, list, Vector)) else [keys[k]] for k in ks]
    sc_ = not isinstance(keys[ks[0]], (tuple, list, Vector))
    if f <= ks[0]:
        out = vals[0]
    elif f >= ks[-1]:
        out = vals[-1]
    else:
        i = max(j for j in range(len(ks) - 1) if ks[j] <= f)
        t0, t1 = ks[i], ks[i + 1]
        p0, p1 = vals[i], vals[i + 1]

        def tan(j):
            if j == 0 or j == len(ks) - 1:
                return [0.0] * len(p0)
            return [(b - a) / (ks[j + 1] - ks[j - 1]) for a, b in zip(vals[j - 1], vals[j + 1])]
        m0, m1 = tan(i), tan(i + 1)
        h = t1 - t0
        u = (f - t0) / h
        h00, h10, h01, h11 = 2 * u**3 - 3 * u**2 + 1, u**3 - 2 * u**2 + u, -2 * u**3 + 3 * u**2, u**3 - u**2
        out = [h00 * a + h10 * h * ma + h01 * b + h11 * h * mb for a, b, ma, mb in zip(p0, p1, m0, m1)]
    return out[0] if sc_ else out


def qtrack(keys, f):
    ks = sorted(keys)
    if f <= ks[0]:
        return keys[ks[0]]
    if f >= ks[-1]:
        return keys[ks[-1]]
    i = max(j for j in range(len(ks) - 1) if ks[j] <= f)
    u = (f - ks[i]) / (ks[i + 1] - ks[i])
    u = u * u * (3 - 2 * u)
    return keys[ks[i]].slerp(keys[ks[i + 1]], u)


def head_counter(c, k=0.85):
    tot = [0, 0, 0]
    for n in ('hips_rot', 'spine', 'chest', 'upper'):
        tot = [a + b for a, b in zip(tot, c[n])]
    cnt = [-a * k for a in tot]
    c['neck'] = [x * 0.4 for x in cnt]
    c['head'] = [x * 0.6 for x in cnt]


TWO_PI = 2 * math.pi


def idle_c(f):
    t = f / 60.0
    s1, s2 = math.sin(TWO_PI * t), math.sin(2 * TWO_PI * t)
    br = (1 - math.cos(2 * TWO_PI * t)) / 2  # breath 0..1
    c = {
        'hips_off': [0.014 * s1, 0.0, -0.009 + 0.002 * s2],
        'hips_rot': [0, 1.8 * s1, 2.0 * s1],
        'spine': [1.5, -1.0 * s1, -0.8 * s1],
        'chest': [1.0 - 1.4 * br, -0.6 * s1, -0.6 * s1],
        'upper': [-0.8 * br, 0, 0],
        'lsho': [0, -1.5 * br, 0], 'rsho': [0, 1.5 * br, 0],
        'lw': [0.30 + 0.004 * s1, -0.02, 0.95 + 0.006 * br],
        'rw': [-0.30 + 0.004 * s1, -0.02, 0.95 + 0.006 * br],
        'lp': [0.55, 0.5, 1.2], 'rp': [-0.55, 0.5, 1.2],
        'rh_inf': 0.0, 'rh_q': Quaternion(),
        'lhand': [0, 0, 0], 'rhand': [0, 0, 0],
        'la': list(TAIL['LeftLowerLeg']), 'ra': list(TAIL['RightLowerLeg']), 'lyaw': 0.0,
        'lk': [0.105, -0.6, 0.52],
    }
    head_counter(c)
    return c


I0 = idle_c(0)


def smooth(u):
    u = max(0.0, min(1.0, u))
    return u * u * (3 - 2 * u)


A_L = V(TAIL['LeftLowerLeg'])
STEP_L = A_L + V((0.06, -0.25, 0.0))   # staggered lead foot toward the target (-Y), stance widened


def left_foot(f):
    """planted at rest 0-5, steps out 5-13 (lifted arc), planted forward 13-33, steps back 33-44."""
    if f <= 5:
        return A_L.copy(), 0.0
    if f <= 13:
        u = (f - 5) / 8.0
        p = A_L.lerp(STEP_L, smooth(u))
        p.z += 0.075 * math.sin(math.pi * u)
        return p, 14.0 * smooth(u)
    if f <= 33:
        return STEP_L.copy(), 14.0
    if f <= 44:
        u = (f - 33) / 11.0
        p = STEP_L.lerp(A_L, smooth(u))
        p.z += 0.05 * math.sin(math.pi * u)
        return p, 14.0 * (1 - smooth(u))
    return A_L.copy(), 0.0


def cast_c(f):
    def T(name, keys):
        k = dict(keys)
        k[0] = I0[name]
        k[50] = I0[name]
        return track(k, f)
    c = {}
    # 0-5 settle, 5-13 lead (left) foot steps toward the target while the weight sits back on the right leg,
    # 8-16 coil: torso wound away, throwing hand cocked high behind the head, off-hand aiming;
    # 17-20 hips drive forward over the lead foot, arm whips through, 20 release, 22 overshoot, 26-50 recover.
    # weight transfer: hips drive forward over the planted lead foot (ankle y ~ -0.22) at 18-22
    c['hips_off'] = T('hips_off', {5: [-0.02, 0.015, -0.02], 9: [-0.035, 0.025, -0.045], 13: [-0.03, 0.01, -0.06],
                                   16: [-0.02, -0.0, -0.065], 18: [0.015, -0.1, -0.06], 20: [0.04, -0.18, -0.065],
                                   22: [0.045, -0.2, -0.07], 26: [0.04, -0.18, -0.068], 30: [0.03, -0.15, -0.058],
                                   34: [0.01, -0.07, -0.04], 40: [-0.01, -0.01, -0.02]})
    # [x lean fwd+, y side bend (+ = toward left), z twist (+ = right shoulder forward)]
    # release: ~22 deg forward lean summed over hips/spine/chest, chest turned to the target; overshoot to 26-30
    hr = {5: [-0.5, -1, -5], 9: [-1, -3, -14], 13: [-1.5, -3.5, -18], 16: [-1, -3, -17], 18: [3, -1, 0], 20: [6, 2, 12],
          22: [5, 2.5, 16], 26: [6, 3, 20], 30: [5, 2.5, 17], 34: [3, 1.5, 9], 42: [0.5, 0, 1.5]}
    sp = {5: [-1, -1, -4], 9: [-2.5, -4, -12], 13: [-3.5, -5, -15], 16: [-3, -4.5, -14], 18: [5, -1, 1], 20: [9, 3, 10],
          22: [9, 3.5, 13], 26: [11, 4, 17], 30: [9, 3, 14], 34: [4, 1.5, 6], 42: [1, 0, 1]}
    c['hips_rot'] = T('hips_rot', hr)
    c['spine'] = T('spine', sp)
    c['chest'] = T('chest', {k: [v[0], v[1], v[2] * 0.6] for k, v in sp.items()})
    c['upper'] = T('upper', {k: [v[0] * 0.5, v[1] * 0.4, v[2] * 0.9] for k, v in sp.items()})
    # right clavicle: up and back in the coil, forward in the thrust, rolls down-in during the follow-through
    c['rsho'] = T('rsho', {9: [0, 12, -12], 13: [0, 15, -15], 16: [0, 14, -14], 18: [0, 6, 2], 20: [0, 0, 14], 22: [0, -3, 18],
                           26: [0, -8, 18], 30: [0, -6, 14], 36: [0, -2, 5]})
    c['lsho'] = T('lsho', {9: [0, 0, -8], 13: [0, 0, -9], 18: [0, 2, -6], 20: [0, 3, -10], 22: [0, 3, -12], 26: [0, 2, -10],
                           34: [0, 0, -3]})
    # right wrist (IK target): cocked high behind the head at 10-16, punched out at chest height at 20,
    # overshoots and sweeps down and across the body (to the left hip) 22-30, then settles to idle
    c['rw'] = T('rw', {5: [-0.32, 0.08, 1.08], 9: [-0.24, 0.3, 1.5], 12: [-0.17, 0.42, 1.62], 16: [-0.16, 0.45, 1.64],
                       18: [-0.2, 0.0, 1.58], 20: [-0.1, -0.95, 1.4], 22: [-0.04, -0.82, 1.24], 24: [0.03, -0.62, 1.12],
                       26: [0.08, -0.5, 1.04], 30: [0.1, -0.42, 0.98], 36: [-0.08, -0.3, 0.98], 43: [-0.27, -0.08, 0.96]})
    c['rp'] = T('rp', {5: [-0.6, 0.5, 1.1], 9: [-0.7, 0.25, 1.5], 12: [-0.75, 0.1, 1.6], 16: [-0.75, 0.1, 1.6],
                       18: [-0.65, 0.1, 1.45], 20: [-0.5, -0.2, 0.85], 24: [-0.6, -0.2, 1.0], 26: [-0.65, -0.1, 1.05],
                       30: [-0.65, 0.0, 1.05], 36: [-0.6, 0.3, 1.1], 42: [-0.6, 0.45, 1.15]})
    # left hand: aim guide at the target in the coil, then pulled back past the hip to counterbalance the throw
    c['lw'] = T('lw', {5: [0.24, -0.2, 1.08], 10: [0.08, -0.56, 1.36], 15: [0.06, -0.6, 1.38], 18: [0.2, -0.3, 1.22],
                       20: [0.32, 0.12, 1.04], 22: [0.34, 0.2, 1.0], 26: [0.33, 0.2, 0.98], 30: [0.32, 0.14, 0.97],
                       36: [0.31, 0.04, 0.96], 43: [0.3, -0.02, 0.95]})
    c['lp'] = T('lp', {5: [0.55, 0.2, 1.0], 10: [0.5, -0.25, 0.9], 15: [0.5, -0.25, 0.9], 20: [0.6, 0.5, 1.25], 26: [0.6, 0.5, 1.25],
                       34: [0.55, 0.5, 1.2], 42: [0.55, 0.5, 1.2]})
    c['lhand'] = I0['lhand']
    c['rhand'] = I0['rhand']
    # hand orientation driven 6-23, then released to follow the forearm through the sweep
    c['rh_inf'] = T('rh_inf', {6: 1.0, 23: 1.0, 29: 0.0})
    # cradling the ball (palm up, fingers back) -> open palm pushed at the target at release:
    # fingers up, palm facing -Y (bone -Z = palm) -> wrist relaxes forward-down into the sweep
    wind = quat_from_axes((0.05, 0.8, 0.6), (0, 0.6, -0.8))
    rel = quat_from_axes((0.0, -0.3, 1.0), (0.0, 1.0, 0.3))
    rel2 = quat_from_axes((0.3, -0.85, -0.4), (0.3, 0.4, 0.8))
    c['rh_q'] = qtrack({0: wind, 6: wind, 16: wind, 19: rel, 21: rel, 25: rel2, 50: rel2}, f)
    la, yaw = left_foot(f)
    c['la'] = list(la)
    c['lyaw'] = yaw
    c['ra'] = list(TAIL['RightLowerLeg'])
    c['lk'] = [0.105, -0.6, 0.52]
    head_counter(c, 0.9)
    return c


# ---------------------------------------------------------------- sample
FK_MAP = {'Spine': 'spine', 'Chest': 'chest', 'UpperChest': 'upper', 'Neck': 'neck', 'Head': 'head',
          'LeftShoulder': 'lsho', 'RightShoulder': 'rsho', 'LeftHand': 'lhand', 'RightHand': 'rhand'}


def apply(c):
    for pb in pose.bones:
        pb.matrix_basis = Matrix.Identity(4)
    hq = eq(c['hips_rot'])
    M = Matrix.Translation(HEADP['Hips'] + V(c['hips_off'])) @ (hq @ RQ['Hips']).to_matrix().to_4x4()
    pose.bones['Hips'].matrix_basis = REST['Hips'].inverted() @ M
    for bn, key in FK_MAP.items():
        Q = eq(c[key])
        pose.bones[bn].rotation_quaternion = RQ[bn].inverted() @ Q @ RQ[bn]
    C['LeftWrist'].location = c['lw']
    C['RightWrist'].location = c['rw']
    C['LeftElbow'].location = c['lp']
    C['RightElbow'].location = c['rp']
    C['RightHandRot'].rotation_quaternion = c['rh_q']
    C['LeftAnkle'].location = c['la']
    C['RightAnkle'].location = c['ra']
    C['LeftKnee'].location = c['lk']
    C['LeftFootRot'].rotation_quaternion = Quaternion((0, 0, 1), D2R(c['lyaw'])) @ RQ['LeftFoot']
    HAND_CR.influence = max(0.0, min(1.0, c['rh_inf']))
    vl.update()
    return {pb.name: pb.matrix.copy() for pb in pose.bones}


def sample(fn, f0, f1):
    return {f: apply(fn(f)) for f in range(f0, f1 + 1)}


REC = {'Idle': (sample(idle_c, 0, 60), 0, 60), 'Cast': (sample(cast_c, 0, 50), 0, 50)}

# diagnostics: wrist reach, foot planting
fr = REC['Cast'][0]
for f in (11, 14, 17, 19, 20, 22, 26):
    M_ = fr[f]
    ua_ = (M_['RightLowerArm'].translation - M_['RightUpperArm'].translation).normalized()
    la_ = (M_['RightHand'].translation - M_['RightLowerArm'].translation).normalized()
    print("cast f", f, "R elbow bend deg", round(math.degrees(ua_.angle(la_)), 1), "R hand", tuple(round(x, 3) for x in M_['RightHand'].translation))
for f in (15, 20, 22):
    print("cast f", f, "R hand head", tuple(round(x, 3) for x in fr[f]['RightHand'].translation),
          "target", [round(x, 3) for x in cast_c(f)['rw']])
foot_drift = max((fr[f]['RightFoot'].translation - HEADP['RightFoot']).length for f in fr)
lplant = [fr[f]['LeftFoot'].translation.copy() for f in range(13, 34)]
lead_drift = max((p - lplant[0]).length for p in lplant)
lead_step = (lplant[0] - HEADP['LeftFoot'])
print("max right (back) foot drift", foot_drift, "lead foot drift while planted", lead_drift, "step", tuple(round(x, 3) for x in lead_step))
_shin = (TAIL['LeftLowerLeg'] - HEADP['LeftLowerLeg']).length
ik_err = max((fr[f]['LeftLowerLeg'] @ V((0, _shin, 0)) - left_foot(f)[0]).length for f in fr)
print("left leg IK reach error", ik_err)

# ---------------------------------------------------------------- remove rig, bake FK keys
for pb in pose.bones:
    for c in list(pb.constraints):
        pb.constraints.remove(c)
for o in list(C.values()):
    bpy.data.objects.remove(o)
vl.update()

ORDER = [b.name for b in arm.data.bones]  # parents first
ad = arm.animation_data_create()
ACTIONS = {}
for name, (rec, f0, f1) in REC.items():
    act = bpy.data.actions.new(name)
    act.use_fake_user = True
    ad.action = act
    prevq = {}
    for f in range(f0, f1 + 1):
        Mf = rec[f]
        for bn in ORDER:
            pb = pose.bones[bn]
            if pb.parent:
                pn = pb.parent.name
                basis = REST[bn].inverted() @ REST[pn] @ Mf[pn].inverted() @ Mf[bn]
            else:
                basis = REST[bn].inverted() @ Mf[bn]
            loc, rot, _ = basis.decompose()
            if bn in prevq:
                rot.make_compatible(prevq[bn])
            prevq[bn] = rot
            pb.location = loc
            pb.rotation_quaternion = rot
            pb.keyframe_insert('location', frame=f, group=bn)
            pb.keyframe_insert('rotation_quaternion', frame=f, group=bn)
    act.use_frame_range = True
    act.frame_start = f0
    act.frame_end = f1
    if name == 'Cast':
        act['release_frame'] = 20
    ACTIONS[name] = act
    print("action", name, act.frame_range[:], "slots", [s.identifier for s in act.slots])

ad.action = ACTIONS['Idle']
if ad.action_slot is None and ACTIONS['Idle'].slots:
    ad.action_slot = ACTIONS['Idle'].slots[0]
sc.frame_start, sc.frame_end = 0, 60
sc.frame_set(0)

# ---------------------------------------------------------------- export
for o in sc.objects:
    o.select_set(False)
EXPORT_OBJS = [arm, body, sword_r, sword_l, med, sock]
for o in EXPORT_OBJS:
    o.select_set(True)
vl.objects.active = arm
props = set(bpy.ops.export_scene.fbx.get_rna_type().properties.keys())
kw = dict(filepath=ROOT + "/export/Caster.fbx", use_selection=True, object_types={'ARMATURE', 'MESH', 'EMPTY'},
          apply_scale_options='FBX_SCALE_UNITS', axis_forward='-Z', axis_up='Y', use_armature_deform_only=True,
          add_leaf_bones=False, primary_bone_axis='Y', secondary_bone_axis='X', armature_nodetype='NULL',
          bake_anim=True, bake_anim_use_all_actions=True, bake_anim_use_nla_strips=False,
          bake_anim_simplify_factor=0.0, mesh_smooth_type='FACE')
missing = [k for k in kw if k not in props]
assert not missing, missing
bpy.ops.export_scene.fbx(**kw)
print("FBX exported")

# ---------------------------------------------------------------- report
import bmesh as _bm
ad.action = None
for pb in pose.bones:
    pb.matrix_basis = Matrix.Identity(4)
vl.update()
rep = {'blender': list(bpy.app.version), 'objects': {}, 'tris_total': 0}
mins, maxs = V((1e9,) * 3), V((-1e9,) * 3)
for o in (body, sword_r, sword_l, med):
    me = o.data
    tris = sum(p.loop_total - 2 for p in me.polygons)
    b2 = _bm.new()
    b2.from_mesh(me)
    nm_e = sum(1 for e in b2.edges if not e.is_manifold)
    b2.free()
    for v in me.vertices:
        w = o.matrix_world @ v.co
        mins = V(map(min, mins, w))
        maxs = V(map(max, maxs, w))
    ent = {'tris': tris, 'verts': len(me.vertices), 'non_manifold_edges': nm_e,
           'materials': [m.name for m in me.materials if m]}
    if o == body:
        cnts = [sum(1 for g in v.groups if g.weight > 1e-5) for v in me.vertices]
        ent['max_weights_per_vertex'] = max(cnts)
        ent['unweighted_verts'] = sum(1 for c_ in cnts if c_ == 0)
        ent['vertex_groups'] = len(o.vertex_groups)
    else:
        ent['parent_bone'] = o.parent_bone if o.parent_type == 'BONE' else None
        if o.vertex_groups:
            ent['skinned_to'] = [g.name for g in o.vertex_groups]
    rep['objects'][o.name] = ent
    rep['tris_total'] += tris
rep['dims_m'] = [round(x, 4) for x in (maxs - mins)]
rep['bbox_min'] = [round(x, 4) for x in mins]
rep['bbox_max'] = [round(x, 4) for x in maxs]
rep['bones'] = [b.name for b in arm.data.bones]
rep['bone_parents'] = {b.name: (b.parent.name if b.parent else None) for b in arm.data.bones}
rep['actions'] = {a.name: {'frame_range': list(a.frame_range), 'fps': sc.render.fps,
                           **({'release_frame': a['release_frame']} if 'release_frame' in a else {})} for a in bpy.data.actions}
rep['fireball_socket'] = {'parent_bone': sock.parent_bone, 'world_pos_rest': [round(x, 4) for x in sock.matrix_world.translation]}
rep['cast_back_foot_max_drift_m'] = round(foot_drift, 5)
rep['cast_lead_foot_drift_while_planted_m'] = round(lead_drift, 5)
rep['cast_lead_step_m'] = [round(x, 3) for x in lead_step]
rep['cast_left_leg_ik_reach_err_m'] = round(ik_err, 4)
# bone fit: centroid of mesh cross-section at each limb/spine joint vs bone head
fit = {}
mw = body.matrix_world
vs = [mw @ v.co for v in body.data.vertices]
for b in arm.data.bones:
    if b.name in ('Hips', 'Head') or 'Toes' in b.name or 'Foot' in b.name:
        continue
    h, d = b.head_local, (b.tail_local - b.head_local).normalized()
    rad = 0.09 if ('Arm' in b.name or 'Leg' in b.name) else 0.2
    sl = [p for p in vs if abs((p - h).dot(d)) < 0.012 and ((p - h) - d * (p - h).dot(d)).length < rad]
    if sl:
        cen = sum(sl, V()) / len(sl)
        fit[b.name] = round((cen - h).length, 4)
rep['joint_fit_centroid_offset_m'] = fit
rep['fbx'] = ROOT + "/export/Caster.fbx"
with open(ROOT + "/_work/report.json", 'w') as fh:
    json.dump(rep, fh, indent=1)
print(json.dumps({k: rep[k] for k in ('tris_total', 'dims_m', 'joint_fit_centroid_offset_m')}))
ad.action = ACTIONS['Idle']
sc.frame_set(0)
bpy.ops.wm.save_as_mainfile(filepath=ROOT + "/Caster.blend")
print("SAVED")
