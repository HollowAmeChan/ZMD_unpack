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
    parser.add_argument("--materials-report")
    return parser.parse_args(raw)


def import_fbx(bpy, path):
    if hasattr(bpy.ops.wm, "fbx_import"):
        return bpy.ops.wm.fbx_import(filepath=path)
    return bpy.ops.import_scene.fbx(filepath=path)


def texture_name(entry):
    return (
        entry.get("texture_name")
        or entry.get("Name")
        or entry.get("name")
    )


def texture_slot(entry):
    return entry.get("slot")


def choose_base_color(entries, exact_slot=False):
    slots = ("_BaseMap",) if exact_slot else (
        "_MainTex",
        "_BaseMap",
        "_BaseColorMap",
        "_BaseColorTex",
        "_Albedo",
        "_AlbedoMap",
        "_DiffuseMap",
        "_Diffuse",
        "_DiffuseTex",
        "_ColorTex",
    )
    for slot in slots:
        slotted = [
            texture_name(entry)
            for entry in entries
            if texture_slot(entry) == slot and texture_name(entry)
        ]
        if slotted:
            return slotted[0]
    candidates = []
    for entry in entries:
        name = texture_name(entry)
        if not name or not name.casefold().endswith("_d.png"):
            continue
        lowered = name.casefold()
        if any(token in lowered for token in ("_lut_", "matcap", "atlas")):
            continue
        score = (
            0 if "yvonne" in lowered else 1,
            0 if "common" not in lowered else 1,
            name.casefold(),
        )
        candidates.append((score, name))
    return min(candidates)[1] if candidates else None


def texture_path(texture_dir, entry):
    explicit = entry.get("exported_png")
    if explicit:
        return os.path.abspath(explicit)
    name = texture_name(entry)
    return os.path.join(texture_dir, name) if name else None


def load_texture(bpy, path, colorspace):
    if not path:
        return None
    if not os.path.isfile(path):
        return None
    image = bpy.data.images.load(path, check_existing=True)
    try:
        image.colorspace_settings.name = colorspace
    except TypeError:
        pass
    return image


def link_base_color(nodes, links, principled, image, location):
    image_node = nodes.new("ShaderNodeTexImage")
    image_node.name = f"Endfield Base Color: {image.name}"
    image_node.label = f"Endfield base color: {image.name}"
    image_node.image = image
    image_node.location = location
    links.new(image_node.outputs["Color"], principled.inputs["Base Color"])


def shader_audit(definition):
    name = definition.get("shader_name")
    if not name:
        return None
    return {
        "name": name,
        "metadata_only": bool(definition.get("shader_metadata_only", False)),
        "tail_failure_relative_position": definition.get(
            "shader_tail_failure_relative_position"
        ),
        "object_bytes": definition.get("shader_object_bytes"),
    }


