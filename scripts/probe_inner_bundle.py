#!/usr/bin/env python3
"""Collect signatures and readable Unity asset references from a custom .ab."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path


MAGICS = {
    "UnityFS": b"UnityFS",
    "UnityRaw": b"UnityRaw",
    "UnityWeb": b"UnityWeb",
    "gzip": b"\x1f\x8b",
    "zstd": b"\x28\xb5\x2f\xfd",
    "lz4_frame": b"\x04\x22\x4d\x18",
}
ASCII_RUN = re.compile(rb"[ -~]{4,}")
CAB_REF = re.compile(rb"archive:/CAB-[A-Za-z0-9_-]+")
EXT_REF = re.compile(rb"[A-Za-z0-9_./-]{3,}\.(?:prefab|asset|anim|controller|mat|resS)")


def _offsets(data: bytes, needle: bytes) -> list[int]:
    result = []
    cursor = 0
    while True:
        cursor = data.find(needle, cursor)
        if cursor < 0:
            return result
        result.append(cursor)
        cursor += max(1, len(needle))


def probe(path: Path, max_strings: int = 200) -> dict:
    data = path.read_bytes()
    strings = []
    for match in ASCII_RUN.finditer(data):
        text = match.group().decode("ascii", "replace")
        if "archive:/CAB-" in text or ".resS" in text or any(
            suffix in text for suffix in (".prefab", ".asset", ".anim", ".controller", ".mat")
        ):
            strings.append({"offset": match.start(), "text": text})
            if len(strings) >= max_strings:
                break
    return {
        "path": str(path),
        "size": len(data),
        "prefix_hex": data[:64].hex(" "),
        "magic_offsets": {name: _offsets(data, needle)[:32] for name, needle in MAGICS.items()},
        "cab_refs": sorted({match.group().decode("ascii", "replace") for match in CAB_REF.finditer(data)}),
        "extension_refs": sorted({match.group().decode("ascii", "replace") for match in EXT_REF.finditer(data)})[:max_strings],
        "readable_asset_strings": strings,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    parser.add_argument("--max-strings", type=int, default=200)
    parser.add_argument("--json-out", type=Path)
    args = parser.parse_args()
    if args.max_strings <= 0:
        parser.error("--max-strings must be positive")
    payload = json.dumps(probe(args.bundle.resolve(), args.max_strings), ensure_ascii=False, indent=2) + "\n"
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(payload, encoding="utf-8")
    else:
        print(payload, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
