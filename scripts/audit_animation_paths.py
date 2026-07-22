#!/usr/bin/env python3
"""Audit semantic path coverage and invalid values in exported Unity YAML animations."""

from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path


MARKERS = {
    "ik": r"IK_Root|IK_Weapon|IK_",
    "twist": r"twist",
    "head_lookat": r"Head_Lookat",
    "eye_or_jaw": r"/(eye|jaw)|face_(eye|jaw)",
    "brow": r"brow",
    "hair": r"hair",
    "tail": r"tail",
    "cloth": r"cloth|skirt|dress",
}
UNKNOWN_PATH = r"^    path: path_[0-9]+$"
NONFINITE_VALUE = r":\s*(?:NaN|[-+]?Infinity)(?=\s|,|})"


def matching_files(root: Path, pattern: str, *, pcre2: bool = False) -> list[str]:
    command = ["rg", "-l", "-i", "--glob", "*.anim"]
    if pcre2:
        command.append("--pcre2")
    command.extend([pattern, str(root)])
    process = subprocess.run(command, capture_output=True, text=True, encoding="utf-8")
    if process.returncode not in (0, 1):
        raise RuntimeError(process.stderr.strip() or f"rg failed with exit code {process.returncode}")
    return sorted(line for line in process.stdout.splitlines() if line)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    root = args.root.resolve()
    animations = sorted(root.rglob("*.anim"))
    marker_files = {name: matching_files(root, pattern) for name, pattern in MARKERS.items()}
    unknown = matching_files(root, UNKNOWN_PATH)
    nonfinite = matching_files(root, NONFINITE_VALUE, pcre2=True)
    report = {
        "schema": "endfield-animation-path-audit-v2",
        "root": str(root),
        "animation_file_count": len(animations),
        "unknown_path_file_count": len(unknown),
        "nonfinite_value_file_count": len(nonfinite),
        "marker_file_counts": {name: len(files) for name, files in marker_files.items()},
        "marker_files": {
            name: [Path(path).name for path in files]
            for name, files in marker_files.items()
        },
        "unknown_path_files": unknown,
        "nonfinite_value_files": nonfinite,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(
        f"animations={len(animations)} unknown={len(unknown)} nonfinite={len(nonfinite)} "
        f"output={args.output.resolve()}"
    )
    return 1 if unknown or nonfinite else 0


if __name__ == "__main__":
    raise SystemExit(main())
