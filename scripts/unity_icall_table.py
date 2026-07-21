#!/usr/bin/env python3
"""Recover Unity internal-call name/function tables from a PE image.

The custom Endfield UnityPlayer keeps a table of pointers to strings followed by
native function pointers. This script locates the table by a stable string (rather
than a version-specific raw offset), then emits name, VA, RVA, and file-offset data.
"""

from __future__ import annotations

import argparse
import json
import struct
from dataclasses import dataclass
from pathlib import Path


def u16(data: bytes, offset: int) -> int:
    return struct.unpack_from("<H", data, offset)[0]


def u32(data: bytes, offset: int) -> int:
    return struct.unpack_from("<I", data, offset)[0]


def u64(data: bytes, offset: int) -> int:
    return struct.unpack_from("<Q", data, offset)[0]


@dataclass(frozen=True)
class Section:
    name: str
    virtual_size: int
    virtual_address: int
    raw_size: int
    raw_pointer: int
    characteristics: int

    @property
    def executable(self) -> bool:
        return bool(self.characteristics & 0x20000000)


class PeImage:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.data = path.read_bytes()
        if self.data[:2] != b"MZ":
            raise ValueError("not a DOS/PE image")
        pe = u32(self.data, 0x3C)
        if self.data[pe : pe + 4] != b"PE\0\0":
            raise ValueError("invalid PE signature")
        coff = pe + 4
        count = u16(self.data, coff + 2)
        optional_size = u16(self.data, coff + 16)
        optional = coff + 20
        magic = u16(self.data, optional)
        if magic == 0x20B:
            self.image_base = struct.unpack_from("<Q", self.data, optional + 24)[0]
        elif magic == 0x10B:
            self.image_base = u32(self.data, optional + 28)
        else:
            raise ValueError(f"unknown optional header magic 0x{magic:x}")
        section_base = optional + optional_size
        self.sections = []
        for index in range(count):
            current = section_base + index * 40
            name = self.data[current : current + 8].split(b"\0", 1)[0].decode("ascii", "replace")
            self.sections.append(
                Section(
                    name,
                    u32(self.data, current + 8),
                    u32(self.data, current + 12),
                    u32(self.data, current + 16),
                    u32(self.data, current + 20),
                    u32(self.data, current + 36),
                )
            )

    def rva_to_offset(self, rva: int) -> int:
        for section in self.sections:
            span = max(section.virtual_size, section.raw_size)
            if section.virtual_address <= rva < section.virtual_address + span:
                offset = section.raw_pointer + rva - section.virtual_address
                if offset >= len(self.data):
                    break
                return offset
        raise ValueError(f"RVA 0x{rva:x} is not file-backed")

    def va_to_rva(self, value: int) -> int | None:
        rva = value - self.image_base
        return rva if 0 <= rva < 0x80000000 else None

    def va_to_offset(self, value: int) -> int | None:
        rva = self.va_to_rva(value)
        if rva is None:
            return None
        try:
            return self.rva_to_offset(rva)
        except ValueError:
            return None

    def is_executable_va(self, value: int) -> bool:
        rva = self.va_to_rva(value)
        if rva is None:
            return False
        return any(
            section.executable
            and section.virtual_address <= rva < section.virtual_address + max(section.virtual_size, section.raw_size)
            for section in self.sections
        )

    def ascii_at_va(self, value: int) -> str | None:
        offset = self.va_to_offset(value)
        if offset is None:
            return None
        end = self.data.find(b"\0", offset)
        if end < 0:
            return None
        raw = self.data[offset:end]
        if not raw or len(raw) > 512 or any(byte < 0x20 or byte > 0x7E for byte in raw):
            return None
        return raw.decode("ascii")


def locate_tables(image: PeImage, needle: str) -> list[dict]:
    marker = needle.encode("ascii") + b"\0"
    candidates: list[dict] = []
    for string_offset in range(len(image.data)):
        if not image.data.startswith(marker, string_offset):
            continue
        try:
            string_rva = next(
                section.virtual_address + string_offset - section.raw_pointer
                for section in image.sections
                if section.raw_pointer <= string_offset < section.raw_pointer + section.raw_size
            )
        except StopIteration:
            continue
        pointer_bytes = struct.pack("<Q", image.image_base + string_rva)
        search_from = 0
        while True:
            pointer_offset = image.data.find(pointer_bytes, search_from)
            if pointer_offset < 0:
                break
            search_from = pointer_offset + 1

            def name_at(offset: int) -> str | None:
                if offset < 0 or offset + 8 > len(image.data):
                    return None
                value = u64(image.data, offset)
                text = image.ascii_at_va(value)
                return text if text and "::" in text else None

            start = pointer_offset
            while name_at(start - 8) is not None:
                start -= 8
            end = start
            names: list[str] = []
            while True:
                text = name_at(end)
                if text is None:
                    break
                names.append(text)
                end += 8
            if len(names) < 4:
                continue
            functions: list[dict] = []
            function_offset = end
            for index, name in enumerate(names):
                if function_offset + 8 > len(image.data):
                    break
                function_va = u64(image.data, function_offset)
                if not image.is_executable_va(function_va):
                    break
                rva = image.va_to_rva(function_va)
                functions.append(
                    {
                        "index": index,
                        "name": name,
                        "va": f"0x{function_va:x}",
                        "rva": f"0x{rva:x}" if rva is not None else None,
                        "file_offset": (
                            f"0x{image.va_to_offset(function_va):x}"
                            if image.va_to_offset(function_va) is not None
                            else None
                        ),
                    }
                )
                function_offset += 8
            if len(functions) >= 4:
                candidates.append(
                    {
                        "name_pointer_file_offset": f"0x{start:x}",
                        "name_count": len(names),
                        "function_count": len(functions),
                        "entries": functions,
                    }
                )
    return sorted(candidates, key=lambda item: (item["function_count"], item["name_count"]), reverse=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pe", type=Path)
    parser.add_argument("--needle", default="UnityEngine.AssetBundle::returnMainAsset")
    parser.add_argument("--contains")
    parser.add_argument("--json", action="store_true", dest="as_json")
    args = parser.parse_args()
    tables = locate_tables(PeImage(args.pe), args.needle)
    if args.contains:
        tables = [
            {
                **table,
                "entries": [entry for entry in table["entries"] if args.contains.casefold() in entry["name"].casefold()],
            }
            for table in tables
        ]
    if args.as_json:
        print(json.dumps(tables, indent=2))
    else:
        for table in tables:
            print(
                f"table={table['name_pointer_file_offset']} names={table['name_count']} "
                f"functions={table['function_count']}"
            )
            for entry in table["entries"]:
                print(
                    f"{entry['index']}\t{entry['name']}\tva={entry['va']}\trva={entry['rva']}\t"
                    f"offset={entry['file_offset']}"
                )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
