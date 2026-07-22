"""Read and validate an Endfield character extraction workspace."""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path


class WorkspaceError(RuntimeError):
    pass


@dataclass(frozen=True)
class AnimationRecord:
    name: str
    path_id: int | None
    source: Path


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
    animation_report: Path
    animations: tuple[AnimationRecord, ...]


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
    model_blend = _inside(root, model.get("blend"), "model Blend")
    model_fbx = _inside(root, model.get("fbx"), "model FBX")
    material_properties = _inside(
        root, model.get("material_properties"), "material properties"
    )
    animation_directory = _inside(
        root, animations.get("directory"), "animation directory", file=False
    )
    animation_report = _inside(root, animations.get("report"), "animation report")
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
        records.append(
            AnimationRecord(
                name=str(name),
                path_id=record.get("m_PathID"),
                source=source,
            )
        )
    records.sort(key=lambda item: (item.name.casefold(), item.path_id or 0))
    return CharacterWorkspace(
        workspace_json=workspace_json,
        root=root,
        character_id=str(character.get("id") or ""),
        display_name=str(character.get("display_name") or character.get("id") or ""),
        build_id=str(character.get("build_id") or ""),
        model_blend=model_blend,
        model_fbx=model_fbx,
        material_properties=material_properties,
        animation_report=animation_report,
        animations=tuple(records),
    )


def find_importer_root(workspace_root: Path, configured: str = "") -> Path:
    if configured:
        candidate = Path(configured).expanduser().resolve()
        if (candidate / "__init__.py").is_file():
            return candidate
        raise WorkspaceError(f"RuriRipperImporter path is invalid: {candidate}")
    for directory in (workspace_root, *workspace_root.parents):
        candidate = directory / "work" / "upstream" / "RuriRipperImporter"
        if (candidate / "__init__.py").is_file():
            return candidate.resolve()
    raise WorkspaceError("RuriRipperImporter was not found; configure it in add-on preferences")
