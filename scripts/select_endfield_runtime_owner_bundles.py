#!/usr/bin/env python3
"""Select owner bundles that seed a character-scoped runtime reference closure."""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--graph-report", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--bundle-list", type=Path, required=True)
    args = parser.parse_args()

    graph = json.loads(args.graph_report.read_text(encoding="utf-8-sig"))
    references = graph.get("character_unresolved_references", [])
    by_bundle: dict[str, dict] = {}
    for reference in references:
        owner = reference.get("owner") or {}
        source = str(owner.get("source_bundle") or "")
        bundle = Path(source).name
        if not bundle:
            continue
        record = by_bundle.setdefault(bundle.casefold(), {
            "bundle": bundle,
            "reference_count": 0,
            "owners": set(),
            "external_cabs": set(),
        })
        record["reference_count"] += 1
        if owner.get("name"):
            record["owners"].add(str(owner["name"]))
        if reference.get("external_asset_file"):
            record["external_cabs"].add(str(reference["external_asset_file"]))

    records = [{
        "bundle": record["bundle"],
        "reference_count": record["reference_count"],
        "owners": sorted(record["owners"], key=str.casefold),
        "external_cabs": sorted(record["external_cabs"], key=str.casefold),
    } for _, record in sorted(by_bundle.items())]
    selected = [record["bundle"] for record in records]
    report = {
        "schema": "endfield-runtime-owner-bundles-v1",
        "graph_report": str(args.graph_report.resolve()),
        "character_unresolved_reference_count": len(references),
        "selected_bundle_count": len(selected),
        "selected_bundles": selected,
        "owners": records,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    args.bundle_list.parent.mkdir(parents=True, exist_ok=True)
    args.bundle_list.write_text("".join(f"{name}\n" for name in selected), encoding="utf-8")
    print(
        f"references={len(references)} bundles={len(selected)} "
        f"output={args.output.resolve()}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
