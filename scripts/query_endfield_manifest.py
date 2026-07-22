#!/usr/bin/env python3
"""Query exact Bundle dependency closures from a decompressed Endfield manifest."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from endfield_manifest import Bundle, EndfieldManifest


RELATIONS = {
    "dependencies": "dependencies",
    "direct-dependencies": "direct_dependencies",
    "direct-reverse-dependencies": "direct_reverse_dependencies",
}


def bundle_dict(bundle: Bundle) -> dict:
    return {
        "index": bundle.index,
        "name": bundle.name,
        "flags": bundle.flags,
        "hash_name": f"0x{bundle.hash_name & 0xFFFFFFFFFFFFFFFF:016x}",
        "hash_version": f"0x{bundle.hash_version & 0xFFFFFFFFFFFFFFFF:016x}",
        "root_category": bundle.root_category,
    }


def build_report(
    manifest: EndfieldManifest,
    queries: list[str],
    relation: str,
    include_roots: bool = True,
) -> dict:
    roots = manifest.find_bundles(queries)
    attribute = RELATIONS[relation]
    selected_indices = set()
    root_reports = []
    for root in roots:
        relations = {
            "dependencies": list(root.dependencies),
            "direct_dependencies": list(root.direct_dependencies),
            "direct_reverse_dependencies": list(root.direct_reverse_dependencies),
        }
        selected_indices.update(getattr(root, attribute))
        if include_roots:
            selected_indices.add(root.index)
        root_reports.append({**bundle_dict(root), **relations})

    selected = [manifest.bundles[index] for index in sorted(selected_indices)]
    return {
        "schema": "endfield-manifest-bundle-query-v1",
        "manifest": {
            "version": manifest.version,
            "hash": manifest.hash,
            "perforce_cl": manifest.perforce_cl,
            "bundle_count": manifest.bundle_count,
            "asset_info_length": manifest.asset_info_length,
            "bundle_hash_length": manifest.bundle_hash_length,
            "bundle_array_length": manifest.bundle_array_length,
            "shared_data_length": manifest.shared_data_length,
        },
        "relation": relation,
        "include_roots": include_roots,
        "queries": queries,
        "roots": root_reports,
        "selected_count": len(selected),
        "selected": [bundle_dict(bundle) for bundle in selected],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path, help="Brotli-decompressed manifest binary")
    parser.add_argument("--bundle", action="append", required=True, help="exact path or basename")
    parser.add_argument("--relation", choices=sorted(RELATIONS), default="dependencies")
    parser.add_argument("--exclude-roots", action="store_true")
    parser.add_argument("--json-out", type=Path)
    parser.add_argument("--paths-out", type=Path)
    parser.add_argument(
        "--paths-format",
        choices=("basename", "manifest"),
        default="basename",
        help="basename is directly accepted by extract_vfs_files.py",
    )
    args = parser.parse_args()

    manifest = EndfieldManifest.from_path(args.manifest.resolve())
    report = build_report(
        manifest,
        args.bundle,
        args.relation,
        include_roots=not args.exclude_roots,
    )
    encoded = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(encoded, encoding="utf-8")
    else:
        print(encoded, end="")

    if args.paths_out:
        names = [item["name"] for item in report["selected"]]
        if args.paths_format == "basename":
            names = [name.rsplit("/", 1)[-1] for name in names]
        args.paths_out.parent.mkdir(parents=True, exist_ok=True)
        args.paths_out.write_text("".join(f"{name}\n" for name in names), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
