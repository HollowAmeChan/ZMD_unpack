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


def property_value(entries, name, default=None):
    for entry in entries or []:
        if entry.get("name") == name:
            return entry.get("value")
    return default


def choose_base_color(entries):
    slotted = [
        texture_name(entry)
        for entry in entries
        if texture_slot(entry) == "_BaseMap" and texture_name(entry)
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


def choose_normal(entries):
    for slot in ("_BumpMap", "_SplitNormalMap"):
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
        if not name:
            continue
        lowered = name.casefold()
        destination = entry.get("Dest", entry.get("dest"))
        if destination == 3 or lowered.endswith(("_n.png", "_hn.png")):
            score = (
                0 if lowered.endswith("_n.png") else 1,
                0 if "yvonne" in lowered else 1,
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


def link_preview_texture(nodes, links, principled, image, slot, location):
    image_node = nodes.new("ShaderNodeTexImage")
    image_node.name = f"Endfield {slot}: {image.name}"
    image_node.label = f"Endfield preview: {slot} ({image.name})"
    image_node.image = image
    image_node.location = location

    if slot == "_BaseMap":
        links.new(image_node.outputs["Color"], principled.inputs["Base Color"])
        return "base_color"
    if slot in ("_BumpMap", "_SplitNormalMap"):
        normal_node = nodes.new("ShaderNodeNormalMap")
        normal_node.name = f"Endfield Normal Map: {image.name}"
        normal_node.label = f"Endfield preview: {slot} Normal Map"
        normal_node.location = (location[0] + 280, location[1])
        links.new(image_node.outputs["Color"], normal_node.inputs["Color"])
        links.new(normal_node.outputs["Normal"], principled.inputs["Normal"])
        return "normal"
    if slot == "_EmissionMap":
        links.new(image_node.outputs["Color"], principled.inputs["Emission Color"])
        return "emission"
    if slot == "_MetallicGlossMap":
        separate = nodes.new("ShaderNodeSeparateColor")
        separate.name = f"Endfield Metallic/Smoothness Split: {image.name}"
        separate.label = "Endfield preview: Metallic(R), Smoothness(A)"
        separate.location = (location[0] + 280, location[1])
        invert = nodes.new("ShaderNodeMath")
        invert.operation = "SUBTRACT"
        invert.inputs[0].default_value = 1.0
        invert.name = f"Endfield Roughness: {image.name}"
        invert.label = "Endfield preview: Roughness = 1 - A"
        invert.location = (location[0] + 500, location[1] - 80)
        links.new(image_node.outputs["Color"], separate.inputs["Color"])
        links.new(separate.outputs["Red"], principled.inputs["Metallic"])
        links.new(image_node.outputs["Alpha"], invert.inputs[1])
        links.new(invert.outputs[0], principled.inputs["Roughness"])
        return "metallic_smoothness"
    return None


def should_connect_slot(slot, name, selected_base, selected_normal, use_emission, use_metallic):
    if slot == "_BaseMap":
        return name == selected_base
    if slot in ("_BumpMap", "_SplitNormalMap"):
        return name == selected_normal
    if slot == "_EmissionMap":
        return use_emission
    if slot == "_MetallicGlossMap":
        return use_metallic
    return False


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
            "base_color": choose_base_color(entries),
            "normal": choose_normal(entries),
            "connected": [],
            "loaded_unconnected": [],
            "missing_files": [],
        }
        if material is None:
            results.append(result)
            continue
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
        principled = next((node for node in nodes if node.type == "BSDF_PRINCIPLED"), None)
        if principled is None:
            result["error"] = "missing Principled BSDF"
            results.append(result)
            continue
        for node in list(nodes):
            if node.label.startswith(("Endfield preview:", "Endfield audit only:")):
                nodes.remove(node)

        use_emission = float(property_value(definition.get("floats"), "_UseEmission", 0) or 0) > 0.5
        use_metallic = float(
            property_value(definition.get("floats"), "_UseMetallicGlossMap", 0) or 0
        ) > 0.5
        y = principled.location.y + 300
        for entry in nonempty_entries:
            slot = texture_slot(entry)
            name = texture_name(entry)
            if slot is None:
                if name == result["base_color"]:
                    slot = "_BaseMap"
                elif name == result["normal"]:
                    slot = "_BumpMap"
                else:
                    slot = "_AuditOnly"
            path = texture_path(texture_dir, entry)
            colorspace = "sRGB" if slot in ("_BaseMap", "_EmissionMap") else "Non-Color"
            image = load_texture(bpy, path, colorspace)
            if image is None:
                result["missing_files"].append(path)
                continue
            should_connect = should_connect_slot(
                slot,
                name,
                result["base_color"],
                result["normal"],
                use_emission,
                use_metallic,
            )
            if should_connect:
                connected = link_preview_texture(
                    nodes,
                    links,
                    principled,
                    image,
                    slot,
                    (principled.location.x - 800, y),
                )
                if connected:
                    result["connected"].append(connected)
            else:
                image_node = nodes.new("ShaderNodeTexImage")
                image_node.image = image
                image_node.location = (principled.location.x - 800, y)
                image_node.name = f"Endfield audit {slot}: {name}"
                image_node.label = f"Endfield audit only: {slot} ({name})"
                result["loaded_unconnected"].append(slot)
            y -= 220
        results.append(result)
    shaders = [item["shader"] for item in results if item["found"] and item["shader"]]
    return {
        "schema": "endfield-blender-material-preview-v2",
        "source_schema": schema or "animestudio-imported-material-list",
        "materials_report": report_path,
        "definition_count": len(definitions),
        "base_color_connected": sum("base_color" in item["connected"] for item in results),
        "normal_connected": sum("normal" in item["connected"] for item in results),
        "emission_connected": sum("emission" in item["connected"] for item in results),
        "metallic_smoothness_connected": sum(
            "metallic_smoothness" in item["connected"] for item in results
        ),
        "loaded_unconnected_slot_count": sum(
            len(item["loaded_unconnected"]) for item in results
        ),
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
