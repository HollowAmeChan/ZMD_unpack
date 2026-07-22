import argparse
import json
import os
import sys


def parse_args():
    raw = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--importer-root", required=True)
    parser.add_argument("--fbx", required=True)
    parser.add_argument("--animation", required=True)
    parser.add_argument("--report", required=True)
    parser.add_argument("--blend-output", required=True)
    parser.add_argument("--materials-report")
    return parser.parse_args(raw)


def import_fbx(bpy, path):
    if hasattr(bpy.ops.wm, "fbx_import"):
        return bpy.ops.wm.fbx_import(filepath=path)
    return bpy.ops.import_scene.fbx(filepath=path)


def main():
    args = parse_args()
    import bpy
    importer_root = os.path.abspath(args.importer_root)
    sys.path.insert(0, os.path.dirname(importer_root))
    from RuriRipperImporter import animation_builder, prefab_importer
    material_integration = None

    fbx_path = os.path.abspath(args.fbx)
    animation_path = os.path.abspath(args.animation)
    import_fbx(bpy, fbx_path)
    if args.materials_report:
        validator_root = os.path.abspath(
            os.path.join(os.path.dirname(__file__), "..", "BlenderModelValidator")
        )
        sys.path.insert(0, validator_root)
        from validate_endfield_model import integrate_materials

        material_integration = integrate_materials(bpy, args.materials_report)
    armatures = [obj for obj in bpy.context.scene.objects if obj.type == "ARMATURE"]
    if not armatures:
        raise RuntimeError("FBX import produced no armature")
    armature = max(armatures, key=lambda obj: len(obj.data.bones))
    bpy.context.view_layer.objects.active = armature
    armature.select_set(True)

    maps = prefab_importer._maps_from_armature(armature)
    clip = prefab_importer._load_clip_fast(animation_path)
    if clip is None:
        raise RuntimeError("RuriRipperImporter fast path did not parse the animation")
    initial_match_ratio, transform_path_count = prefab_importer.clip_path_match_ratio(
        clip, maps["path_to_bone"]
    )
    reanchored_root = False
    if initial_match_ratio < 0.95:
        anchored_paths = {}
        for bone in armature.data.bones:
            names = []
            cursor = bone
            while cursor is not None:
                names.append(cursor.name)
                cursor = cursor.parent
            path = "Root/" + "/".join(reversed(names))
            anchored_paths[path] = bone.name
            node = maps["nodes"].get(bone.name)
            if node is not None:
                node.path = path
        maps["path_to_bone"] = anchored_paths
        reanchored_root = True
    match_ratio, transform_path_count = prefab_importer.clip_path_match_ratio(
        clip, maps["path_to_bone"]
    )
    clip_paths = sorted({
        channel.path
        for channels in clip.transform_channel_lists()
        for channel in channels
        if channel.path
    })
    missing_clip_paths = [path for path in clip_paths if path not in maps["path_to_bone"]]
    action, slot, frame_count = animation_builder.build_action(clip, armature, maps)
    prefab_importer._assign_first_action(armature, action, slot)

    bpy.context.scene.frame_set(0)
    bpy.context.view_layer.update()
    frame_zero = {bone.name: bone.matrix_basis.copy() for bone in armature.pose.bones}
    mid_frame = int(round(clip.max_time() * clip.sample_rate * 0.5))
    bpy.context.scene.frame_set(mid_frame)
    bpy.context.view_layer.update()
    changed_bones = [
        bone.name
        for bone in armature.pose.bones
        if any(abs(bone.matrix_basis[row][column] - frame_zero[bone.name][row][column]) > 1e-6
               for row in range(4) for column in range(4))
    ]
    actions = list(bpy.data.actions)
    action = armature.animation_data.action if armature.animation_data else None
    blend_output = os.path.abspath(args.blend_output)
    os.makedirs(os.path.dirname(blend_output), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=blend_output)

    report = {
        "schema": "endfield-blender-retarget-validation-v1",
        "blender_version": bpy.app.version_string,
        "importer_root": importer_root,
        "fbx": fbx_path,
        "animation": animation_path,
        "armature": armature.name,
        "armature_bone_count": len(armature.data.bones),
        "mapped_path_count": len(maps["path_to_bone"]),
        "mapped_paths_sample": sorted(maps["path_to_bone"])[:40],
        "transform_path_count": transform_path_count,
        "unique_transform_path_count": len(clip_paths),
        "missing_unique_transform_path_count": len(missing_clip_paths),
        "missing_transform_paths": missing_clip_paths,
        "clip_paths_sample": clip_paths[:40],
        "initial_transform_path_match_ratio": initial_match_ratio,
        "transform_path_match_ratio": match_ratio,
        "reanchored_root_prefix": reanchored_root,
        "import_actions": 1,
        "import_warnings": [],
        "action_count": len(actions),
        "active_action": action.name if action else None,
        "action_frame_count": frame_count,
        "mid_frame": mid_frame,
        "changed_pose_bone_count": len(changed_bones),
        "changed_pose_bones_sample": changed_bones[:40],
        "blend_output": blend_output,
        "avatar_retargeter_present": False,
        "shape_key_targeting_tested": False,
        "material_integration": material_integration,
    }
    report_path = os.path.abspath(args.report)
    os.makedirs(os.path.dirname(report_path), exist_ok=True)
    with open(report_path, "w", encoding="utf-8", newline="\n") as stream:
        json.dump(report, stream, ensure_ascii=True, indent=2)
    if match_ratio < 0.90 or not action or not changed_bones:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
