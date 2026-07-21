#!/usr/bin/env python3
"""List named PE exports and their RVA/file offsets without third-party packages."""

from __future__ import annotations

import argparse
import struct
from pathlib import Path


def u16(data: bytes, offset: int) -> int:
    return struct.unpack_from("<H", data, offset)[0]


def u32(data: bytes, offset: int) -> int:
    return struct.unpack_from("<I", data, offset)[0]


def parse(path: Path) -> list[dict]:
    data = path.read_bytes()
    if data[:2] != b"MZ":
        raise ValueError("not a DOS/PE image")
    pe = u32(data, 0x3C)
    if data[pe : pe + 4] != b"PE\0\0":
        raise ValueError("invalid PE signature")
    coff = pe + 4
    sections_count = u16(data, coff + 2)
    optional_size = u16(data, coff + 16)
    optional = coff + 20
    magic = u16(data, optional)
    if magic == 0x20B:
        directory_base = optional + 112
    elif magic == 0x10B:
        directory_base = optional + 96
    else:
        raise ValueError(f"unknown optional header magic 0x{magic:x}")
    export_rva = u32(data, directory_base)
    export_size = u32(data, directory_base + 4)
    section_base = optional + optional_size
    sections = []
    for index in range(sections_count):
        current = section_base + index * 40
        name = data[current : current + 8].split(b"\0", 1)[0].decode("ascii", "replace")
        sections.append(
            {
                "name": name,
                "virtual_size": u32(data, current + 8),
                "virtual_address": u32(data, current + 12),
                "raw_size": u32(data, current + 16),
                "raw_pointer": u32(data, current + 20),
            }
        )

    def rva_to_offset(rva: int) -> int:
        for section in sections:
            start = section["virtual_address"]
            span = max(section["virtual_size"], section["raw_size"])
            if start <= rva < start + span:
                return section["raw_pointer"] + (rva - start)
        raise ValueError(f"RVA 0x{rva:x} is not in a file-backed section")

    directory = rva_to_offset(export_rva)
    ordinal_base = u32(data, directory + 16)
    function_count = u32(data, directory + 20)
    name_count = u32(data, directory + 24)
    functions_rva = u32(data, directory + 28)
    names_rva = u32(data, directory + 32)
    ordinals_rva = u32(data, directory + 36)
    functions = rva_to_offset(functions_rva)
    names = rva_to_offset(names_rva)
    ordinals = rva_to_offset(ordinals_rva)
    exports = []
    for index in range(name_count):
        name_rva = u32(data, names + index * 4)
        name_offset = rva_to_offset(name_rva)
        end = data.find(b"\0", name_offset)
        name = data[name_offset:end].decode("ascii", "replace")
        ordinal_index = u16(data, ordinals + index * 2)
        if ordinal_index >= function_count:
            continue
        rva = u32(data, functions + ordinal_index * 4)
        forwarder = None
        file_offset = None
        if export_rva <= rva < export_rva + export_size:
            forwarder_offset = rva_to_offset(rva)
            end = data.find(b"\0", forwarder_offset)
            forwarder = data[forwarder_offset:end].decode("ascii", "replace")
        else:
            file_offset = rva_to_offset(rva)
        exports.append(
            {
                "name": name,
                "ordinal": ordinal_base + ordinal_index,
                "rva": rva,
                "file_offset": file_offset,
                "forwarder": forwarder,
            }
        )
    return sorted(exports, key=lambda item: item["name"].casefold())


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pe", type=Path)
    parser.add_argument("--contains")
    args = parser.parse_args()
    needle = args.contains.casefold() if args.contains else None
    for item in parse(args.pe):
        if needle and needle not in item["name"].casefold():
            continue
        offset = "-" if item["file_offset"] is None else f"0x{item['file_offset']:x}"
        suffix = "" if item["forwarder"] is None else f"\tforwarder={item['forwarder']}"
        print(f"{item['name']}\tordinal={item['ordinal']}\trva=0x{item['rva']:x}\toffset={offset}{suffix}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
