import argparse
import hashlib
import json
import os
import re
import sys


def parse_args():
    raw = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--blend", required=True)
    parser.add_argument("--report", required=True)
    parser.add_argument("--texture-output", required=True)
    parser.add_argument("--adapters-root")
    parser.add_argument("--ir-output")
    parser.add_argument("--material", action="append", default=[])
    return parser.parse_args(raw)


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def safe_name(value):
    cleaned = re.sub(r"[^0-9A-Za-z._-]+", "_", value).strip("._")
    return cleaned or "unnamed"


def default_value(socket):
    if socket.is_linked or not hasattr(socket, "default_value"):
        return None
    value = socket.default_value
    if isinstance(value, (str, int, float, bool)):
        return value
    try:
        values = list(value)
    except TypeError:
        return None
    if len(values) <= 16:
        return [float(item) for item in values]
    return None


def socket_ref(socket):
    return {
        "name": socket.name,
        "identifier": getattr(socket, "identifier", None),
    }


def describe_node(node):
    return {
        "name": node.name,
        "label": node.label,
        "type": node.type,
        "bl_idname": node.bl_idname,
        "group": node.node_tree.name if node.type == "GROUP" and node.node_tree else None,
        "image": node.image.name if node.type == "TEX_IMAGE" and node.image else None,
        "inputs": [
            {
                **socket_ref(socket),
                "linked": socket.is_linked,
                "default": default_value(socket),
            }
            for socket in node.inputs
        ],
    }


def describe_links(node_tree):
    return [
        {
            "from_node": link.from_node.name,
            "from_type": link.from_node.type,
            "from_socket": link.from_socket.name,
            "to_node": link.to_node.name,
            "to_type": link.to_node.type,
            "to_socket": link.to_socket.name,
        }
        for link in node_tree.links
    ]


def describe_node_tree(node_tree):
    return {
        "name": node_tree.name,
        "nodes": [describe_node(node) for node in node_tree.nodes],
        "links": describe_links(node_tree),
    }


def describe_interface(node_group):
    result = []
    interface = getattr(node_group, "interface", None)
    if interface is None:
        return result
    for item in interface.items_tree:
        if getattr(item, "item_type", None) != "SOCKET":
            continue
        result.append(
            {
                "name": item.name,
                "identifier": getattr(item, "identifier", None),
                "in_out": getattr(item, "in_out", None),
                "socket_type": getattr(item, "socket_type", None),
            }
        )
    return result


def texture_usages(owner_kind, owner_name, node_tree):
    usages = []
    for node in node_tree.nodes:
        if node.type != "TEX_IMAGE" or node.image is None:
            continue
        outgoing = [
            {
                "from_socket": link.from_socket.name,
                "to_node": link.to_node.name,
                "to_type": link.to_node.type,
                "to_socket": link.to_socket.name,
            }
            for link in node_tree.links
            if link.from_node == node
        ]
        incoming = [
            {
                "from_node": link.from_node.name,
                "from_type": link.from_node.type,
                "from_socket": link.from_socket.name,
                "to_socket": link.to_socket.name,
            }
            for link in node_tree.links
            if link.to_node == node
        ]
        usages.append(
            {
                "owner_kind": owner_kind,
                "owner": owner_name,
                "node": node.name,
                "label": node.label,
                "image": node.image.name,
                "interpolation": node.interpolation,
                "projection": node.projection,
                "extension": node.extension,
                "incoming": incoming,
                "outgoing": outgoing,
            }
        )
    return usages


def packed_files(image):
    collection = getattr(image, "packed_files", None)
    if collection is not None:
        return [item.packed_file for item in collection if item.packed_file is not None]
    packed = getattr(image, "packed_file", None)
    return [packed] if packed is not None else []


def image_extension(image):
    original = os.path.splitext(image.filepath or image.name)[1]
    if original:
        return original.lower()
    return {
        "PNG": ".png",
        "JPEG": ".jpg",
        "TARGA": ".tga",
        "OPEN_EXR": ".exr",
        "TIFF": ".tif",
        "BMP": ".bmp",
    }.get(image.file_format, ".bin")


def export_packed_images(bpy, output):
    os.makedirs(output, exist_ok=True)
    reports = []
    for image_index, image in enumerate(bpy.data.images):
        exported = []
        for packed_index, packed in enumerate(packed_files(image)):
            data = bytes(packed.data)
            suffix = image_extension(image)
            filename = f"{image_index:04d}_{safe_name(image.name)}"
            if len(packed_files(image)) > 1:
                filename += f"_{packed_index:02d}"
            filename += suffix
            path = os.path.join(output, filename)
            with open(path, "wb") as stream:
                stream.write(data)
            exported.append(
                {
                    "path": path,
                    "bytes": len(data),
                    "sha256": hashlib.sha256(data).hexdigest(),
                }
            )
        reports.append(
            {
                "name": image.name,
                "source": image.source,
                "filepath": image.filepath,
                "filepath_raw": image.filepath_raw,
                "size": list(image.size),
                "file_format": image.file_format,
                "colorspace": image.colorspace_settings.name,
                "alpha_mode": image.alpha_mode,
                "users": image.users,
                "packed_file_count": len(packed_files(image)),
                "exported": exported,
            }
        )
    return reports


