from __future__ import annotations

import struct
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from endfield_vfs import chacha20, parse_blc_v4, safe_output_path  # noqa: E402


class ChaCha20Tests(unittest.TestCase):
    def test_rfc_8439_block_vector(self) -> None:
        key = bytes(range(32))
        nonce = bytes.fromhex("000000090000004a00000000")
        expected = bytes.fromhex(
            "10f1e7e4d13b5915500fdd1fa32071c4"
            "c7d1f4c733c068030422aa9ac3d46c4e"
            "d2826446079faa0914c2d705d98b02a2"
            "b5129cd1de164eb9cbd083e8a2503c4e"
        )
        self.assertEqual(chacha20(bytes(64), nonce, counter=1, key=key), expected)


class BlcV4Tests(unittest.TestCase):
    def test_parse_single_encrypted_file(self) -> None:
        group_name = b"Test"
        file_name = b"Data/test.bytes"
        chunk_md5 = bytes.fromhex("00112233445566778899aabbccddeeff")
        content_md5 = bytes.fromhex("ffeeddccbbaa99887766554433221100")
        data_md5 = bytes.fromhex("0123456789abcdeffedcba9876543210")
        payload = bytearray()
        payload += struct.pack("<I", 4)
        payload += bytes.fromhex("5f2e5101")
        payload += struct.pack("<H", len(group_name)) + group_name
        payload += struct.pack("<qIQBI", -123, 1, 64, 18, 1)
        payload += chunk_md5 + content_md5
        payload += struct.pack("<QBII", 64, 18, 1, 1)
        payload += struct.pack("<H", len(file_name)) + file_name
        payload += struct.pack("<q", 456)
        payload += chunk_md5 + data_md5
        payload += struct.pack("<QQBBQI", 0, 64, 18, 1, 789, 1)
        payload += bytes(14)

        parsed = parse_blc_v4(bytes(payload))

        self.assertEqual(parsed["group_name"], "Test")
        self.assertEqual(parsed["group_file_count"], 1)
        self.assertEqual(parsed["files_seen"], 1)
        self.assertEqual(parsed["encrypted_files"], 1)
        self.assertEqual(parsed["chunks"][0]["unknown_u32"], 1)
        self.assertEqual(parsed["file_samples"][0]["name"], "Data/test.bytes")
        self.assertEqual(parsed["file_samples"][0]["iv_seed"], 789)
        self.assertEqual(len(bytes.fromhex(parsed["footer_hex"])), 14)


class OutputPathTests(unittest.TestCase):
    def test_accepts_normal_virtual_path(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            self.assertEqual(
                safe_output_path(root, "Data/Bundles/test.ab"),
                (root / "Data" / "Bundles" / "test.ab").resolve(),
            )

    def test_rejects_parent_escape(self) -> None:
        with TemporaryDirectory() as directory:
            with self.assertRaises(ValueError):
                safe_output_path(Path(directory), "../outside.bin")


if __name__ == "__main__":
    unittest.main()
