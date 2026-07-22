"""Read and validate an Endfield character extraction workspace."""

from __future__ import annotations

from dataclasses import dataclass
import json
import os
from pathlib import Path
import shutil


class WorkspaceError(RuntimeError):
    pass


class AvatarSidecar:
    def __init__(self, path: Path, avatar: dict, human_bone_count: int):
        self.path = str(path)
        self._avatar = avatar
        self.human_bone_count = human_bone_count

    def first(self, class_name: str):
        if class_name != "Avatar":
            return None
        return type("AvatarDocument", (), {"data": self._avatar})()


@dataclass(frozen=True)
class AnimationRecord:
    name: str
    path_id: int | None
    source: Path
    category: str
    source_asset_file: str
    target_id: str
    unresolved_features: tuple[str, ...]

    @property
    def support_state(self) -> str:
        return "partial" if self.unresolved_features else "supported"


@dataclass(frozen=True)
class AttachmentRecord:
    id: str
    display_name: str
    blend: Path
    fbx: Path
    material_properties: Path
    animation_prefixes: tuple[str, ...]


ANIMATION_CATEGORY_LABELS = {
    "body": "Body",
    "secondary": "Secondary",
    "attachment": "Attachment",
    "effects": "Effects / Float",
    "effect_asset": "Effect Asset",
}


def classify_animation(name: str) -> str:
    lowered = name.casefold()
    if lowered.startswith(("a_widget_", "a_item_widget_")):
        return "attachment"
    if lowered.startswith("a_fx_"):
        return "effects"
    if lowered.startswith("p_"):
        return "effect_asset"
    if any(marker in lowered for marker in ("onlycloth", "_cloth_", "_hair_", "_tail_", "_deco_")):
        return "secondary"
    return "body"


@dataclass(frozen=True)
class CharacterWorkspace:
    workspace_json: Path
    root: Path
    character_id: str
    display_name: str
    build_id: str
    model_blend: Path
    model_fbx: Path
    material_properties: Path
    avatar_retarget: Path | None
    avatar_human_bone_count: int
    animation_report: Path
    animations: tuple[AnimationRecord, ...]
    attachments: tuple[AttachmentRecord, ...]
    material_count: int
    texture_count: int
    runtime_bundle_count: int
    character_unresolved_reference_count: int | None
    timeline_binding_count: int
    component_count: int
    component_type_counts: tuple[tuple[str, int], ...]
    animation_category_counts: tuple[tuple[str, int], ...]
    excluded_effect_clip_count: int
    animation_support_state: str
    animation_supported_features: tuple[str, ...]
    animation_preserved_unresolved: tuple[str, ...]
    animation_not_reconstructed: tuple[str, ...]


def _inside(root: Path, value: str, label: str, *, file=True) -> Path:
    if not value:
        raise WorkspaceError(f"Workspace is missing {label}")
    path = (root / value).resolve()
    try:
        path.relative_to(root)
    except ValueError as error:
        raise WorkspaceError(f"Workspace {label} escapes its root: {value}") from error
    exists = path.is_file() if file else path.is_dir()
    if not exists:
        kind = "file" if file else "directory"
        raise WorkspaceError(f"Workspace {label} {kind} does not exist: {path}")
    return path


