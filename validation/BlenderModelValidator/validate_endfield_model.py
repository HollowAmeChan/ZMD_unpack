import argparse
import json
import math
import os
import sys


def parse_args():
    raw = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--fbx", required=True)
    parser.add_argument("--report", required=True)
    parser.add_argument("--blend-output", required=True)
    return parser.parse_args(raw)


def import_fbx(bpy, path):
    if hasattr(bpy.ops.wm, "fbx_import"):
        return bpy.ops.wm.fbx_import(filepath=path)
    return bpy.ops.import_scene.fbx(filepath=path)


def main():
    args = parse_args()
    import bpy

    fbx_path = os.path.abspath(args.fbx)
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    for block in (bpy.data.meshes, bpy.data.materials, bpy.data.images, bpy.data.armatures):
        for item in list(block):
            if item.users == 0:
                block.remove(item)
    import_fbx(bpy, fbx_path)
    meshes = sorted(
        (obj for obj in bpy.context.scene.objects if obj.type == "MESH"),
        key=lambda obj: obj.name.casefold(),
    )
    armatures = sorted(
        (obj for obj in bpy.context.scene.objects if obj.type == "ARMATURE"),
        key=lambda obj: obj.name.casefold(),
    )
    if not meshes:
        raise RuntimeError("FBX import produced no meshes")
    if not armatures:
        raise RuntimeError("FBX import produced no armature")

    bounds = [coordinate for obj in meshes for corner in obj.bound_box for coordinate in corner]
    if not all(math.isfinite(value) for value in bounds):
        raise RuntimeError("FBX import produced non-finite mesh bounds")
    mesh_reports = []
    for obj in meshes:
        shape_keys = obj.data.shape_keys.key_blocks if obj.data.shape_keys else []
        mesh_reports.append(
            {
                "object": obj.name,
                "mesh": obj.data.name,
                "vertices": len(obj.data.vertices),
                "edges": len(obj.data.edges),
                "polygons": len(obj.data.polygons),
                "uv_layers": [layer.name for layer in obj.data.uv_layers],
                "material_slots": [slot.name for slot in obj.material_slots],
                "shape_keys": [key.name for key in shape_keys],
                "armature_modifiers": [
                    modifier.object.name if modifier.object else None
                    for modifier in obj.modifiers
                    if modifier.type == "ARMATURE"
                ],
            }
        )

    blend_output = os.path.abspath(args.blend_output)
    os.makedirs(os.path.dirname(blend_output), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=blend_output)
    images = list(bpy.data.images)
    file_images = [image for image in images if image.source == "FILE"]
    report = {
        "schema": "endfield-blender-model-validation-v1",
        "blender_version": bpy.app.version_string,
        "fbx": fbx_path,
        "fbx_bytes": os.path.getsize(fbx_path),
        "blend_output": blend_output,
        "mesh_object_count": len(meshes),
        "vertex_count": sum(len(obj.data.vertices) for obj in meshes),
        "polygon_count": sum(len(obj.data.polygons) for obj in meshes),
        "uv_layer_count": sum(len(obj.data.uv_layers) for obj in meshes),
        "armature_count": len(armatures),
        "armatures": [
            {"name": obj.name, "bone_count": len(obj.data.bones)} for obj in armatures
        ],
        "shape_key_count": sum(
            max(0, len(obj.data.shape_keys.key_blocks) - 1)
            if obj.data.shape_keys else 0
            for obj in meshes
        ),
        "material_count": len(bpy.data.materials),
        "image_datablock_count": len(images),
        "file_image_count": len(file_images),
        "images": [
            {"name": image.name, "source": image.source, "filepath": image.filepath}
            for image in images
        ],
        "bounds_finite": True,
        "bounds_min": min(bounds),
        "bounds_max": max(bounds),
        "meshes": mesh_reports,
    }
    report_path = os.path.abspath(args.report)
    os.makedirs(os.path.dirname(report_path), exist_ok=True)
    with open(report_path, "w", encoding="utf-8", newline="\n") as stream:
        json.dump(report, stream, ensure_ascii=True, indent=2)
    if report["vertex_count"] <= 0 or not any(item["bone_count"] > 0 for item in report["armatures"]):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
