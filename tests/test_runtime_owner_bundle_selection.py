import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "select_endfield_runtime_owner_bundles.py"
SPEC = importlib.util.spec_from_file_location("runtime_owner_bundles", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class RuntimeOwnerBundleSelectionTests(unittest.TestCase):
    def test_selects_only_character_scoped_reference_owners(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            graph = root / "graph.json"
            report = root / "report.json"
            bundle_list = root / "bundles.txt"
            graph.write_text(json.dumps({
                "character_unresolved_references": [
                    {
                        "owner": {"name": "yvonne_deco", "source_bundle": "D:/a.ab"},
                        "external_asset_file": "CAB-one",
                    },
                    {
                        "owner": {"name": "yvonne_deco", "source_bundle": "D:/a.ab"},
                        "external_asset_file": "CAB-two",
                    },
                ],
                "unresolved_references": [{"owner": {"source_bundle": "D:/noise.ab"}}],
            }), encoding="utf-8")
            argv = sys.argv
            sys.argv = [str(SCRIPT), "--graph-report", str(graph), "--output", str(report),
                        "--bundle-list", str(bundle_list)]
            try:
                self.assertEqual(MODULE.main(), 0)
            finally:
                sys.argv = argv
            document = json.loads(report.read_text(encoding="utf-8"))
            self.assertEqual(document["selected_bundles"], ["a.ab"])
            self.assertEqual(document["owners"][0]["reference_count"], 2)
            self.assertEqual(bundle_list.read_text(encoding="utf-8"), "a.ab\n")


if __name__ == "__main__":
    unittest.main()
