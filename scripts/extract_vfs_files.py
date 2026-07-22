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


def discover_group_names(vfs: Path) -> list[str]:
    return sorted(
        directory.name
        for directory in vfs.iterdir()
        if directory.is_dir() and (directory / f"{directory.name}.blc").is_file()
    )


def resolve_group_path(vfs: Path, name: str) -> Path:
    direct = vfs / name
    if direct.is_dir():
        return direct
    matches = [item for item in vfs.iterdir() if item.is_dir() and item.name.casefold() == name.casefold()]
    if len(matches) != 1:
        raise FileNotFoundError(f"VFS group directory not found or ambiguous: {name}")
    return matches[0]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vfs", type=Path, required=True)
    group_selection = parser.add_mutually_exclusive_group(required=True)
    group_selection.add_argument("--group", action="append")
    group_selection.add_argument("--all-groups", action="store_true")
    parser.add_argument("--names", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--preserve-paths", action="store_true")
    parser.add_argument("--require-all", action="store_true")
    args = parser.parse_args()

    wanted = load_wanted(args.names)
    wanted_basenames = {name for name in wanted if "/" not in name}
    vfs = args.vfs.resolve()
    group_names = discover_group_names(vfs) if args.all_groups else args.group
    records = []
    index_files_seen = 0
    for group_name in group_names:
        group = resolve_group_path(vfs, group_name)
        blc_path = group / f"{group.name}.blc"
        blc = blc_path.read_bytes()
        version = struct.unpack_from("<I", blc, 0)[0]

        def visitor(record: dict) -> None:
            normalized = record["name"].replace("\\", "/")
            if normalized in wanted or Path(normalized).name in wanted_basenames:
                records.append({**record, "group": group.name, "vfs_version": version})

        index = parse_blc_v4(
            chacha20(blc[12:], blc[:12]), sample_limit=0, file_visitor=visitor
        )
        index_files_seen += index["files_seen"]

    args.output.mkdir(parents=True, exist_ok=True)
    results = []
    outputs: dict[Path, str] = {}
    for record in records:
        group = vfs / record["group"]
        chk = group / f"{record['chunk_md5']}.chk"
        with chk.open("rb") as stream:
            stream.seek(record["offset"])
            data = stream.read(record["length"])
        if record["use_encrypt"]:
            data = chacha20(
                data, struct.pack("<IQ", record["vfs_version"], record["iv_seed"])
            )
        digest = hashlib.md5(data).hexdigest().upper()
        if digest != record["data_md5"]:
            raise RuntimeError(f"MD5 mismatch for {record['name']}: {digest} != {record['data_md5']}")
        relative = Path(record["name"]) if args.preserve_paths else Path(record["name"]).name
        target = args.output / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        previous_digest = outputs.get(target)
        if previous_digest is not None and previous_digest != digest:
            raise RuntimeError(
                f"conflicting VFS files map to {target}: {previous_digest} != {digest}"
            )
        if previous_digest is None:
            target.write_bytes(data)
            outputs[target] = digest
        results.append({**record, "output": str(target), "decoded_md5": digest})

    matched = set()
    for record in records:
        normalized = record["name"].replace("\\", "/")
        basename = Path(normalized).name
        if normalized in wanted:
            matched.add(normalized)
        if basename in wanted_basenames:
            matched.add(basename)
    missing = sorted(wanted - matched)
    report = args.output / "extract_report.json"
    report.write_text(json.dumps({
        "requested": sorted(wanted),
        "groups": group_names,
        "index_files_seen": index_files_seen,
        "unique_outputs": len(outputs),
        "missing": missing,
        "files": results,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print(
        f"requested={len(wanted)} matched={len(matched)} unique_outputs={len(outputs)} "
        f"missing={len(missing)} report={report.resolve()}"
    )
    if args.require_all and missing:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
