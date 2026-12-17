import bpy, json, os
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.fbx(filepath=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "export", "Caster.fbx"))
out = {'objects': [(o.name, o.type, o.parent.name if o.parent else None, o.parent_bone) for o in bpy.data.objects],
       'actions': [(a.name, list(a.frame_range)) for a in bpy.data.actions]}
arm = next(o for o in bpy.data.objects if o.type == 'ARMATURE')
out['bones'] = len(arm.data.bones)
out['dims'] = [round(x, 3) for x in max((o for o in bpy.data.objects if o.type == 'MESH'), key=lambda o: len(o.data.vertices)).dimensions]
print("FBXCHECK", json.dumps(out))
