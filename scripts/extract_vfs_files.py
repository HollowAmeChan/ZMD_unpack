#!/usr/bin/env python3
"""Extract exact logical VFS files listed in a newline-delimited selection."""

from __future__ import annotations

import argparse
import hashlib
import json
import struct
from pathlib import Path

from endfield_vfs import chacha20, parse_blc_v4


def load_wanted(path: Path) -> set[str]:
    return {
        line.strip().replace("\\", "/")
        for line in path.read_text(encoding="utf-8-sig").splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vfs", type=Path, required=True)
    parser.add_argument("--group", required=True)
    parser.add_argument("--names", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--preserve-paths", action="store_true")
    args = parser.parse_args()

    wanted = load_wanted(args.names)
    wanted_basenames = {name for name in wanted if "/" not in name}
    group = args.vfs.resolve() / args.group.upper()
    blc_path = group / f"{group.name}.blc"
    blc = blc_path.read_bytes()
    version = struct.unpack_from("<I", blc, 0)[0]
    records = []

    def visitor(record: dict) -> None:
        normalized = record["name"].replace("\\", "/")
        if normalized in wanted or Path(normalized).name in wanted_basenames:
            records.append(record)

    index = parse_blc_v4(chacha20(blc[12:], blc[:12]), sample_limit=0, file_visitor=visitor)
    args.output.mkdir(parents=True, exist_ok=True)
    results = []
    for record in records:
        chk = group / f"{record['chunk_md5']}.chk"
        with chk.open("rb") as stream:
            stream.seek(record["offset"])
            data = stream.read(record["length"])
        if record["use_encrypt"]:
            data = chacha20(data, struct.pack("<IQ", version, record["iv_seed"]))
        digest = hashlib.md5(data).hexdigest().upper()
        if digest != record["data_md5"]:
            raise RuntimeError(f"MD5 mismatch for {record['name']}: {digest} != {record['data_md5']}")
        relative = Path(record["name"]) if args.preserve_paths else Path(record["name"]).name
        target = args.output / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        results.append({**record, "output": str(target), "decoded_md5": digest})

    report = args.output / "extract_report.json"
    report.write_text(json.dumps({
        "requested": sorted(wanted),
        "index_files_seen": index["files_seen"],
        "files": results,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"requested={len(wanted)} extracted={len(results)} report={report.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
