import argparse
import json
import os
import re
import sys


def parse_args():
    raw = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--addon-parent", required=True)
    parser.add_argument("--report", required=True)
    parser.add_argument("--workspace")
    parser.add_argument("--animation-name")
    return parser.parse_args(raw)


def action_fcurves(action, slot=None):
    if hasattr(action, "layers"):
        curves = []
        for layer in action.layers:
            for strip in layer.strips:
                if not hasattr(strip, "channelbags"):
                    continue
                bags = (
                    [strip.channelbag(slot)] if slot is not None else strip.channelbags
                )
                for bag in bags:
                    if bag is not None:
                        curves.extend(bag.fcurves)
        return curves
    return list(action.fcurves)


def main():
    args = parse_args()
    import bpy

    addon_parent = os.path.abspath(args.addon_parent)
    sys.path.insert(0, addon_parent)
    import endfield_character_workspace as addon

    addon.register()
    workspace_validation = None
    try:
        registered = {
            "scene_property": hasattr(bpy.types.Scene, "endfield_workspace"),
            "load_workspace_operator": hasattr(bpy.ops.endfield, "load_character_workspace"),
            "browse_workspace_operator": hasattr(bpy.ops.endfield, "browse_character_workspace"),
            "reopen_recent_operator": hasattr(bpy.ops.endfield, "reopen_recent_workspace"),
            "open_model_operator": hasattr(bpy.ops.endfield, "open_materialized_model"),
            "open_target_operator": hasattr(bpy.ops.endfield, "open_animation_target"),
            "load_animation_operator": hasattr(bpy.ops.endfield, "load_selected_animation"),
        }
        if args.workspace:
            from endfield_character_workspace.workspace import load_workspace

            workspace_path = os.path.abspath(args.workspace)
            workspace = load_workspace(workspace_path)
            state = bpy.context.scene.endfield_workspace
            state.workspace_path = workspace_path
            if bpy.ops.endfield.load_character_workspace() != {"FINISHED"}:
                raise RuntimeError("Load Workspace operator did not finish")
            if not args.animation_name:
                raise RuntimeError("--animation-name is required with --workspace")
            selected = [
                index
                for index, record in enumerate(workspace.animations)
                if record.name == args.animation_name
            ]
            if len(selected) != 1:
                raise RuntimeError(
                    f"Animation name is not unique in workspace: {args.animation_name}"
                )
            state.selected_animation = str(selected[0])
            if bpy.ops.endfield.open_animation_target() != {"FINISHED"}:
                raise RuntimeError("Open Animation Target operator did not finish")
            state = bpy.context.scene.endfield_workspace
            if bpy.ops.endfield.load_selected_animation() != {"FINISHED"}:
                raise RuntimeError("Load Selected Animation operator did not finish")
            armatures = [obj for obj in bpy.context.scene.objects if obj.type == "ARMATURE"]
            actions = [action for action in bpy.data.actions if action.users]
            active_action = armatures[0].animation_data.action if armatures else None
            active_slot = (
                armatures[0].animation_data.action_slot
                if armatures and hasattr(armatures[0].animation_data, "action_slot")
                else None
            )
            curves = action_fcurves(active_action, active_slot) if active_action else []
            animated_bones = {
                match.group(1)
                for curve in curves
                for match in [re.match(r'^pose\.bones\["(.+)"\]\.', curve.data_path)]
                if match
            }
            human_bones = set()
            if workspace.avatar_retarget:
                with open(workspace.avatar_retarget, encoding="utf-8") as stream:
                    avatar_sidecar = json.load(stream)
                description = (
                    avatar_sidecar.get("avatar", {}).get("m_HumanDescription") or {}
                )
                human_bones = {
                    str(item.get("m_BoneName"))
                    for item in description.get("m_Human") or []
                    if item.get("m_BoneName")
                }
            marker_bones = {
                "twist": sorted(
                    name for name in animated_bones if "twist" in name.casefold()
                ),
                "face": sorted(
                    name for name in animated_bones
                    if any(marker in name.casefold() for marker in (
                        "eye", "jaw", "brow", "face_", "head_lookat",
                    ))
                ),
                "ik": sorted(
                    name for name in animated_bones
                    if name.casefold().startswith("ik_") or "ik_root" in name.casefold()
                ),
                "secondary": sorted(
                    name for name in animated_bones
                    if any(marker in name.casefold() for marker in (
                        "hair", "tail", "cloth", "skirt", "dress",
                    ))
                ),
            }
            status = state.status
            humanoid_baked = "HumanBones" in status
            humanoid_complete = (
                not humanoid_baked
                or len(animated_bones & human_bones) == workspace.avatar_human_bone_count
            )
            selected_record = workspace.animations[selected[0]]
            workspace_validation = {
                "success": bool(armatures and actions and curves and humanoid_complete),
                "workspace": workspace_path,
                "animation_name": args.animation_name,
                "target_id": selected_record.target_id,
                "support_state": selected_record.support_state,
                "unresolved_features": list(selected_record.unresolved_features),
                "armature_count": len(armatures),
                "action_count": len(actions),
                "action_fcurve_count": len(curves),
                "animated_pose_bone_count": len(animated_bones),
                "avatar_human_bone_count": workspace.avatar_human_bone_count,
                "animated_human_bone_count": len(animated_bones & human_bones),
                "animated_marker_bone_counts": {
                    name: len(bones) for name, bones in marker_bones.items()
                },
                "animated_marker_bones": marker_bones,
                "humanoid_avatar_baked": humanoid_baked,
                "humanoid_avatar_complete": humanoid_complete,
                "frame_start": bpy.context.scene.frame_start,
                "frame_end": bpy.context.scene.frame_end,
                "status": status,
            }
            if not workspace_validation["success"]:
                raise RuntimeError("Workspace loaded but no armature/action was produced")
    finally:
        addon.unregister()
    report = {
        "schema": "endfield-blender-workspace-addon-validation-v2",
        "blender_version": bpy.app.version_string,
        "addon_parent": addon_parent,
        "registered": registered,
        "workspace_validation": workspace_validation,
        "unregistered_scene_property": not hasattr(bpy.types.Scene, "endfield_workspace"),
    }
    report_path = os.path.abspath(args.report)
    os.makedirs(os.path.dirname(report_path), exist_ok=True)
    with open(report_path, "w", encoding="utf-8", newline="\n") as stream:
        json.dump(report, stream, ensure_ascii=True, indent=2)
    if not all(registered.values()) or not report["unregistered_scene_property"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
