#!/usr/bin/env python3
"""Read-only Endfield VFS/BLC evidence collector.

This deliberately stops before parsing the version-specific BLC index.  It
records decrypted prefixes and CHK magic values so a parser can be developed
against reproducible local evidence without touching the game installation.
"""

from __future__ import annotations

import argparse
import json
import re
import struct
from collections import Counter
from pathlib import Path
from typing import Iterable


COMMON_KEY = bytes.fromhex(
    "E9 5B 31 7A C4 F8 28 56 9D 23 A8 6B F2 71 DC B5 "
    "3E 84 6F A7 5C 92 4D 67 1D BA 8E 38 F4 CA 52 E1"
)


def _rotl32(value: int, amount: int) -> int:
    return ((value << amount) | (value >> (32 - amount))) & 0xFFFFFFFF


def _quarter_round(state: list[int], a: int, b: int, c: int, d: int) -> None:
    state[a] = (state[a] + state[b]) & 0xFFFFFFFF
    state[d] ^= state[a]
    state[d] = _rotl32(state[d], 16)
    state[c] = (state[c] + state[d]) & 0xFFFFFFFF
    state[b] ^= state[c]
    state[b] = _rotl32(state[b], 12)
    state[a] = (state[a] + state[b]) & 0xFFFFFFFF
    state[d] ^= state[a]
    state[d] = _rotl32(state[d], 8)
    state[c] = (state[c] + state[d]) & 0xFFFFFFFF
    state[b] ^= state[c]
    state[b] = _rotl32(state[b], 7)


def chacha20(data: bytes, nonce: bytes, counter: int = 1, key: bytes = COMMON_KEY) -> bytes:
    """ChaCha20 as used by the public Endfield VFS notes.

    The game uses the original 64-bit counter + 64-bit nonce layout.  The
    public article's PyCryptodome workaround starts at byte offset 64, which
    is equivalent to counter=1 here.
    """
    if len(key) != 32 or len(nonce) != 12:
        raise ValueError("ChaCha20 requires a 32-byte key and 12-byte nonce")
    constants = (0x61707865, 0x3320646E, 0x79622D32, 0x6B206574)
    key_words = struct.unpack("<8I", key)
    nonce_words = struct.unpack("<3I", nonce)
    output = bytearray()
    for block_index in range((len(data) + 63) // 64):
        state = [*constants, *key_words, counter + block_index, *nonce_words]
        working = state.copy()
        for _ in range(10):
            _quarter_round(working, 0, 4, 8, 12)
            _quarter_round(working, 1, 5, 9, 13)
            _quarter_round(working, 2, 6, 10, 14)
            _quarter_round(working, 3, 7, 11, 15)
            _quarter_round(working, 0, 5, 10, 15)
            _quarter_round(working, 1, 6, 11, 12)
            _quarter_round(working, 2, 7, 8, 13)
            _quarter_round(working, 3, 4, 9, 14)
        stream = struct.pack("<16I", *[(a + b) & 0xFFFFFFFF for a, b in zip(state, working)])
        output.extend(bytes(a ^ b for a, b in zip(data[block_index * 64 : block_index * 64 + 64], stream)))
    return bytes(output)


def ascii_runs(data: bytes, minimum: int = 4) -> list[str]:
    return [match.decode("ascii", "replace") for match in re.findall(rb"[ -~]{%d,}" % minimum, data)]


def inspect_blc(path: Path, prefix_bytes: int) -> dict:
    with path.open("rb") as handle:
        nonce = handle.read(12)
        encrypted = handle.read(prefix_bytes)
    if len(nonce) != 12:
        raise ValueError(f"short BLC nonce: {path}")
    plain = chacha20(encrypted, nonce)
    return {
        "path": str(path),
        "size": path.stat().st_size,
        "nonce": nonce.hex(" "),
        "decrypted_prefix_hex": plain[:64].hex(" "),
        "version_u32": struct.unpack_from("<I", plain, 0)[0] if len(plain) >= 4 else None,
        "marker_hex": plain[4:12].hex(" "),
        "ascii_runs": ascii_runs(plain),
    }


def inspect_chk(path: Path, prefix_bytes: int) -> dict:
    with path.open("rb") as handle:
        prefix = handle.read(prefix_bytes)
    return {
        "path": str(path),
        "size": path.stat().st_size,
        "prefix_hex": prefix[:32].hex(" "),
        "magic4": prefix[:4].decode("ascii", "replace"),
    }


def iter_groups(vfs: Path, selected: str | None) -> Iterable[Path]:
    groups = sorted(path for path in vfs.iterdir() if path.is_dir())
    if selected:
        groups = [path for path in groups if path.name.upper() == selected.upper()]
    return groups


def build_inventory(vfs: Path, prefix_bytes: int, selected: str | None) -> dict:
    groups = []
    for group in iter_groups(vfs, selected):
        blc = sorted(group.glob("*.blc"))
        chk = sorted(group.glob("*.chk"))
        magic_counts = Counter()
        chk_records = []
        for path in chk:
            record = inspect_chk(path, 16)
            magic_counts[record["magic4"]] += 1
            chk_records.append(record)
        groups.append(
            {
                "group": group.name,
                "blc": [inspect_blc(path, prefix_bytes) for path in blc],
                "chk_count": len(chk),
                "chk_magic_counts": dict(sorted(magic_counts.items())),
                "chk": chk_records,
            }
        )
    return {"vfs": str(vfs), "groups": groups}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("vfs", type=Path, help="Endfield_Data/StreamingAssets/VFS")
    parser.add_argument("--group", help="only inspect one group directory")
    parser.add_argument("--prefix-bytes", type=int, default=4096)
    parser.add_argument("--json-out", type=Path, help="write inventory JSON outside the game directory")
    args = parser.parse_args()
    vfs = args.vfs.resolve()
    if not vfs.is_dir():
        parser.error(f"VFS directory does not exist: {vfs}")
    inventory = build_inventory(vfs, args.prefix_bytes, args.group)
    encoded = json.dumps(inventory, ensure_ascii=False, indent=2)
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(encoded + "\n", encoding="utf-8")
    else:
        print(encoded)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
