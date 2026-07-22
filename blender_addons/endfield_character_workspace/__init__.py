bl_info = {
    "name": "Endfield Character Workspace",
    "author": "Local research workflow",
    "version": (0, 1, 0),
    "blender": (4, 4, 0),
    "location": "View3D > Sidebar > Endfield",
    "description": "Open one extracted character and load animations on demand",
    "category": "Import-Export",
}

from pathlib import Path
import sys

import bpy
from bpy.props import BoolProperty, EnumProperty, PointerProperty, StringProperty
from bpy.types import AddonPreferences, Operator, Panel, PropertyGroup

from .workspace import WorkspaceError, find_importer_root, load_workspace


def _workspace(context):
    return load_workspace(context.scene.endfield_workspace.workspace_path)


def _animation_items(self, context):
    try:
        workspace = _workspace(context)
    except (WorkspaceError, OSError):
        return [("", "No workspace", "Load a valid workspace.json")]
    needle = self.animation_filter.casefold().strip()
    items = []
    for index, record in enumerate(workspace.animations):
        if needle and needle not in record.name.casefold():
            continue
        items.append((str(index), record.name, record.source.name))
    return items or [("", "No matching animation", "Change the animation filter")]


class EndfieldWorkspaceProperties(PropertyGroup):
    workspace_path: StringProperty(name="Workspace", subtype="FILE_PATH")
    animation_filter: StringProperty(name="Filter")
    selected_animation: EnumProperty(name="Animation", items=_animation_items)
    status: StringProperty(name="Status")


class EndfieldWorkspacePreferences(AddonPreferences):
    bl_idname = __package__
    importer_root: StringProperty(name="RuriRipperImporter", subtype="DIR_PATH")

    def draw(self, _context):
        self.layout.prop(self, "importer_root")


class ENDFIELD_OT_LoadWorkspace(Operator):
    bl_idname = "endfield.load_character_workspace"
    bl_label = "Load Workspace"
    bl_description = "Validate the selected character workspace without importing assets"

    def execute(self, context):
        state = context.scene.endfield_workspace
        try:
            workspace = _workspace(context)
        except WorkspaceError as error:
            self.report({"ERROR"}, str(error))
            return {"CANCELLED"}
        state.status = (
            f"{workspace.display_name}: {len(workspace.animations)} animations, "
            f"build {workspace.build_id}"
        )
        self.report({"INFO"}, state.status)
        return {"FINISHED"}


class ENDFIELD_OT_OpenMaterializedModel(Operator):
    bl_idname = "endfield.open_materialized_model"
    bl_label = "Open Materialized Model"
    bl_description = "Open the workspace model Blend; this replaces the current Blender file"

    @classmethod
    def poll(cls, context):
        return bool(context.scene.endfield_workspace.workspace_path)

    def execute(self, context):
        workspace_path = context.scene.endfield_workspace.workspace_path
        try:
            workspace = load_workspace(workspace_path)
        except WorkspaceError as error:
            self.report({"ERROR"}, str(error))
            return {"CANCELLED"}
        bpy.ops.wm.open_mainfile(filepath=str(workspace.model_blend))
        state = bpy.context.scene.endfield_workspace
        state.workspace_path = str(workspace.workspace_json)
        state.status = f"Opened {workspace.display_name} materialized model"
        return {"FINISHED"}


def _anchored_maps(armature, prefab_importer):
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


class ENDFIELD_OT_LoadAnimation(Operator):
    bl_idname = "endfield.load_selected_animation"
    bl_label = "Load Selected Animation"
    bl_description = "Build only the selected animation as a Blender Action"

    @classmethod
    def poll(cls, context):
        return bool(context.scene.endfield_workspace.selected_animation)

    def execute(self, context):
        state = context.scene.endfield_workspace
        try:
            workspace = _workspace(context)
            index = int(state.selected_animation)
            record = workspace.animations[index]
            addon_entry = context.preferences.addons.get(__package__)
            configured_importer = (
                addon_entry.preferences.importer_root if addon_entry else ""
            )
            importer_root = find_importer_root(workspace.root, configured_importer)
            sys.path.insert(0, str(importer_root.parent))
            from RuriRipperImporter import animation_builder, prefab_importer

            armatures = [obj for obj in context.scene.objects if obj.type == "ARMATURE"]
            if not armatures:
                raise WorkspaceError("Open the workspace materialized model first")
            armature = max(armatures, key=lambda obj: len(obj.data.bones))
            maps = _anchored_maps(armature, prefab_importer)
            clip = prefab_importer._load_clip_fast(str(record.source))
            if clip is None:
                raise WorkspaceError("RuriRipperImporter could not parse the selected clip")
            transform_channels = sum(len(group) for group in clip.transform_channel_lists())
            if transform_channels == 0:
                raise WorkspaceError(
                    "The selected clip has no Transform channels; it needs its accessory or float target"
                )
            match_ratio, _ = prefab_importer.clip_path_match_ratio(clip, maps["path_to_bone"])
            if match_ratio < 0.90:
                raise WorkspaceError(
                    f"The selected clip matches only {match_ratio:.1%} of the body rig; "
                    "extract its referenced accessory rig instead of forcing it onto the body"
                )
            action, slot, frame_count = animation_builder.build_action(clip, armature, maps)
            prefab_importer._assign_first_action(armature, action, slot)
            context.scene.frame_start = 0
            context.scene.frame_end = max(0, frame_count - 1)
            context.scene.frame_set(0)
            state.status = f"Loaded {record.name}: {frame_count} frames, {match_ratio:.1%} path match"
        except (WorkspaceError, ValueError, IndexError, ImportError) as error:
            self.report({"ERROR"}, str(error))
            return {"CANCELLED"}
        self.report({"INFO"}, state.status)
        return {"FINISHED"}


class ENDFIELD_PT_CharacterWorkspace(Panel):
    bl_label = "Character Workspace"
    bl_idname = "ENDFIELD_PT_character_workspace"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Endfield"

    def draw(self, context):
        state = context.scene.endfield_workspace
        layout = self.layout
        layout.prop(state, "workspace_path")
        row = layout.row(align=True)
        row.operator("endfield.load_character_workspace", icon="FILE_REFRESH")
        row.operator("endfield.open_materialized_model", icon="FILE_BLEND")
        layout.separator()
        layout.prop(state, "animation_filter", icon="VIEWZOOM")
        layout.prop(state, "selected_animation")
        layout.operator("endfield.load_selected_animation", icon="ACTION")
        if state.status:
            layout.label(text=state.status, icon="INFO")


classes = (
    EndfieldWorkspaceProperties,
    EndfieldWorkspacePreferences,
    ENDFIELD_OT_LoadWorkspace,
    ENDFIELD_OT_OpenMaterializedModel,
    ENDFIELD_OT_LoadAnimation,
    ENDFIELD_PT_CharacterWorkspace,
)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.Scene.endfield_workspace = PointerProperty(type=EndfieldWorkspaceProperties)


def unregister():
    if hasattr(bpy.types.Scene, "endfield_workspace"):
        del bpy.types.Scene.endfield_workspace
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