def export_hogltf_ir(bpy, args):
    if not args.adapters_root or not args.ir_output:
        return None

    adapters_root = os.path.abspath(args.adapters_root)
    ir_output = os.path.abspath(args.ir_output)
    sys.path.insert(0, adapters_root)
    from blender_ir import compositor_node_ir, material_node_ir, object_scene_ir

    os.makedirs(ir_output, exist_ok=True)
    object_paths = object_scene_ir.write_object_scene_ir(
        object_scene_ir.build_object_scene_ir(
            bpy.context, scope="SCENE", include_evaluated_mesh=False
        ),
        os.path.join(ir_output, "scene.object_scene.json"),
        "JSON",
    )
    compositor_paths = compositor_node_ir.write_compositor_node_ir(
        compositor_node_ir.build_compositor_node_ir(
            bpy.context.scene, include_groups=False
        ),
        os.path.join(ir_output, "scene.json"),
        "JSON",
    )

    material_records = []
    for name in args.material:
        material = bpy.data.materials.get(name)
        if material is None or not material.use_nodes or material.node_tree is None:
            material_records.append({"name": name, "paths": [], "error": "not found"})
            continue
        paths = material_node_ir.write_material_ir(
            material_node_ir.build_material_ir(material, include_groups=False),
            os.path.join(ir_output, f"{safe_name(name)}.material_node.json"),
            "JSON",
        )
        material_records.append({"name": name, "paths": paths, "error": None})

    manifest = {
        "schema": "endfield-blender-reference-ir-v1",
        "adapters_root": adapters_root,
        "object_scene": object_paths,
        "compositor": compositor_paths,
        "materials": material_records,
        "material_groups_inlined": False,
        "geometry_nodes_exported": False,
        "geometry_nodes_boundary": (
            "Reference-only outline/direction/runtime behavior; record modifiers and "
            "mesh attributes in Object Scene IR without migrating the node graphs."
        ),
    }
    manifest_path = os.path.join(ir_output, "manifest.json")
    with open(manifest_path, "w", encoding="utf-8", newline="\n") as stream:
        json.dump(manifest, stream, ensure_ascii=True, indent=2)
    manifest["manifest"] = manifest_path
    return manifest


def main():
    args = parse_args()
    import bpy

    blend = os.path.abspath(args.blend)
    report = os.path.abspath(args.report)
    texture_output = os.path.abspath(args.texture_output)
    bpy.ops.wm.open_mainfile(filepath=blend)

    materials = []
    usages = []
    for material in bpy.data.materials:
        node_tree = material.node_tree if material.use_nodes else None
        materials.append(
            {
                "name": material.name,
                "users": material.users,
                "use_nodes": material.use_nodes,
                "surface_render_method": getattr(
                    material, "surface_render_method", None
                ),
                "use_backface_culling": material.use_backface_culling,
                "node_tree": describe_node_tree(node_tree) if node_tree else None,
            }
        )
        if node_tree:
            usages.extend(texture_usages("material", material.name, node_tree))

    node_groups = []
    for group in bpy.data.node_groups:
        node_groups.append(
            {
                "name": group.name,
                "bl_idname": group.bl_idname,
                "users": group.users,
                "interface": describe_interface(group),
                "node_tree": describe_node_tree(group),
            }
        )
        usages.extend(texture_usages("node_group", group.name, group))

    images = export_packed_images(bpy, texture_output)
    ir_manifest = export_hogltf_ir(bpy, args)
    scenes = []
    for scene in bpy.data.scenes:
        compositor_tree = getattr(scene, "node_tree", None)
        scenes.append(
            {
                "name": scene.name,
                "render_engine": scene.render.engine,
                "resolution": [scene.render.resolution_x, scene.render.resolution_y],
                "view_transform": scene.view_settings.view_transform,
                "look": scene.view_settings.look,
                "exposure": scene.view_settings.exposure,
                "gamma": scene.view_settings.gamma,
                "use_nodes": scene.use_nodes,
                "compositor": (
                    describe_node_tree(compositor_tree)
                    if scene.use_nodes and compositor_tree
                    else None
                ),
                "world": scene.world.name if scene.world else None,
            }
        )

    payload = {
        "schema": "blender-material-project-audit-v1",
        "blender_version": bpy.app.version_string,
        "blend": blend,
        "blend_bytes": os.path.getsize(blend),
        "blend_sha256": sha256_file(blend),
        "counts": {
            "scenes": len(bpy.data.scenes),
            "objects": len(bpy.data.objects),
            "meshes": len(bpy.data.meshes),
            "armatures": len(bpy.data.armatures),
            "materials": len(bpy.data.materials),
            "images": len(bpy.data.images),
            "packed_images": sum(item["packed_file_count"] > 0 for item in images),
            "node_groups": len(bpy.data.node_groups),
            "texture_usages": len(usages),
        },
        "scenes": scenes,
        "objects": [
            {
                "name": obj.name,
                "type": obj.type,
                "data": obj.data.name if obj.data else None,
                "materials": (
                    [slot.material.name if slot.material else None for slot in obj.material_slots]
                    if hasattr(obj, "material_slots")
                    else []
                ),
            }
            for obj in bpy.data.objects
        ],
        "materials": materials,
        "node_groups": node_groups,
        "images": images,
        "texture_usages": usages,
        "ir_manifest": ir_manifest,
    }
    os.makedirs(os.path.dirname(report), exist_ok=True)
    with open(report, "w", encoding="utf-8", newline="\n") as stream:
        json.dump(payload, stream, ensure_ascii=True, indent=2)


if __name__ == "__main__":
    main()
