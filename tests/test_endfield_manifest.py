from __future__ import annotations

import struct
import sys
import unittest
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from endfield_manifest import (  # noqa: E402
    BUNDLE_SIZE,
    MAGIC,
    SECOND_MAGIC,
    EndfieldManifest,
    ManifestFormatError,
)
from query_endfield_manifest import build_report  # noqa: E402


def header_string(value: str) -> bytes:
    return struct.pack("<i", len(value)) + value.encode("utf-16le")


def build_manifest() -> bytes:
    shared = bytearray()

    def ref_string(value: str) -> int:
        offset = len(shared)
        encoded = value.encode("utf-16le")
        shared.extend(struct.pack("<i", len(encoded)))
        shared.extend(encoded)
        return offset

    def ref_array(values: tuple[int, ...]) -> int:
        offset = len(shared)
        shared.extend(struct.pack("<i", len(values)))
        if values:
            shared.extend(struct.pack(f"<{len(values)}i", *values))
        return offset

    empty = ref_array(())
    records = []
    definitions = (
        ("main/root.ab", (1, 2), (), (1,)),
        ("main/direct.ab", (), (0,), ()),
        ("initial/transitive.ab", (), (), ()),
    )
    for index, (name, dependencies, reverse, direct) in enumerate(definitions):
        records.append(
            struct.pack(
                "<iiiiiiqqii",
                index,
                ref_string(name),
                ref_array(dependencies) if dependencies else empty,
                ref_array(reverse) if reverse else empty,
                ref_array(direct) if direct else empty,
                index + 10,
                index + 100,
                index + 200,
                1,
                0,
            )
        )
    assert all(len(record) == BUNDLE_SIZE for record in records)
    bundle_segment = struct.pack("<i", len(records)) + b"".join(records)
    prefix = b"".join(
        (
            struct.pack("<I", MAGIC),
            header_string("test-version"),
            struct.pack("<I", SECOND_MAGIC),
            header_string("test-hash"),
            header_string("1234"),
            struct.pack("<i", 0),
            struct.pack("<i", 0),
            struct.pack("<i", len(bundle_segment)),
            bundle_segment,
        )
    )
    return (
        prefix
        + struct.pack("<I", len(shared))
        + bytes(shared)
        + struct.pack("<I", len(shared))
    )


class EndfieldManifestTests(unittest.TestCase):
    def test_parses_bundle_records_and_reference_arrays(self) -> None:
        manifest = EndfieldManifest(build_manifest())

        self.assertEqual(manifest.version, "test-version")
        self.assertEqual(manifest.bundle_count, 3)
        self.assertGreater(manifest.shared_data_length, 0)
        self.assertEqual(manifest.bundles[0].name, "main/root.ab")
        self.assertEqual(manifest.bundles[0].dependencies, (1, 2))
        self.assertEqual(manifest.bundles[0].direct_dependencies, (1,))
        self.assertEqual(manifest.bundles[1].direct_reverse_dependencies, (0,))

    def test_finds_exact_path_or_unique_basename(self) -> None:
        manifest = EndfieldManifest(build_manifest())

        self.assertEqual(manifest.find_bundles(["MAIN/ROOT.AB"])[0].index, 0)
        self.assertEqual(manifest.find_bundles(["transitive.ab"])[0].index, 2)
        with self.assertRaises(KeyError):
            manifest.find_bundles(["missing.ab"])

    def test_builds_transitive_and_direct_reports(self) -> None:
        manifest = EndfieldManifest(build_manifest())

        transitive = build_report(manifest, ["root.ab"], "dependencies")
        direct = build_report(manifest, ["root.ab"], "direct-dependencies")

        self.assertEqual([item["index"] for item in transitive["selected"]], [0, 1, 2])
        self.assertEqual([item["index"] for item in direct["selected"]], [0, 1])

    def test_rejects_compressed_or_unrelated_input(self) -> None:
        with self.assertRaisesRegex(ManifestFormatError, "Brotli-decompressed"):
            EndfieldManifest(b"not a manifest")

    def test_rejects_bundle_array_length_mismatch(self) -> None:
        data = bytearray(build_manifest())
        marker = struct.pack("<i", 4 + 3 * BUNDLE_SIZE)
        position = data.index(marker)
        struct.pack_into("<i", data, position, 4)
        with self.assertRaisesRegex(ManifestFormatError, "length mismatch"):
            EndfieldManifest(bytes(data))

    def test_rejects_shared_data_length_mismatch(self) -> None:
        data = build_manifest()
        with self.assertRaisesRegex(ManifestFormatError, "shared data length mismatch"):
            EndfieldManifest(data[:-1])

    def test_rejects_shared_data_trailer_mismatch(self) -> None:
        data = bytearray(build_manifest())
        struct.pack_into("<I", data, len(data) - 4, 0)
        with self.assertRaisesRegex(ManifestFormatError, "shared data trailer mismatch"):
            EndfieldManifest(bytes(data))

    def test_rejects_reference_payload_crossing_shared_data_trailer(self) -> None:
        data = bytearray(build_manifest())
        manifest = EndfieldManifest(bytes(data))
        first_name_ref_offset = manifest.bundle_array_offset + 4 + 4
        struct.pack_into("<i", data, first_name_ref_offset, manifest.shared_data_length - 4)
        struct.pack_into("<i", data, manifest.data_offset + manifest.shared_data_length - 4, 2)
        with self.assertRaisesRegex(ManifestFormatError, "shared data bounds"):
            EndfieldManifest(bytes(data)).bundles


if __name__ == "__main__":
    unittest.main()
