#!/usr/bin/env python3
"""Compare AnimationClip names from an old inventory and a current export report."""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def load_inventory_names(path: Path) -> set[str]:
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    return {entry["name"] for entry in data.get("entries", [])}


def load_export_names(path: Path) -> set[str]:
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    return {entry["m_Name"] for entry in data.get("exports", [])}


def duplicate_aliases(names: set[str]) -> dict[str, str]:
    return {
        name: name[:-2]
        for name in names
        if name.endswith("_1") and name[:-2] in names
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inventory", type=Path, required=True)
    parser.add_argument("--export-report", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    old_names = load_inventory_names(args.inventory)
    current_names = load_export_names(args.export_report)
    aliases = duplicate_aliases(old_names)
    canonical_old = {aliases.get(name, name) for name in old_names}
    intersection = canonical_old & current_names
    report = {
        "inventory": str(args.inventory.resolve()),
        "export_report": str(args.export_report.resolve()),
        "old_name_count": len(old_names),
        "old_duplicate_alias_count": len(aliases),
        "old_canonical_name_count": len(canonical_old),
        "current_name_count": len(current_names),
        "intersection_count": len(intersection),
        "missing_from_current_count": len(canonical_old - current_names),
        "current_only_count": len(current_names - canonical_old),
        "old_duplicate_aliases": dict(sorted(aliases.items())),
        "intersection": sorted(intersection),
        "missing_from_current": sorted(canonical_old - current_names),
        "current_only": sorted(current_names - canonical_old),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(
        f"old={len(old_names)} canonical={len(canonical_old)} current={len(current_names)} "
        f"intersection={len(intersection)} missing={len(canonical_old - current_names)} "
        f"current_only={len(current_names - canonical_old)} output={args.output.resolve()}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
