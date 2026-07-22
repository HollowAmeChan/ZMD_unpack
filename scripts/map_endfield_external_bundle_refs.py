#!/usr/bin/env python3
"""Map unresolved CAB references to bundles using real CAB index records."""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--graph-report", type=Path, required=True)
    parser.add_argument("--cab-index", type=Path, action="append", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--bundle-list", type=Path, required=True)
    args = parser.parse_args()

    graph = json.loads(args.graph_report.read_text(encoding="utf-8-sig"))
    requested = {
        str(item["external_asset_file"]).casefold()
        for item in graph.get("unresolved_external_assets", [])
        if item.get("external_asset_file")
    }
    by_cab: dict[str, set[str]] = {cab: set() for cab in requested}
    indexed_files = 0
    for index_path in args.cab_index:
        index = json.loads(index_path.read_text(encoding="utf-8-sig"))
        for asset_file in index.get("asset_files", []):
            indexed_files += 1
            cab = str(asset_file.get("cab", "")).casefold()
            if cab not in requested:
                continue
            name = Path(str(asset_file.get("bundle", ""))).name
            if name:
                by_cab[cab].add(name)

    selected = sorted({name for names in by_cab.values() for name in names})
    report = {
        "schema": "endfield-external-bundle-map-v1",
        "graph_report": str(args.graph_report.resolve()),
        "cab_indexes": [str(path.resolve()) for path in args.cab_index],
        "indexed_asset_file_count": indexed_files,
        "requested_cab_count": len(requested),
        "matched_cab_count": sum(bool(names) for names in by_cab.values()),
        "missing_cabs": sorted(cab for cab, names in by_cab.items() if not names),
        "cab_to_bundles": {
            cab: sorted(names) for cab, names in sorted(by_cab.items())
        },
        "selected_bundle_count": len(selected),
        "selected_bundles": selected,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    args.bundle_list.parent.mkdir(parents=True, exist_ok=True)
    args.bundle_list.write_text("".join(f"{name}\n" for name in selected), encoding="utf-8")
    print(
        f"requested_cabs={len(requested)} matched_cabs={report['matched_cab_count']} "
        f"bundles={len(selected)} output={args.output.resolve()}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
