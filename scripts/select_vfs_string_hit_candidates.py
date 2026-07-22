#!/usr/bin/env python3
"""Turn VFS string-hit JSON into a deterministic logical-file selection."""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path


REQUIRED_FIELDS = {"file", "file_length", "match"}


def summarize_hits(records: list[dict]) -> list[dict]:
    grouped: dict[str, list[dict]] = defaultdict(list)
    lengths: dict[str, int] = {}
    for index, record in enumerate(records):
        missing = REQUIRED_FIELDS - record.keys()
        if missing:
            raise ValueError(f"hit {index} is missing fields: {', '.join(sorted(missing))}")
        logical_path = str(record["file"]).replace("\\", "/")
        length = int(record["file_length"])
        if logical_path in lengths and lengths[logical_path] != length:
            raise ValueError(f"conflicting lengths for {logical_path}")
        lengths[logical_path] = length
        grouped[logical_path].append(record)

    return [
        {
            "file": logical_path,
            "file_length": lengths[logical_path],
            "hit_count": len(grouped[logical_path]),
            "unique_matches": sorted({str(hit["match"]) for hit in grouped[logical_path]}),
        }
        for logical_path in sorted(grouped, key=str.casefold)
    ]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hits", type=Path, required=True)
    parser.add_argument("--names", type=Path, required=True)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()

    payload = json.loads(args.hits.read_text(encoding="utf-8-sig"))
    if not isinstance(payload, list):
        raise ValueError("hit report must contain a JSON array")
    files = summarize_hits(payload)

    args.names.parent.mkdir(parents=True, exist_ok=True)
    args.names.write_text(
        "# Generated from VFS string hits; one exact logical path per line.\n"
        + "".join(f"{item['file']}\n" for item in files),
        encoding="utf-8",
    )

    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(
            json.dumps(
                {
                    "schema": "endfield-vfs-string-hit-candidates-v1",
                    "source": str(args.hits.resolve()),
                    "hit_count": len(payload),
                    "file_count": len(files),
                    "total_bytes": sum(item["file_length"] for item in files),
                    "files": files,
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )

    print(
        f"hits={len(payload)} files={len(files)} "
        f"bytes={sum(item['file_length'] for item in files)} names={args.names.resolve()}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
