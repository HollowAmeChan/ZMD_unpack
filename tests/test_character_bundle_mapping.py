import importlib.util
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "map_character_animation_bundles.py"
SPEC = importlib.util.spec_from_file_location("map_character_animation_bundles", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class CharacterBundleMappingTests(unittest.TestCase):
    def test_selection_keeps_semantic_candidates_without_old_sample(self):
        selected = MODULE.select_bundle_names(
            {"animation.ab"},
            {"hierarchy.ab"},
            {"named.ab": {"A_actor_yvonne_idle"}},
            {"A_actor_yvonne_idle": {"named.ab"}},
            [],
        )
        self.assertEqual(selected, ["animation.ab", "hierarchy.ab", "named.ab"])

    def test_selection_adds_sample_name_evidence(self):
        selected = MODULE.select_bundle_names(
            set(),
            set(),
            {},
            {"A_actor_yvonne_old": {"sample.ab"}},
            ["A_actor_yvonne_old"],
        )
        self.assertEqual(selected, ["sample.ab"])


if __name__ == "__main__":
    unittest.main()
