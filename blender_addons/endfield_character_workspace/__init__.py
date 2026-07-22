bl_info = {
    "name": "Endfield Character Workspace",
    "author": "Local research workflow",
    "version": (0, 6, 0),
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
from bpy_extras.io_utils import ImportHelper

from .workspace import (
    ANIMATION_CATEGORY_LABELS,
    WorkspaceError,
    ensure_working_blend,
    find_importer_root,
    load_avatar_sidecar,
    load_workspace,
)


FEATURE_LABELS = {
    "main_skeleton_transform": "main skeleton",
    "humanoid_muscle": "Humanoid",
    "basic_twist_helper_bones": "basic twist bones",
    "unknown_auxiliary_bones": "unknown auxiliary bones",
    "ik_control_rig": "IK controls",
    "lookat_solver": "LookAt solver",
    "mc1_dynamics": "MC1 dynamics",
    "timeline_orchestration": "Timeline",
}


def _feature_labels(features):
    return [FEATURE_LABELS.get(feature, feature.replace("_", " ")) for feature in features]


def _workspace(context):
    return load_workspace(context.scene.endfield_workspace.workspace_path)


def _animation_items(self, context):
    try:
        workspace = _workspace(context)
    except (WorkspaceError, OSError):
        return [("", "No workspace", "Load a valid workspace.json")]
    needle = self.animation_filter.casefold().strip()
    category = self.animation_category
    items = []
    for index, record in enumerate(workspace.animations):
        if category != "all" and record.category != category:
            continue
        if needle and needle not in record.name.casefold():
            continue
        label = ANIMATION_CATEGORY_LABELS.get(record.category, record.category.title())
        support = "/Partial" if record.unresolved_features else ""
        description = record.source.name
        if record.unresolved_features:
            description += "; not reconstructed: " + ", ".join(
                _feature_labels(record.unresolved_features)
            )
        items.append((str(index), f"[{label}{support}] {record.name}", description))
    return items or [("", "No matching animation", "Change the animation filter")]


def _selected_record(state, workspace):
    if not state.selected_animation:
        raise WorkspaceError("Select an animation first")
    try:
        return workspace.animations[int(state.selected_animation)]
    except (ValueError, IndexError) as error:
        raise WorkspaceError("The selected animation is no longer available") from error


class EndfieldWorkspaceProperties(PropertyGroup):
    workspace_path: StringProperty(name="Workspace", subtype="FILE_PATH")
    animation_filter: StringProperty(name="Filter")
    animation_category: EnumProperty(name="Target", items=(
        ("all", "All", "Show every exported animation"),
        ("body", "Body", "Main character body rig"),
        ("secondary", "Secondary", "Cloth, hair, tail, or deco animation"),
        ("attachment", "Attachment", "Separate widget or accessory target"),
    ), default="all")
    selected_animation: EnumProperty(name="Animation", items=_animation_items)
    status: StringProperty(name="Status")


class EndfieldWorkspacePreferences(AddonPreferences):
    bl_idname = __package__
    importer_root: StringProperty(name="RuriRipperImporter", subtype="DIR_PATH")
    recent_workspace: StringProperty(name="Recent Workspace", subtype="FILE_PATH")

    def draw(self, _context):
        self.layout.prop(self, "importer_root")
        self.layout.prop(self, "recent_workspace")


def _preferences(context):
    entry = context.preferences.addons.get(__package__)
    return entry.preferences if entry else None


def _open_workspace(context, workspace_path):
    workspace = load_workspace(workspace_path)
    preferences = _preferences(context)
    if preferences is not None:
        preferences.recent_workspace = str(workspace.workspace_json)
    bpy.ops.wm.open_mainfile(filepath=str(ensure_working_blend(workspace)))
    state = bpy.context.scene.endfield_workspace
    state.workspace_path = str(workspace.workspace_json)
    state.status = (
        f"Opened {workspace.display_name}: {len(workspace.animations)} character actions"
    )
    return workspace


class ENDFIELD_OT_BrowseWorkspace(Operator, ImportHelper):
    bl_idname = "endfield.browse_character_workspace"
    bl_label = "Open Workspace"
    bl_description = "Select workspace.json and open its editable character model"

    filename_ext = ".json"
    filter_glob: StringProperty(default="*.json", options={"HIDDEN"})

    def execute(self, context):
        try:
            workspace = _open_workspace(context, self.filepath)
        except WorkspaceError as error:
            self.report({"ERROR"}, str(error))
            return {"CANCELLED"}
        self.report({"INFO"}, f"Opened {workspace.display_name} workspace")
        return {"FINISHED"}


class ENDFIELD_OT_ReopenRecentWorkspace(Operator):
    bl_idname = "endfield.reopen_recent_workspace"
    bl_label = "Reopen Recent"
    bl_description = "Open the most recently used Endfield character workspace"

    @classmethod
    def poll(cls, context):
        preferences = _preferences(context)
        return bool(
            preferences
            and preferences.recent_workspace
            and Path(preferences.recent_workspace).is_file()
        )

    def execute(self, context):
        preferences = _preferences(context)
        try:
            workspace = _open_workspace(context, preferences.recent_workspace)
        except WorkspaceError as error:
            self.report({"ERROR"}, str(error))
            return {"CANCELLED"}
        self.report({"INFO"}, f"Opened {workspace.display_name} workspace")
        return {"FINISHED"}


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
            f"{workspace.runtime_bundle_count} runtime bundles, build {workspace.build_id}"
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
            _open_workspace(context, workspace_path)
        except WorkspaceError as error:
            self.report({"ERROR"}, str(error))
            return {"CANCELLED"}
        return {"FINISHED"}


class ENDFIELD_OT_OpenAnimationTarget(Operator):
    bl_idname = "endfield.open_animation_target"
    bl_label = "Open Target"
    bl_description = "Open the body or attachment model targeted by the selected animation"

    @classmethod
    def poll(cls, context):
        state = context.scene.endfield_workspace
        return bool(state.workspace_path and state.selected_animation)

    def execute(self, context):
        state = context.scene.endfield_workspace
        workspace_path = state.workspace_path
        selected_animation = state.selected_animation
        try:
            workspace = load_workspace(workspace_path)
            record = _selected_record(state, workspace)
            if record.target_id == "body":
                target_path = ensure_working_blend(workspace)
                target_name = "Body"
            else:
                target = next(
                    (item for item in workspace.attachments if item.id == record.target_id),
                    None,
                )
                if target is None:
                    raise WorkspaceError(
                        f"Animation target is not materialized in this workspace: {record.target_id}"
                    )
                target_path = ensure_working_blend(workspace, target.id)
                target_name = target.display_name
        except WorkspaceError as error:
            self.report({"ERROR"}, str(error))
            return {"CANCELLED"}
        bpy.ops.wm.open_mainfile(filepath=str(target_path))
        state = bpy.context.scene.endfield_workspace
        state.workspace_path = str(workspace.workspace_json)
        state.selected_animation = selected_animation
        state.status = f"Opened {target_name} for {record.name}"
        return {"FINISHED"}


def _anchored_maps(armature, prefab_importer, avatar_retarget=None):
    maps = prefab_importer._maps_from_armature(armature)
    source_nodes = maps["nodes"]
    nodes = {}
    paths = {}
    for bone in armature.data.bones:
        names = []
        cursor = bone
        while cursor is not None:
            names.append(cursor.name)
            cursor = cursor.parent
        chain = list(reversed(names))
        aliases = {"/".join(chain[index:]) for index in range(len(chain))}
        aliases.update(
            "Root/" + alias for alias in tuple(aliases) if not alias.startswith("Root/")
        )
        source = source_nodes.get(bone.name)
        if source is None:
            continue
        for alias in sorted(aliases, key=lambda value: (-value.count("/"), value)):
            if alias in paths:
                continue
            node = type(source)()
            node.path = alias
            node.local = source.local
            nodes[f"{bone.name}@{alias}"] = node
            paths[alias] = bone.name
    maps["nodes"] = nodes
    maps["path_to_bone"] = paths
    if avatar_retarget is not None:
        avatar_file = load_avatar_sidecar(avatar_retarget)
        retargeter = prefab_importer._retargeter_from_avatar_file(
            avatar_file, maps["path_to_bone"]
        )
        if retargeter is None:
            raise WorkspaceError("Avatar sidecar does not map onto the materialized armature")
        maps["retargeter"] = retargeter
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
            record = _selected_record(state, workspace)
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
            for selected in context.selected_objects:
                selected.select_set(False)
            armature.hide_set(False)
            armature.select_set(True)
            context.view_layer.objects.active = armature
            avatar_retarget = (
                workspace.avatar_retarget if record.target_id == "body" else None
            )
            maps = _anchored_maps(armature, prefab_importer, avatar_retarget)
            clip = prefab_importer._load_clip_fast(str(record.source))
            if clip is None:
                raise WorkspaceError("RuriRipperImporter could not parse the selected clip")
            transform_channels = sum(len(group) for group in clip.transform_channel_lists())
            is_humanoid = prefab_importer.clip_is_humanoid(clip)
            if is_humanoid and record.target_id == "body" and maps.get("retargeter") is None:
                raise WorkspaceError(
                    "The selected Humanoid clip needs the character Avatar sidecar; body motion would be dropped"
                )
            if transform_channels == 0 and not clip.floats:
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
            humanoid_bones = (
                len(maps["retargeter"].bone_targets())
                if is_humanoid and maps.get("retargeter") is not None
                else 0
            )
            status_suffix = f", {humanoid_bones} HumanBones" if humanoid_bones else ""
            if record.unresolved_features:
                status_suffix += ", partial support"
            state.status = (
                f"Loaded {record.name}: {frame_count} frames, "
                f"{match_ratio:.1%} path match{status_suffix}"
            )
        except (WorkspaceError, ValueError, IndexError, ImportError) as error:
            self.report({"ERROR"}, str(error))
            return {"CANCELLED"}
        self.report({"WARNING" if record.unresolved_features else "INFO"}, state.status)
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
        row = layout.row(align=True)
        row.operator("endfield.browse_character_workspace", icon="FILE_FOLDER")
        row.operator("endfield.reopen_recent_workspace", text="", icon="RECOVER_LAST")
        if state.workspace_path:
            layout.prop(state, "workspace_path", text="")
        layout.separator()
        try:
            workspace = _workspace(context)
        except (WorkspaceError, OSError):
            workspace = None
        if workspace is None:
            layout.label(text="No character workspace open", icon="INFO")
            if state.status:
                layout.label(text=state.status, icon="ERROR")
            return
        if workspace is not None:
            layout.label(
                text=f"{workspace.display_name} / {workspace.build_id}",
                icon="OUTLINER_OB_ARMATURE",
            )
            layout.label(
                text=f"Model: {workspace.material_count} materials, {workspace.texture_count} textures",
                icon="MATERIAL",
            )
            layout.label(
                text=f"Avatar: {workspace.avatar_human_bone_count} HumanBones",
                icon="ARMATURE_DATA",
            )
            resolved = workspace.character_unresolved_reference_count
            reference_text = "not audited" if resolved is None else str(resolved)
            layout.label(
                text=f"Runtime: {workspace.runtime_bundle_count} bundles, {reference_text} character refs unresolved",
                icon="LINKED" if resolved == 0 else "ERROR",
            )
            layout.label(
                text=f"Timeline: {workspace.timeline_binding_count} bindings; components: {workspace.component_count}",
                icon="TIME",
            )
            component_counts = dict(workspace.component_type_counts)
            cloth = component_counts.get("MagicaBoneCloth", 0)
            colliders = component_counts.get("MagicaCapsuleCollider", 0)
            lookat = component_counts.get("RootMotion.FinalIK.LookAtIK", 0)
            if cloth or colliders or lookat:
                layout.label(
                    text=f"MC1: {cloth} cloth, {colliders} colliders; LookAt: {lookat}",
                    icon="PHYSICS",
                )
            counts = dict(workspace.animation_category_counts)
            layout.label(
                text=(f"Actions: {counts.get('body', 0)} body, {counts.get('secondary', 0)} secondary, "
                      f"{counts.get('attachment', 0)} attachment"),
                icon="ACTION",
            )
            layout.label(
                text=f"EffectAnimation excluded: {workspace.excluded_effect_clip_count}",
                icon="HIDE_ON",
            )
            layout.label(
                text=f"Animation support: {workspace.animation_support_state.title()}",
                icon="ERROR" if workspace.animation_support_state == "partial" else "CHECKMARK",
            )
            for feature in _feature_labels(workspace.animation_supported_features):
                layout.label(text=f"Supported: {feature}", icon="CHECKMARK")
            for feature in _feature_labels(workspace.animation_not_reconstructed):
                layout.label(text=f"Not reconstructed: {feature}", icon="ERROR")
            if workspace.animation_preserved_unresolved:
                layout.label(text="Unknown auxiliary bones are preserved", icon="QUESTION")
        layout.separator()
        layout.prop(state, "animation_category")
        layout.prop(state, "animation_filter", icon="VIEWZOOM")
        layout.prop(state, "selected_animation")
        if workspace is not None and state.selected_animation:
            try:
                selected = workspace.animations[int(state.selected_animation)]
                target = ANIMATION_CATEGORY_LABELS.get(selected.category, selected.category.title())
                layout.label(text=f"Target: {target}", icon="ARMATURE_DATA")
                if selected.unresolved_features:
                    layout.label(text="Support: Partial", icon="ERROR")
                    for feature in _feature_labels(selected.unresolved_features):
                        layout.label(text=f"Not reconstructed: {feature}", icon="QUESTION")
                else:
                    layout.label(text="Support: Current scope", icon="CHECKMARK")
                layout.operator("endfield.open_animation_target", icon="OUTLINER_OB_ARMATURE")
            except (ValueError, IndexError):
                pass
        layout.operator("endfield.load_selected_animation", icon="ACTION")
        if state.status:
            layout.label(text=state.status, icon="INFO")


classes = (
    EndfieldWorkspaceProperties,
    EndfieldWorkspacePreferences,
    ENDFIELD_OT_BrowseWorkspace,
    ENDFIELD_OT_ReopenRecentWorkspace,
    ENDFIELD_OT_LoadWorkspace,
    ENDFIELD_OT_OpenMaterializedModel,
    ENDFIELD_OT_OpenAnimationTarget,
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