def load_avatar_sidecar(path: str | Path) -> AvatarSidecar:
    sidecar_path = Path(path).expanduser().resolve()
    try:
        document = json.loads(sidecar_path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as error:
        raise WorkspaceError(f"Cannot read Avatar sidecar: {error}") from error
    if document.get("schema") != "endfield-avatar-retarget-v1":
        raise WorkspaceError(f"Unsupported Avatar sidecar schema: {document.get('schema')}")
    avatar = document.get("avatar")
    if not isinstance(avatar, dict) or not avatar.get("m_Avatar"):
        raise WorkspaceError("Avatar sidecar has no m_Avatar data")
    source = document.get("source") or {}
    human_bone_count = int(source.get("valid_human_bone_count", 0))
    if human_bone_count < 15:
        raise WorkspaceError(
            f"Avatar sidecar maps too few HumanBones: {human_bone_count}"
        )
    return AvatarSidecar(sidecar_path, avatar, human_bone_count)


def load_workspace(path: str | Path) -> CharacterWorkspace:
    workspace_json = Path(path).expanduser().resolve()
    if not workspace_json.is_file():
        raise WorkspaceError(f"Select an existing workspace.json: {workspace_json}")
    try:
        document = json.loads(workspace_json.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as error:
        raise WorkspaceError(f"Cannot read workspace.json: {error}") from error
    if document.get("schema") != "endfield-character-workspace-v1":
        raise WorkspaceError(f"Unsupported workspace schema: {document.get('schema')}")
    if int(document.get("version", 0)) != 1:
        raise WorkspaceError(f"Unsupported workspace version: {document.get('version')}")

    root = workspace_json.parent
    character = document.get("character") or {}
    assets = document.get("assets") or {}
    model = assets.get("model") or {}
    animations = assets.get("animations") or {}
    attachment_documents = assets.get("attachments") or []
    bundles = document.get("bundles") or {}
    runtime_external = bundles.get("runtime_character") or bundles.get("runtime_external") or {}
    runtime = document.get("runtime") or {}
    model_blend = _inside(root, model.get("blend"), "model Blend")
    model_fbx = _inside(root, model.get("fbx"), "model FBX")
    material_properties = _inside(
        root, model.get("material_properties"), "material properties"
    )
    avatar_retarget = None
    avatar_human_bone_count = 0
    if model.get("avatar_retarget"):
        avatar_retarget = _inside(root, model.get("avatar_retarget"), "Avatar sidecar")
        avatar_human_bone_count = load_avatar_sidecar(avatar_retarget).human_bone_count
    animation_directory = _inside(
        root, animations.get("directory"), "animation directory", file=False
    )
    animation_report = _inside(root, animations.get("report"), "animation report")
    marker_files: dict[str, set[str]] = {}
    if animations.get("path_audit"):
        path_audit = _inside(root, animations.get("path_audit"), "animation path audit")
        try:
            audit = json.loads(path_audit.read_text(encoding="utf-8-sig"))
        except (OSError, json.JSONDecodeError) as error:
            raise WorkspaceError(f"Cannot read animation path audit: {error}") from error
        marker_files = {
            str(marker): {Path(value).name.casefold() for value in values or []}
            for marker, values in (audit.get("marker_files") or {}).items()
        }
    attachment_records = []
    attachment_ids = set()
    for attachment in attachment_documents:
        attachment_id = str(attachment.get("id") or "")
        if not attachment_id or attachment_id in attachment_ids:
            raise WorkspaceError(f"Invalid or duplicate attachment id: {attachment_id}")
        attachment_ids.add(attachment_id)
        attachment_records.append(AttachmentRecord(
            id=attachment_id,
            display_name=str(attachment.get("display_name") or attachment_id),
            blend=_inside(root, attachment.get("blend"), f"attachment {attachment_id} Blend"),
            fbx=_inside(root, attachment.get("fbx"), f"attachment {attachment_id} FBX"),
            material_properties=_inside(
                root,
                attachment.get("material_properties"),
                f"attachment {attachment_id} material properties",
            ),
            animation_prefixes=tuple(str(value) for value in attachment.get("animation_prefixes") or []),
        ))
    try:
        report = json.loads(animation_report.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as error:
        raise WorkspaceError(f"Cannot read animation report: {error}") from error
    exports = report.get("exports") or []
    expected_count = int(report.get("exported_clip_count", len(exports)))
    failed_count = int(report.get("failed_clip_count", 0))
    if failed_count or expected_count != len(exports):
        raise WorkspaceError(
            "Animation report is not a complete successful export: "
            f"exported={expected_count} records={len(exports)} failed={failed_count}"
        )

    records = []
    seen = set()
    legacy_effect_exports = 0
    for record in exports:
        output = record.get("output")
        name = record.get("m_Name")
        if not output or not name:
            raise WorkspaceError("Animation export record has no name or output")
        basename = Path(output).name
        folded = basename.casefold()
        if folded in seen:
            raise WorkspaceError(f"Duplicate animation output basename: {basename}")
        seen.add(folded)
        source = (animation_directory / basename).resolve()
        try:
            source.relative_to(animation_directory)
        except ValueError as error:
            raise WorkspaceError(f"Animation output escapes its directory: {basename}") from error
        if not source.is_file():
            raise WorkspaceError(f"Animation file is missing: {source}")
        target_id = next((
            attachment.id
            for attachment in attachment_records
            if any(str(name).startswith(prefix) for prefix in attachment.animation_prefixes)
        ), "body")
        category = (
            "attachment" if target_id != "body" else classify_animation(str(name))
        )
        if category in {"effects", "effect_asset"}:
            legacy_effect_exports += 1
            continue
        records.append(
            AnimationRecord(
                name=str(name),
                path_id=record.get("m_PathID"),
                source=source,
                category=category,
                source_asset_file=str(record.get("source_asset_file") or ""),
                target_id=target_id,
                unresolved_features=tuple(
                    feature
                    for marker, feature in (
                        ("ik", "ik_control_rig"),
                        ("head_lookat", "lookat_solver"),
                    )
                    if folded in marker_files.get(marker, set())
                ),
            )
        )
    records.sort(key=lambda item: (item.name.casefold(), item.path_id or 0))
    category_counts = {
        category: sum(record.category == category for record in records)
        for category in ANIMATION_CATEGORY_LABELS
    }
    component_type_counts = tuple(sorted(
        ((str(name), int(count)) for name, count in
         (runtime.get("component_type_counts") or {}).items()),
        key=lambda item: item[0].casefold(),
    ))
    unresolved = runtime.get("character_unresolved_reference_count")
    support = document.get("animation_support") or {}
    return CharacterWorkspace(
        workspace_json=workspace_json,
        root=root,
        character_id=str(character.get("id") or ""),
        display_name=str(character.get("display_name") or character.get("id") or ""),
        build_id=str(character.get("build_id") or ""),
        model_blend=model_blend,
        model_fbx=model_fbx,
        material_properties=material_properties,
        avatar_retarget=avatar_retarget,
        avatar_human_bone_count=avatar_human_bone_count,
        animation_report=animation_report,
        animations=tuple(records),
        attachments=tuple(attachment_records),
        material_count=int(model.get("material_count", 0)),
        texture_count=int(model.get("texture_count", 0)),
        runtime_bundle_count=int(runtime_external.get("extracted_count", 0)),
        character_unresolved_reference_count=(int(unresolved) if unresolved is not None else None),
        timeline_binding_count=int(runtime.get("timeline_binding_count", 0)),
        component_count=int(runtime.get("component_count", 0)),
        component_type_counts=component_type_counts,
        animation_category_counts=tuple(category_counts.items()),
        excluded_effect_clip_count=(
            int(report.get("excluded_clip_count", 0)) + legacy_effect_exports
        ),
        animation_support_state=str(support.get("state") or "partial"),
        animation_supported_features=tuple(
            str(value) for value in support.get("supported") or []
        ),
        animation_preserved_unresolved=tuple(
            str(value) for value in support.get("preserved_unresolved") or []
        ),
        animation_not_reconstructed=tuple(
            str(value) for value in support.get("not_reconstructed") or []
        ),
    )


def ensure_working_blend(workspace: CharacterWorkspace, target_id: str = "body") -> Path:
    if target_id == "body":
        source = workspace.model_blend
        name = "body.blend"
    else:
        attachment = next(
            (item for item in workspace.attachments if item.id == target_id), None
        )
        if attachment is None:
            raise WorkspaceError(f"Unknown animation target: {target_id}")
        if Path(target_id).name != target_id or any(
            value in target_id for value in ("/", "\\")
        ):
            raise WorkspaceError(f"Unsafe attachment id: {target_id}")
        source = attachment.blend
        name = f"attachment_{target_id}.blend"
    directory = workspace.root / "blender"
    output = directory / name
    if output.is_file():
        return output
    directory.mkdir(parents=True, exist_ok=True)
    temporary = output.with_suffix(".blend.tmp")
    shutil.copy2(source, temporary)
    os.replace(temporary, output)
    return output


def find_importer_root(workspace_root: Path, configured: str = "") -> Path:
    if configured:
        candidate = Path(configured).expanduser().resolve()
        if (candidate / "__init__.py").is_file():
            return candidate
        raise WorkspaceError(f"RuriRipperImporter path is invalid: {candidate}")
    environment = os.environ.get("ENDFIELD_RURI_IMPORTER", "")
    if environment:
        candidate = Path(environment).expanduser().resolve()
        if (candidate / "__init__.py").is_file():
            return candidate
    bundled = Path(__file__).resolve().parent / "_vendor" / "RuriRipperImporter"
    if (bundled / "__init__.py").is_file():
        return bundled
    for directory in (workspace_root, *workspace_root.parents):
        candidate = directory / "work" / "upstream" / "RuriRipperImporter"
        if (candidate / "__init__.py").is_file():
            return candidate.resolve()
    raise WorkspaceError("RuriRipperImporter was not found; configure it in add-on preferences")
