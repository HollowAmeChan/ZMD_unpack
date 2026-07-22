import argparse
import json
import math
import os
import sys


def parse_args():
    raw = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--importer-root", required=True)
    parser.add_argument("--fbx", required=True)
    parser.add_argument("--animation-root", required=True)
    parser.add_argument("--report", required=True)
    parser.add_argument("--export-report")
    parser.add_argument("--materials-report")
    return parser.parse_args(raw)


def import_fbx(bpy, path):
    if hasattr(bpy.ops.wm, "fbx_import"):
        return bpy.ops.wm.fbx_import(filepath=path)
    return bpy.ops.import_scene.fbx(filepath=path)


def anchored_maps(armature, prefab_importer):
    maps = prefab_importer._maps_from_armature(armature)
    paths = {}
    for bone in armature.data.bones:
        names = []
        cursor = bone
        while cursor is not None:
            names.append(cursor.name)
            cursor = cursor.parent
        path = "Root/" + "/".join(reversed(names))
        paths[path] = bone.name
        node = maps["nodes"].get(bone.name)
        if node is not None:
            node.path = path
    maps["path_to_bone"] = paths
    return maps


def finite_value_count(channels, np):
    nonfinite = 0
    for channel in channels:
        for values in (
            channel.times,
            channel.values,
            channel.in_slopes,
            channel.out_slopes,
        ):
            nonfinite += int(values.size - np.count_nonzero(np.isfinite(values)))
    return nonfinite