def integrate_materials(bpy, materials_report):
    report_path = os.path.abspath(materials_report)
    with open(report_path, "r", encoding="utf-8-sig") as stream:
        payload = json.load(stream)
    schema = payload.get("schema") if isinstance(payload, dict) else None
    definitions = payload.get("materials", []) if isinstance(payload, dict) else payload
    texture_dir = os.path.dirname(report_path)
    results = []
    configured_materials = []
    for definition in definitions:
        material_name = definition.get("Name") or definition.get("name")
        entries = definition.get("texture_slots") or definition.get("textures") or []
        nonempty_entries = [
            entry
            for entry in entries
            if texture_name(entry)
            and (
                entry.get("texture") is None
                or entry.get("texture", {}).get("path_id", 0) != 0
            )
        ]
        material = bpy.data.materials.get(material_name)
        result = {
            "material": material_name,
            "found": material is not None,
            "shader": shader_audit(definition),
            "base_color": choose_base_color(
                entries, exact_slot=schema == "endfield-material-properties-v2"
            ),
            "connected": [],
            "missing_files": [],
        }
        if material is None:
            results.append(result)
            continue
        configured_materials.append(material)
        material.use_nodes = True
        if result["shader"]:
            material["endfield_shader_name"] = result["shader"]["name"]
            material["endfield_shader_metadata_only"] = result["shader"]["metadata_only"]
            if result["shader"]["tail_failure_relative_position"] is not None:
                material["endfield_shader_tail_failure_offset"] = result["shader"][
                    "tail_failure_relative_position"
                ]
            if result["shader"]["object_bytes"] is not None:
                material["endfield_shader_object_bytes"] = result["shader"]["object_bytes"]
        nodes = material.node_tree.nodes
        links = material.node_tree.links
        nodes.clear()
        output_node = nodes.new("ShaderNodeOutputMaterial")
        output_node.location = (400, 0)
        principled = nodes.new("ShaderNodeBsdfPrincipled")
        principled.location = (0, 0)
        links.new(principled.outputs["BSDF"], output_node.inputs["Surface"])

        selected = next(
            (
                entry
                for entry in nonempty_entries
                if texture_name(entry) == result["base_color"]
            ),
            None,
        )
        if selected is not None:
            path = texture_path(texture_dir, selected)
            image = load_texture(bpy, path, "sRGB")
            if image is None:
                result["missing_files"].append(path)
            else:
                link_base_color(
                    nodes,
                    links,
                    principled,
                    image,
                    (principled.location.x - 800, principled.location.y + 100),
                )
                result["connected"].append("base_color")
        results.append(result)
    for image in list(bpy.data.images):
        if image.source == "FILE" and image.users == 0:
            bpy.data.images.remove(image)
    shaders = [item["shader"] for item in results if item["found"] and item["shader"]]
    allowed_node_types = {"BSDF_PRINCIPLED", "OUTPUT_MATERIAL", "TEX_IMAGE"}
    node_type_counts = {}
    for material in configured_materials:
        if not material.use_nodes:
            continue
        for node in material.node_tree.nodes:
            node_type_counts[node.type] = node_type_counts.get(node.type, 0) + 1
    unexpected_node_types = sorted(
        node_type for node_type in node_type_counts if node_type not in allowed_node_types
    )
    return {
        "schema": "endfield-blender-base-color-v1",
        "source_schema": schema or "animestudio-imported-material-list",
        "materials_report": report_path,
        "definition_count": len(definitions),
        "configured_material_count": sum(item["found"] for item in results),
        "unused_material_definition_count": sum(
            not item["found"] for item in results
        ),
        "base_color_connected": sum("base_color" in item["connected"] for item in results),
        "base_color_candidate_count": sum(
            item["base_color"] is not None for item in results
        ),
        "ignored_non_base_texture_reference_count": sum(
            max(0, len([
                entry
                for entry in (definition.get("texture_slots") or definition.get("textures") or [])
                if texture_name(entry)
            ]) - (1 if result["base_color"] else 0))
            for definition, result in zip(definitions, results)
        ),
        "file_image_count": sum(image.source == "FILE" for image in bpy.data.images),
        "node_type_counts": dict(sorted(node_type_counts.items())),
        "unexpected_node_types": unexpected_node_types,
        "missing_file_count": sum(len(item["missing_files"]) for item in results),
        "shader_material_count": len(shaders),
        "unique_shader_names": sorted({item["name"] for item in shaders}),
        "metadata_only_shader_material_count": sum(
            item["metadata_only"] for item in shaders
        ),
        "materials": results,
    }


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

    material_integration = (
        integrate_materials(bpy, args.materials_report) if args.materials_report else None
    )

    bounds = [coordinate for obj in meshes for corner in obj.bound_box for coordinate in corner]
    if not all(math.isfinite(value) for value in bounds):
        raise RuntimeError("FBX import produced non-finite mesh bounds")
    mesh_reports = []
    material_slot_count = 0
    unassigned_material_slot_count = 0
    material_names = set()
    for obj in meshes:
        shape_keys = obj.data.shape_keys.key_blocks if obj.data.shape_keys else []
        material_slot_count += len(obj.material_slots)
        unassigned_material_slot_count += sum(
            slot.material is None for slot in obj.material_slots
        )
        material_names.update(
            slot.material.name for slot in obj.material_slots if slot.material
        )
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
        "material_names": sorted(material_names, key=str.casefold),
        "material_slot_count": material_slot_count,
        "unassigned_material_slot_count": unassigned_material_slot_count,
        "image_datablock_count": len(images),
        "file_image_count": len(file_images),
        "images": [
            {"name": image.name, "source": image.source, "filepath": image.filepath}
            for image in images
        ],
        "material_integration": material_integration,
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
