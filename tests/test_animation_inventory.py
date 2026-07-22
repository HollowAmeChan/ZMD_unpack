import importlib.util
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "inventory_unity_animations.py"
SPEC = importlib.util.spec_from_file_location("inventory_unity_animations", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(MODULE)


class AnimationInventoryTests(unittest.TestCase):
    def test_reads_yaml_name(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "different-file-name.anim"
            path.write_text("--- !u!74 &1\nAnimationClip:\n  m_Name: A_actor_yvonne_test\n", encoding="utf-8")
            self.assertEqual(MODULE.read_clip_name(path), "A_actor_yvonne_test")

    def test_falls_back_to_filename(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "fallback.anim"
            path.write_text("AnimationClip: {}\n", encoding="utf-8")
            self.assertEqual(MODULE.read_clip_name(path), "fallback")


if __name__ == "__main__":
    unittest.main()
