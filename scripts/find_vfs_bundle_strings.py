#!/usr/bin/env python3
"""Map plaintext string hits in VFS CHK files back to logical Bundle records."""

from __future__ import annotations

import argparse
import bisect
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from endfield_vfs import chacha20, parse_blc_v4


def load_patterns(values: list[str], pattern_file: Path | None) -> list[str]:
    patterns = list(values)
    if pattern_file:
        patterns.extend(
            line.strip()
            for line in pattern_file.read_text(encoding="utf-8-sig").splitlines()
            if line.strip() and not line.lstrip().startswith("#")
        )
    return sorted(set(patterns), key=str.casefold)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vfs", type=Path, required=True)
    parser.add_argument("--group", required=True, help="VFS group hash, for example 7064D8E2")
    parser.add_argument("--pattern", action="append", default=[])
    parser.add_argument("--patterns-file", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    patterns = load_patterns(args.pattern, args.patterns_file)
    if not patterns:
        parser.error("at least one --pattern or --patterns-file entry is required")

    group = args.vfs.resolve() / args.group.upper()
    blc_path = group / f"{group.name}.blc"
    raw = blc_path.read_bytes()
    records_by_chunk: dict[str, list[dict]] = {}

    def visitor(record: dict) -> None:
        records_by_chunk.setdefault(record["chunk_md5"], []).append(record)

    parse_blc_v4(chacha20(raw[12:], raw[:12]), sample_limit=0, file_visitor=visitor)
    starts_by_chunk = {}
    for chunk, records in records_by_chunk.items():
        records.sort(key=lambda record: record["offset"])
        starts_by_chunk[chunk] = [record["offset"] for record in records]

    with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".txt", delete=False) as stream:
        pattern_path = Path(stream.name)
        # ripgrep treats a blank pattern-file line as an empty-string pattern,
        # which would report nearly every Bundle. Do not write a trailing line.
        stream.write("\n".join(patterns))

    command = [
        "rg", "--json", "--text", "--ignore-case", "--fixed-strings", "--only-matching",
        "-f", str(pattern_path), "-g", "*.chk", str(group),
    ]
    process = subprocess.Popen(command, stdout=subprocess.PIPE, text=True, encoding="utf-8")
    hits = []
    seen = set()
    assert process.stdout is not None
    try:
        for line in process.stdout:
            message = json.loads(line)
            if message.get("type") != "match":
                continue
            data = message["data"]
            chk = Path(data["path"]["text"])
            chunk_md5 = chk.stem.upper()
            records = records_by_chunk.get(chunk_md5)
            if not records:
                continue
            starts = starts_by_chunk[chunk_md5]
            line_offset = data["absolute_offset"]
            for submatch in data["submatches"]:
                position = line_offset + submatch["start"]
                index = bisect.bisect_right(starts, position) - 1
                if index < 0:
                    continue
                record = records[index]
                local = position - record["offset"]
                if local < 0 or local >= record["length"]:
                    continue
                match = submatch["match"]["text"]
                key = (record["name"], position, match.casefold())
                if key in seen:
                    continue
                seen.add(key)
                hits.append({
                    "chunk": chunk_md5,
                    "chk": str(chk),
                    "file": record["name"],
                    "file_offset": record["offset"],
                    "file_length": record["length"],
                    "local_offset": local,
                    "match": match,
                })
    finally:
        pattern_path.unlink(missing_ok=True)

    if process.wait() not in (0, 1):
        raise SystemExit(f"rg failed with exit code {process.returncode}")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(hits, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"patterns={len(patterns)} hits={len(hits)} files={len({hit['file'] for hit in hits})} output={args.output.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
