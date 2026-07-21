#!/usr/bin/env python3
"""List VFS file records without reading CHK payloads.

This is the planning half of ``endfield_vfs.py``: it decrypts and parses the
versioned BLC index, then prints selected virtual paths and lengths. It never
creates output files and never touches payload bytes, which makes it suitable
for selecting a small animation/bundle sample before extraction.
"""

from __future__ import annotations

import argparse
import json
import struct
from pathlib import Path

from endfield_vfs import chacha20, parse_blc_v4


def list_entries(
    vfs: Path,
    group_name: str,
    contains: str | None = None,
    min_length: int = 0,
    max_length: int | None = None,
) -> list[dict]:
    group = vfs / group_name
    blc_path = group / f"{group_name}.blc"
    data = blc_path.read_bytes()
    if len(data) < 12:
        raise ValueError(f"short BLC header: {blc_path}")
    needle = contains.casefold() if contains else None
    selected: list[dict] = []

    def visitor(record: dict) -> None:
        name = record["name"]
        length = int(record["length"])
        if needle and needle not in name.casefold():
            return
        if length < min_length:
            return
        if max_length is not None and length > max_length:
            return
        selected.append({"group": group_name, **record})

    parse_blc_v4(chacha20(data[12:], data[:12]), sample_limit=0, file_visitor=visitor)
    return sorted(selected, key=lambda item: (-item["length"], item["name"]))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("vfs", type=Path)
    parser.add_argument("--group", required=True)
    parser.add_argument("--path-contains")
    parser.add_argument("--min-length", type=int, default=0)
    parser.add_argument("--max-length", type=int)
    parser.add_argument("--limit", type=int, default=100)
    parser.add_argument("--json-out", type=Path)
    args = parser.parse_args()
    if args.limit <= 0:
        parser.error("--limit must be positive")
    entries = list_entries(
        args.vfs.resolve(),
        args.group.upper(),
        args.path_contains,
        args.min_length,
        args.max_length,
    )[: args.limit]
    encoded = json.dumps(entries, ensure_ascii=False, indent=2) + "\n"
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(encoded, encoding="utf-8")
    else:
        print(encoded, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
