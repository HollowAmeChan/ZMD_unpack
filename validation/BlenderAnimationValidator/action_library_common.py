"""Pure helpers shared by Endfield Blender action-library tools."""

from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path


def classify_clip(transform_channel_count, float_channel_count, match_ratio):
    if transform_channel_count <= 0:
        return "float_only" if float_channel_count > 0 else "empty"
    if match_ratio >= 0.90:
        return "body_compatible"
    if match_ratio > 0.0:
        return "partial_match"
    return "external_rig"


def safe_action_stem(source, limit=180):
    stem = Path(source).stem
    safe = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", stem).rstrip(" .")
    if not safe:
        safe = "action"
    if len(safe) <= limit:
        return safe
    digest = hashlib.sha256(stem.encode("utf-8")).hexdigest()[:12]
    return f"{safe[: limit - len(digest) - 1]}_{digest}"


def collect_animation_requests(animation_root, export_report_path=None):
    root = Path(animation_root).resolve()
    if not root.is_dir():
        raise ValueError(f"Animation root is not a directory: {root}")

    if not export_report_path:
        return [
            {
                "source": str(path.resolve()),
                "expected_name": None,
                "path_id": None,
                "source_asset_file": None,
                "source_bundle": None,
            }
            for path in sorted(root.rglob("*.anim"), key=lambda item: str(item).casefold())
        ]

    with open(export_report_path, "r", encoding="utf-8-sig") as stream:
        report = json.load(stream)
    exports = report.get("exports") or []
    exported_count = int(report.get("exported_clip_count", len(exports)))
    failed_count = int(report.get("failed_clip_count", 0))
    if failed_count != 0 or exported_count != len(exports):
        raise ValueError(
            "Animation export report is not a complete successful export: "
            f"exported={exported_count} records={len(exports)} failed={failed_count}"
        )

    requests = []
    seen = set()
    for record in exports:
        original = record.get("output")
        if not original:
            raise ValueError("Animation export record has no output path")
        basename = os.path.basename(original)
        folded = basename.casefold()
        if folded in seen:
            raise ValueError(f"Duplicate animation output basename: {basename}")
        seen.add(folded)
        source = root / basename
        if not source.is_file():
            raise ValueError(f"Animation export is missing from the selected root: {source}")
        requests.append(
            {
                "source": str(source.resolve()),
                "expected_name": record.get("m_Name"),
                "path_id": record.get("m_PathID"),
                "source_asset_file": record.get("source_asset_file"),
                "source_bundle": record.get("source_bundle"),
            }
        )
    return requests
