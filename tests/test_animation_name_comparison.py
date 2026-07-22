import importlib.util
import unittest
from pathlib import Path


path = Path(__file__).resolve().parents[1] / "scripts" / "compare_animation_names.py"
spec = importlib.util.spec_from_file_location(path.stem, path)
COMPARE = importlib.util.module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(COMPARE)


class AnimationNameComparisonTests(unittest.TestCase):
    def test_duplicate_alias_requires_existing_base_name(self):
        names = {"walk", "walk_1", "phase_1"}
        self.assertEqual(COMPARE.duplicate_aliases(names), {"walk_1": "walk"})


if __name__ == "__main__":
    unittest.main()
