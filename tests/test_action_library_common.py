import importlib.util
import json
import tempfile
import unittest
from pathlib import Path


SCRIPT = (
    Path(__file__).resolve().parents[1]
    / "validation"
    / "BlenderAnimationValidator"
    / "action_library_common.py"
)
SPEC = importlib.util.spec_from_file_location("action_library_common", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class ActionLibraryCommonTests(unittest.TestCase):
    def test_classifies_body_external_and_float_clips(self):
        self.assertEqual(MODULE.classify_clip(10, 2, 0.95), "body_compatible")
        self.assertEqual(MODULE.classify_clip(10, 0, 0.5), "partial_match")
        self.assertEqual(MODULE.classify_clip(10, 0, 0.0), "external_rig")
        self.assertEqual(MODULE.classify_clip(0, 4, 0.0), "float_only")
        self.assertEqual(MODULE.classify_clip(0, 0, 0.0), "empty")

    def test_collects_portable_exports_by_basename(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "animations"
            root.mkdir()
            animation = root / "A_actor_yvonne_test_42.anim"
            animation.write_text("AnimationClip: {}\n", encoding="utf-8")
            report = Path(temp) / "export.json"
            report.write_text(
                json.dumps(
                    {
                        "exported_clip_count": 1,
                        "failed_clip_count": 0,
                        "exports": [
                            {
                                "m_Name": "A_actor_yvonne_test",
                                "m_PathID": 42,
                                "source_asset_file": "CAB-test",
                                "source_bundle": "D:/old/test.ab",
                                "output": "D:/old/A_actor_yvonne_test_42.anim",
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )
            records = MODULE.collect_animation_requests(root, report)
            self.assertEqual(len(records), 1)
            self.assertEqual(records[0]["source"], str(animation.resolve()))
            self.assertEqual(records[0]["expected_name"], "A_actor_yvonne_test")
            self.assertEqual(records[0]["path_id"], 42)

    def test_rejects_incomplete_export_report(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "animations"
            root.mkdir()
            report = Path(temp) / "export.json"
            report.write_text(
                json.dumps(
                    {
                        "exported_clip_count": 1,
                        "failed_clip_count": 1,
                        "exports": [],
                    }
                ),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(ValueError, "not a complete successful export"):
                MODULE.collect_animation_requests(root, report)

    def test_safe_action_stem_is_windows_safe_and_bounded(self):
        stem = MODULE.safe_action_stem("bad:name*" + "x" * 300 + ".anim", limit=80)
        self.assertNotIn(":", stem)
        self.assertNotIn("*", stem)
        self.assertLessEqual(len(stem), 80)


if __name__ == "__main__":
    unittest.main()
