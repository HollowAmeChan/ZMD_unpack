#!/usr/bin/env python3
"""Open an Endfield character workspace in an interactive Blender session."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import sys

import bpy


def parse_args() -> argparse.Namespace:
    arguments = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", required=True)
    parser.add_argument("--addon-parent", required=True)
    parser.add_argument("--importer-root", required=True)
    return parser.parse_args(arguments)


def main() -> None:
    args = parse_args()
    workspace_path = Path(args.workspace).expanduser().resolve()
    addon_parent = Path(args.addon_parent).expanduser().resolve()
    importer_root = Path(args.importer_root).expanduser().resolve()
    if not workspace_path.is_file():
        raise RuntimeError(f"Workspace does not exist: {workspace_path}")
    if not (addon_parent / "endfield_character_workspace" / "__init__.py").is_file():
        raise RuntimeError(f"Endfield Blender add-on was not found: {addon_parent}")
    if not (importer_root / "__init__.py").is_file():
        raise RuntimeError(f"RuriRipperImporter was not found: {importer_root}")

    os.environ["ENDFIELD_RURI_IMPORTER"] = str(importer_root)
    sys.path.insert(0, str(addon_parent))
    import endfield_character_workspace as addon
    from endfield_character_workspace.workspace import ensure_working_blend, load_workspace

    workspace = load_workspace(workspace_path)
    bpy.ops.wm.open_mainfile(filepath=str(ensure_working_blend(workspace)))
    if not hasattr(bpy.types.Scene, "endfield_workspace"):
        addon.register()
    entry = bpy.context.preferences.addons.get(addon.__package__)
    if entry is not None:
        entry.preferences.recent_workspace = str(workspace.workspace_json)
    state = bpy.context.scene.endfield_workspace
    state.workspace_path = str(workspace.workspace_json)
    state.status = (
        f"Opened {workspace.display_name}: {len(workspace.animations)} character actions"
    )
    print(f"Endfield workspace ready: {workspace.workspace_json}")


if __name__ == "__main__":
    main()
