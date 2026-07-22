import importlib.util
import json
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "map_endfield_external_bundle_refs.py"
SPEC = importlib.util.spec_from_file_location("external_bundle_mapping", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class ExternalBundleMappingTests(unittest.TestCase):
    def test_maps_only_hits_for_unresolved_cabs(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            graph = root / "graph.json"
            index = root / "index.json"
            output = root / "map.json"
            bundle_list = root / "bundles.txt"
            graph.write_text(
                json.dumps(
                    {
                        "unresolved_external_assets": [
                            {"external_asset_file": "CAB-one"},
                            {"external_asset_file": "CAB-two"},
                        ]
                    }
                ),
                encoding="utf-8",
            )
            index.write_text(json.dumps({"asset_files": [
                {"cab": "CAB-one", "bundle": "D:/bundles/one.ab"},
                {"cab": "CAB-ignored", "bundle": "ignored.ab"},
            ]}), encoding="utf-8")
            # Invoke the CLI entry point without relying on subprocess quoting.
            import sys

            argv = sys.argv
            sys.argv = [
                str(SCRIPT),
                "--graph-report", str(graph),
                "--cab-index", str(index),
                "--output", str(output),
                "--bundle-list", str(bundle_list),
            ]
            try:
                self.assertEqual(MODULE.main(), 0)
            finally:
                sys.argv = argv
            report = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(report["matched_cab_count"], 1)
            self.assertEqual(report["selected_bundles"], ["one.ab"])
            self.assertEqual(report["missing_cabs"], ["cab-two"])


if __name__ == "__main__":
    unittest.main()
