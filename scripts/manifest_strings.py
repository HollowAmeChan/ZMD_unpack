#!/usr/bin/env python3
"""Index printable UTF-16LE strings in a decompressed manifest sample."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path


UTF16_ASCII = re.compile(rb"(?:[\x20-\x7e]\x00){4,}")


def scan(path: Path, contains: str | None) -> list[dict]:
    data = path.read_bytes()
    needle = contains.casefold() if contains else None
    results = []
    for match in UTF16_ASCII.finditer(data):
        text = match.group().decode("utf-16le")
        if needle and needle not in text.casefold():
            continue
        results.append({"offset": match.start(), "length_bytes": len(match.group()), "text": text})
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--contains")
    parser.add_argument("--json-out", type=Path)
    args = parser.parse_args()
    results = scan(args.manifest, args.contains)
    payload = json.dumps(results, ensure_ascii=False, indent=2)
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(payload + "\n", encoding="utf-8")
    else:
        print(payload)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
