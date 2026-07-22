#!/usr/bin/env python3
"""Map character animation strings in a VFS hit report back to Bundle files."""

from __future__ import annotations

import argparse
import json
import re
from collections import defaultdict
from pathlib import Path


def load_sample_names(path: Path | None, character: str) -> set[str]:
    if path is None:
        return set()
    data = json.loads(path.read_text(encoding="utf-8"))
    needle = character.casefold()
    return {
        entry["name"]
        for entry in data.get("entries", [])
        if needle in entry.get("name", "").casefold()
    }


def select_bundle_names(
    animationish_bundles: set[str],
    hierarchy_dependency_bundles: set[str],
    bundles_to_names: dict[str, set[str]],
    names_to_bundles: dict[str, set[str]],
    matched_sample: list[str],
) -> list[str]:
    return sorted(
        animationish_bundles
        | hierarchy_dependency_bundles
        | set(bundles_to_names)
        | {bundle for name in matched_sample for bundle in names_to_bundles[name]}
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hit-report", type=Path, required=True)
    parser.add_argument("--character", required=True, help="Character token, for example yvonne")
    parser.add_argument("--sample-inventory", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--bundle-list", type=Path, help="Optional newline-delimited Bundle basename list")
    parser.add_argument("--context-bytes", type=int, default=384)
    args = parser.parse_args()

    hits = json.loads(args.hit_report.read_text(encoding="utf-8"))
    token = re.escape(args.character.encode("ascii"))
    animation_re = re.compile(
        rb"(?:A_actor_|A_widget_)[A-Za-z0-9_]*" + token + rb"[A-Za-z0-9_]*",
        re.IGNORECASE,
    )
    character_action_re = re.compile(
        token
        + rb"_(?:battle|cloth|dialog|gacha|hair|happy|idle|interact|onlycloth|relax|run|sprint|tail|t_pose|ui|uiteam|walk|wind)[A-Za-z0-9_]*",
        re.IGNORECASE,
    )
    relevant = [hit for hit in hits if args.character.casefold() in hit["match"].casefold()]
    by_storage: dict[tuple[str, int, int], list[dict]] = defaultdict(list)
    for hit in relevant:
        by_storage[(hit["chk"], hit["file_offset"], hit["file_length"])].append(hit)

    sample_names = load_sample_names(args.sample_inventory, args.character)
    sample_bytes = {}
    for name in sample_names:
        lowered_name = name.lower()
        token_offset = lowered_name.find(args.character.lower())
        if name.isascii() and token_offset >= 0:
            # UnityFS may store a shared prefix separately. The character token
            # and the remainder of the clip name stay contiguous in the bundle.
            sample_bytes[name] = lowered_name[token_offset:].encode("ascii")
    names_to_bundles: dict[str, set[str]] = defaultdict(set)
    bundles_to_names: dict[str, set[str]] = defaultdict(set)
    animationish_bundles: set[str] = set()
    hierarchy_dependency_bundles: set[str] = set()
    for (chk_name, file_offset, file_length), record_hits in by_storage.items():
        with Path(chk_name).open("rb") as stream:
            for hit in record_hits:
                local = hit["local_offset"]
                begin = max(0, local - args.context_bytes)
                end = min(file_length, local + len(hit["match"]) + args.context_bytes)
                stream.seek(file_offset + begin)
                context = stream.read(end - begin)
                bundle = Path(hit["file"]).name
                if b"/animations/" in context.lower() or character_action_re.search(context):
                    animationish_bundles.add(bundle)
                if any(marker in context.lower() for marker in (b"postmodel", b"uimodel", b"decoitems")):
                    hierarchy_dependency_bundles.add(bundle)
                for raw_name in animation_re.findall(context):
                    name = raw_name.decode("ascii")
                    names_to_bundles[name].add(bundle)
                    bundles_to_names[bundle].add(name)

                # Unity strings are length-prefixed. The following field can be
                # printable, so match known inventory names as exact byte spans.
                lowered = context.lower()
                for name, encoded in sample_bytes.items():
                    if encoded in lowered:
                        names_to_bundles[name].add(bundle)
                        bundles_to_names[bundle].add(name)

    discovered_names = set(names_to_bundles)
    matched_sample = sorted(sample_names & discovered_names)
    missing_sample = sorted(sample_names - discovered_names)
    selected_bundles = select_bundle_names(
        animationish_bundles,
        hierarchy_dependency_bundles,
        bundles_to_names,
        names_to_bundles,
        matched_sample,
    )

    report = {
        "character": args.character,
        "hit_report": str(args.hit_report.resolve()),
        "relevant_hit_count": len(relevant),
        "storage_record_count": len(by_storage),
        "discovered_animation_name_count": len(discovered_names),
        "sample_name_count": len(sample_names),
        "matched_sample_name_count": len(matched_sample),
        "missing_sample_name_count": len(missing_sample),
        "selected_bundle_count": len(selected_bundles),
        "animationish_bundle_count": len(animationish_bundles),
        "hierarchy_dependency_bundle_count": len(hierarchy_dependency_bundles),
        "matched_sample_names": matched_sample,
        "missing_sample_names": missing_sample,
        "names_to_bundles": {name: sorted(values) for name, values in sorted(names_to_bundles.items())},
        "bundles_to_names": {name: sorted(values) for name, values in sorted(bundles_to_names.items())},
        "selected_bundles": selected_bundles,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    if args.bundle_list:
        args.bundle_list.parent.mkdir(parents=True, exist_ok=True)
        args.bundle_list.write_text("".join(f"{name}\n" for name in selected_bundles), encoding="utf-8")
    print(
        f"character={args.character} discovered={len(discovered_names)} "
        f"sample={len(sample_names)} matched={len(matched_sample)} "
        f"bundles={len(selected_bundles)} output={args.output.resolve()}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
