import argparse
import json
import os
import sys


def parse_args():
    raw = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--importer-root", required=True)
    parser.add_argument("--report", required=True)
    parser.add_argument("animations", nargs="+")
    return parser.parse_args(raw)


def main():
    args = parse_args()
    importer_root = os.path.abspath(args.importer_root)
    sys.path.insert(0, os.path.dirname(importer_root))
    from RuriRipperImporter.clip_curves import ClipCurves
    import numpy as np

    records = []
    failures = []
    for path in args.animations:
        source = os.path.abspath(path)
        try:
            with open(source, "r", encoding="utf-8-sig") as stream:
                clip = ClipCurves.from_yaml_text(stream.read())
            groups = {
                "rotation": clip.rotations,
                "position": clip.positions,
                "scale": clip.scales,
                "euler": clip.eulers,
                "float": clip.floats,
            }
            channels = [channel for values in groups.values() for channel in values]
            nonfinite = 0
            for channel in channels:
                for values in (channel.times, channel.values, channel.in_slopes, channel.out_slopes):
                    nonfinite += int(values.size - np.count_nonzero(np.isfinite(values)))
            records.append(
                {
                    "source": source,
                    "name": clip.name,
                    "sample_rate": clip.sample_rate,
                    "start_time": clip.start_time,
                    "stop_time": clip.stop_time,
                    "channel_count": len(channels),
                    "key_count": sum(len(channel.times) for channel in channels),
                    "rotation_channels": len(clip.rotations),
                    "position_channels": len(clip.positions),
                    "scale_channels": len(clip.scales),
                    "euler_channels": len(clip.eulers),
                    "float_channels": len(clip.floats),
                    "unknown_path_count": sum(
                        1
                        for channel in channels
                        if any(part.startswith("path_") for part in channel.path.split("/"))
                    ),
                    "nonfinite_value_count": nonfinite,
                }
            )
        except Exception as error:
            failures.append({"source": source, "error": repr(error)})

    report = {
        "schema": "endfield-blender-animation-validation-v1",
        "blender_version": __import__("bpy").app.version_string,
        "importer_root": importer_root,
        "clip_count": len(records),
        "failed_clip_count": len(failures),
        "total_channels": sum(record["channel_count"] for record in records),
        "total_keys": sum(record["key_count"] for record in records),
        "unknown_path_count": sum(record["unknown_path_count"] for record in records),
        "nonfinite_value_count": sum(record["nonfinite_value_count"] for record in records),
        "clips": records,
        "failures": failures,
    }
    report_path = os.path.abspath(args.report)
    os.makedirs(os.path.dirname(report_path), exist_ok=True)
    with open(report_path, "w", encoding="utf-8", newline="\n") as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
    if failures or report["unknown_path_count"] or report["nonfinite_value_count"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
