#!/usr/bin/env python3
"""Inventory Unity YAML AnimationClip files from an extracted project tree."""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from pathlib import Path


NAME_RE = re.compile(r"^\s*m_Name:\s*(.*?)\s*$", re.MULTILINE)


def read_clip_name(path: Path) -> str:
    text = path.read_text(encoding="utf-8-sig", errors="replace")
    match = NAME_RE.search(text[:65536])
    return match.group(1).strip(" \"'") if match else path.stem


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="Unity project or extracted asset directory")
    parser.add_argument("--output", type=Path, required=True, help="JSON report path")
    args = parser.parse_args()

    root = args.root.resolve()
    entries = []
    for path in sorted(root.rglob("*.anim")):
        relative = path.relative_to(root).as_posix()
        entries.append({"name": read_clip_name(path), "path": relative, "bytes": path.stat().st_size})

    names = Counter(entry["name"] for entry in entries)
    report = {
        "root": str(root),
        "clip_file_count": len(entries),
        "unique_name_count": len(names),
        "duplicate_names": dict(sorted((name, count) for name, count in names.items() if count > 1)),
        "entries": entries,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"clips={len(entries)} unique_names={len(names)} output={args.output.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