def main():
    args = parse_args()
    import bpy
    import numpy as np

    validator_root = os.path.abspath(os.path.dirname(__file__))
    sys.path.insert(0, validator_root)
    from action_library_common import classify_clip, collect_animation_requests

    importer_root = os.path.abspath(args.importer_root)
    sys.path.insert(0, os.path.dirname(importer_root))
    from RuriRipperImporter import prefab_importer

    fbx_path = os.path.abspath(args.fbx)
    animation_root = os.path.abspath(args.animation_root)
    import_fbx(bpy, fbx_path)

    material_integration = None
    if args.materials_report:
        model_validator_root = os.path.abspath(
            os.path.join(validator_root, "..", "BlenderModelValidator")
        )
        sys.path.insert(0, model_validator_root)
        from validate_endfield_model import integrate_materials

        material_integration = integrate_materials(bpy, args.materials_report)

    armatures = [obj for obj in bpy.context.scene.objects if obj.type == "ARMATURE"]
    if not armatures:
        raise RuntimeError("FBX import produced no armature")
    armature = max(armatures, key=lambda obj: len(obj.data.bones))
    maps = anchored_maps(armature, prefab_importer)
    suffix_table = prefab_importer.build_suffix_crc_table(maps["path_to_bone"])
    requests = collect_animation_requests(animation_root, args.export_report)
    if not requests:
        raise RuntimeError(f"No .anim files found under {animation_root}")

    records = []
    failures = []
    for index, request in enumerate(requests, 1):
        source = request["source"]
        try:
            clip = prefab_importer._load_clip_fast(source)
            if clip is None:
                raise ValueError("RuriRipperImporter fast path did not parse the clip")
            groups = {
                "rotation": clip.rotations,
                "position": clip.positions,
                "scale": clip.scales,
                "euler": clip.eulers,
                "float": clip.floats,
            }
            transform_channels = [
                channel
                for kind in ("rotation", "position", "scale", "euler")
                for channel in groups[kind]
            ]
            channels = transform_channels + list(groups["float"])
            match_ratio, match_channel_count = prefab_importer.clip_path_match_ratio(
                clip, maps["path_to_bone"]
            )
            unique_paths = sorted({channel.path for channel in transform_channels if channel.path})
            missing_paths = [
                path
                for path in unique_paths
                if path not in maps["path_to_bone"]
                and prefab_importer._entry_crc(path) not in suffix_table
            ]
            name_matches = (
                request["expected_name"] is None
                or clip.name == request["expected_name"]
            )
            nonfinite = finite_value_count(channels, np)
            unknown_paths = sum(
                1
                for channel in channels
                if any(part.startswith("path_") for part in (channel.path or "").split("/"))
            )
            sample_rate = clip.sample_rate or 60.0
            frame_count = max(1, int(round(clip.max_time() * sample_rate)) + 1)
            records.append(
                {
                    **request,
                    "name": clip.name,
                    "name_matches_export": name_matches,
                    "bytes": os.path.getsize(source),
                    "sample_rate": clip.sample_rate,
                    "start_time": clip.start_time,
                    "stop_time": clip.stop_time,
                    "frame_count": frame_count,
                    "channel_count": len(channels),
                    "key_count": sum(len(channel.times) for channel in channels),
                    "rotation_channels": len(groups["rotation"]),
                    "position_channels": len(groups["position"]),
                    "scale_channels": len(groups["scale"]),
                    "euler_channels": len(groups["euler"]),
                    "float_channels": len(groups["float"]),
                    "transform_channel_count": len(transform_channels),
                    "transform_match_channel_count": match_channel_count,
                    "transform_path_match_ratio": match_ratio,
                    "unique_transform_path_count": len(unique_paths),
                    "missing_unique_transform_path_count": len(missing_paths),
                    "missing_transform_paths_sample": missing_paths[:40],
                    "unknown_path_count": unknown_paths,
                    "nonfinite_value_count": nonfinite,
                    "classification": classify_clip(
                        len(transform_channels), len(groups["float"]), match_ratio
                    ),
                }
            )
        except Exception as error:
            failures.append({**request, "error": repr(error)})
        if index % 25 == 0 or index == len(requests):
            print(f"Audited Endfield animation compatibility: {index}/{len(requests)}")

    classifications = {}
    for record in records:
        key = record["classification"]
        classifications[key] = classifications.get(key, 0) + 1
    material_slot_count = sum(
        len(obj.material_slots)
        for obj in bpy.context.scene.objects
        if obj.type == "MESH"
    )
    unassigned_material_slot_count = sum(
        sum(slot.material is None for slot in obj.material_slots)
        for obj in bpy.context.scene.objects
        if obj.type == "MESH"
    )
    report = {
        "schema": "endfield-blender-animation-compatibility-v1",
        "blender_version": bpy.app.version_string,
        "importer_root": importer_root,
        "fbx": fbx_path,
        "animation_root": animation_root,
        "export_report": os.path.abspath(args.export_report) if args.export_report else None,
        "armature": armature.name,
        "armature_bone_count": len(armature.data.bones),
        "mapped_path_count": len(maps["path_to_bone"]),
        "requested_clip_count": len(requests),
        "audited_clip_count": len(records),
        "failed_clip_count": len(failures),
        "classification_counts": classifications,
        "total_source_bytes": sum(record["bytes"] for record in records),
        "total_channels": sum(record["channel_count"] for record in records),
        "total_keys": sum(record["key_count"] for record in records),
        "unknown_path_count": sum(record["unknown_path_count"] for record in records),
        "nonfinite_value_count": sum(record["nonfinite_value_count"] for record in records),
        "name_mismatch_count": sum(not record["name_matches_export"] for record in records),
        "material_slot_count": material_slot_count,
        "unassigned_material_slot_count": unassigned_material_slot_count,
        "material_integration": material_integration,
        "clips": records,
        "failures": failures,
    }
    report_path = os.path.abspath(args.report)
    os.makedirs(os.path.dirname(report_path), exist_ok=True)
    with open(report_path, "w", encoding="utf-8", newline="\n") as stream:
        json.dump(report, stream, ensure_ascii=True, indent=2)

    material_failed = material_integration is not None and (
        material_integration["missing_file_count"] != 0
        or material_integration["configured_material_count"] != len(bpy.data.materials)
        or material_slot_count <= 0
        or unassigned_material_slot_count != 0
    )
    if (
        failures
        or report["unknown_path_count"]
        or report["nonfinite_value_count"]
        or report["name_mismatch_count"]
        or material_failed
        or not math.isfinite(sum(record["transform_path_match_ratio"] for record in records))
    ):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
