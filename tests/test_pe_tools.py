from __future__ import annotations

import struct
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from pe_exports import parse  # noqa: E402
from generate_forwarder_def import render_definition  # noqa: E402
from probe_inner_bundle import probe  # noqa: E402
from unity_icall_table import PeImage, locate_tables  # noqa: E402


def section_header(name: bytes, virtual_address: int, raw_pointer: int, raw_size: int, characteristics: int) -> bytes:
    return (
        name.ljust(8, b"\0")
        + struct.pack("<IIIIIIHHI", raw_size, virtual_address, raw_size, raw_pointer, 0, 0, 0, 0, characteristics)
    )


def synthetic_pe() -> bytes:
    image_base = 0x140000000
    data = bytearray(0xC00)
    data[:2] = b"MZ"
    struct.pack_into("<I", data, 0x3C, 0x80)
    data[0x80:0x84] = b"PE\0\0"
    coff = 0x84
    struct.pack_into("<HHIIIHH", data, coff, 0x8664, 3, 0, 0, 0, 0xF0, 0x2022)
    optional = coff + 20
    struct.pack_into("<H", data, optional, 0x20B)
    struct.pack_into("<Q", data, optional + 24, image_base)
    struct.pack_into("<I", data, optional + 108, 16)
    struct.pack_into("<II", data, optional + 112, 0x1000, 0x100)
    sections = optional + 0xF0
    data[sections : sections + 40] = section_header(b".rdata", 0x1000, 0x400, 0x400, 0x40000040)
    data[sections + 40 : sections + 80] = section_header(b".text", 0x2000, 0x800, 0x200, 0x60000020)
    data[sections + 80 : sections + 120] = section_header(b".data", 0x3000, 0xA00, 0x200, 0xC0000040)

    export = 0x400
    struct.pack_into("<IIIIIIIIII", data, export, 0, 0, 0, 0, 1, 1, 1, 0x1040, 0x1044, 0x1048)
    struct.pack_into("<I", data, 0x440, 0x2000)
    struct.pack_into("<I", data, 0x444, 0x1050)
    struct.pack_into("<H", data, 0x448, 0)
    data[0x450:0x450 + len(b"TestExport\0")] = b"TestExport\0"

    names = [
        b"UnityEngine.AssetBundle::returnMainAsset\0",
        b"UnityEngine.AssetBundle::LoadFromFile_Internal\0",
        b"UnityEngine.AssetBundle::GetAllAssetNames\0",
        b"UnityEngine.AssetBundle::Unload\0",
    ]
    string_rvas = []
    cursor = 0x500
    for name in names:
        data[cursor : cursor + len(name)] = name
        string_rvas.append(0x1000 + cursor - 0x400)
        cursor += len(name) + 1
    for index, rva in enumerate(string_rvas):
        struct.pack_into("<Q", data, 0xA00 + index * 8, image_base + rva)
        struct.pack_into("<Q", data, 0xA20 + index * 8, image_base + 0x2000 + index * 0x10)
    return bytes(data)


class PeToolTests(unittest.TestCase):
    def test_forwarder_definition_preserves_existing_forwarders(self) -> None:
        exports = [
            {"name": "RealCode", "ordinal": 1, "forwarder": None},
            {"name": "SystemForward", "ordinal": 2, "forwarder": "KERNEL32.SystemForward"},
        ]
        definition = render_definition(exports, "proxy", "real")
        self.assertIn('"RealCode"=real."RealCode" @1', definition)
        self.assertIn('"SystemForward"=KERNEL32.SystemForward @2', definition)

        import_definition = render_definition(exports, "real", "real", import_only=True)
        self.assertIn('"RealCode" @1', import_definition)
        self.assertIn('"SystemForward" @2', import_definition)

    def test_inner_bundle_probe_reports_custom_signatures(self) -> None:
        with TemporaryDirectory() as directory:
            path = Path(directory) / "sample.ab"
            path.write_bytes(b"HEAD" + b"archive:/CAB-abc123\0" + b"chr/pelica.prefab\0")
            report = probe(path)
            self.assertEqual(report["size"], 42)
            self.assertEqual(report["cab_refs"], ["archive:/CAB-abc123"])
            self.assertEqual(report["extension_refs"], ["chr/pelica.prefab"])

    def test_export_file_offset_is_resolved_for_code_rva(self) -> None:
        with TemporaryDirectory() as directory:
            path = Path(directory) / "sample.dll"
            path.write_bytes(synthetic_pe())
            exports = parse(path)
            self.assertEqual(exports[0]["name"], "TestExport")
            self.assertEqual(exports[0]["rva"], 0x2000)
            self.assertEqual(exports[0]["file_offset"], 0x800)
            self.assertIsNone(exports[0]["forwarder"])

    def test_internal_call_table_is_found_from_marker_string(self) -> None:
        with TemporaryDirectory() as directory:
            path = Path(directory) / "UnityPlayer.dll"
            path.write_bytes(synthetic_pe())
            tables = locate_tables(PeImage(path), "UnityEngine.AssetBundle::returnMainAsset")
            self.assertEqual(len(tables), 1)
            self.assertEqual(tables[0]["name_count"], 4)
            self.assertEqual(tables[0]["function_count"], 4)
            self.assertEqual(tables[0]["entries"][1]["name"], "UnityEngine.AssetBundle::LoadFromFile_Internal")
            self.assertEqual(tables[0]["entries"][1]["rva"], "0x2010")


if __name__ == "__main__":
    unittest.main()
