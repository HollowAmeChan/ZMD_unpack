from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path


SCRIPT = (
    Path(__file__).resolve().parents[1]
    / "validation"
    / "BlenderModelValidator"
    / "validate_endfield_model.py"
)
SPEC = importlib.util.spec_from_file_location("validate_endfield_model", SCRIPT)
MODEL_VALIDATOR = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODEL_VALIDATOR)


class BlenderMaterialSelectionTests(unittest.TestCase):
    def test_prefers_explicit_base_map_slot(self):
        entries = [
            {"slot": "_ShadowLutTex", "texture_name": "skin_lut_D.png"},
            {"slot": "_BaseMap", "texture_name": "body_D.png"},
        ]
        self.assertEqual(MODEL_VALIDATOR.choose_base_color(entries), "body_D.png")

    def test_prefers_bump_map_then_split_normal_slot(self):
        entries = [
            {"slot": "_SplitNormalMap", "texture_name": "hair_HN.png"},
            {"slot": "_BumpMap", "texture_name": "hair_N.png"},
        ]
        self.assertEqual(MODEL_VALIDATOR.choose_normal(entries), "hair_N.png")

    def test_uses_split_normal_when_bump_map_is_empty(self):
        entries = [
            {"slot": "_BumpMap", "texture_name": None},
            {"slot": "_SplitNormalMap", "texture_name": "hair_HN.png"},
        ]
        self.assertEqual(MODEL_VALIDATOR.choose_normal(entries), "hair_HN.png")

    def test_connects_only_the_selected_normal_slot(self):
        self.assertTrue(
            MODEL_VALIDATOR.should_connect_slot(
                "_BumpMap", "hair_N.png", "hair_D.png", "hair_N.png", False, False
            )
        )
        self.assertFalse(
            MODEL_VALIDATOR.should_connect_slot(
                "_SplitNormalMap", "hair_HN.png", "hair_D.png", "hair_N.png", False, False
            )
        )

    def test_prefers_character_diffuse_over_common_lut(self):
        entries = [
            {"Name": "T_actor_common_cloth_lut_01_D.png", "Dest": -1},
            {"Name": "T_actor_yvonne_cloth_01_D.png", "Dest": -1},
        ]
        self.assertEqual(
            MODEL_VALIDATOR.choose_base_color(entries),
            "T_actor_yvonne_cloth_01_D.png",
        )

    def test_rejects_lut_atlas_and_matcap_as_base_color(self):
        entries = [
            {"Name": "T_actor_common_face_lut_01_D.png", "Dest": -1},
            {"Name": "T_actor_common_emotion_atlas_01_D.png", "Dest": -1},
            {"Name": "T_actor_common_matcap_10_D.png", "Dest": -1},
        ]
        self.assertIsNone(MODEL_VALIDATOR.choose_base_color(entries))

    def test_prefers_standard_normal_over_hair_normal(self):
        entries = [
            {"Name": "T_actor_yvonne_hair_01_HN.png", "Dest": 3},
            {"Name": "T_actor_yvonne_hair_01_N.png", "Dest": -1},
        ]
        self.assertEqual(
            MODEL_VALIDATOR.choose_normal(entries),
            "T_actor_yvonne_hair_01_N.png",
        )

    def test_preserves_metadata_only_shader_audit(self):
        self.assertEqual(
            MODEL_VALIDATOR.shader_audit(
                {
                    "shader_name": "HGRP/CharacterNPR_Hair",
                    "shader_metadata_only": True,
                    "shader_tail_failure_relative_position": 10122180,
                    "shader_object_bytes": 10109184,
                }
            ),
            {
                "name": "HGRP/CharacterNPR_Hair",
                "metadata_only": True,
                "tail_failure_relative_position": 10122180,
                "object_bytes": 10109184,
            },
        )

    def test_legacy_material_definition_has_no_shader_audit(self):
        self.assertIsNone(MODEL_VALIDATOR.shader_audit({"Name": "legacy"}))


if __name__ == "__main__":
    unittest.main()
