#!/usr/bin/env python3
"""Generate a PE .def forwarder table from a source DLL's named exports."""

from __future__ import annotations

import argparse
from pathlib import Path

from pe_exports import parse


def render_definition(
    exports: list[dict],
    proxy_library: str,
    target_library: str,
    import_only: bool = False,
) -> str:
    lines = [f"LIBRARY {proxy_library}", "EXPORTS"]
    for item in sorted(exports, key=lambda value: value["ordinal"]):
        name = item["name"]
        if import_only:
            target = ""
        elif item["forwarder"] is not None:
            target = f'={item["forwarder"]}'
        else:
            target = f'={target_library}."{name}"'
        lines.append(f'    "{name}"{target} @{item["ordinal"]}')
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--proxy-library", required=True)
    parser.add_argument("--target-library", required=True)
    parser.add_argument("--import-only", action="store_true")
    args = parser.parse_args()

    exports = parse(args.source)
    definition = render_definition(
        exports,
        args.proxy_library,
        args.target_library,
        args.import_only,
    )
    args.destination.write_text(definition, encoding="ascii")
    print(f"generated {len(exports)} exports: {args.destination}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
