import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SCRIPT = (
    Path(__file__).resolve().parents[1]
    / "blender_addons"
    / "endfield_character_workspace"
    / "workspace.py"
)
SPEC = importlib.util.spec_from_file_location("endfield_workspace", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)


class EndfieldCharacterWorkspaceTests(unittest.TestCase):
    def make_workspace(self, root):
        for relative in (
            "assets/model/model.blend",
            "assets/model/model.fbx",
            "assets/model/material_properties.json",
            "assets/animations/A_test_42.anim",
            "assets/attachments/widget/model.blend",
            "assets/attachments/widget/model.fbx",
            "assets/attachments/widget/material_properties.json",
        ):
            path = root / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("test", encoding="utf-8")
        report = root / "reports/animation_export.json"
        report.parent.mkdir(parents=True)
        report.write_text(
            json.dumps(
                {
                    "exported_clip_count": 1,
                    "failed_clip_count": 0,
                    "exports": [
                        {
                            "m_Name": "A_test",
                            "m_PathID": 42,
                            "output": "D:/old/A_test_42.anim",
                        }
                    ],
                }
            ),
            encoding="utf-8",
        )
        path_audit = root / "reports/animation_path_audit.json"
        path_audit.write_text(
            json.dumps(
                {
                    "schema": "endfield-animation-path-audit-v2",
                    "marker_files": {"ik": [], "twist": [], "head_lookat": []},
                }
            ),
            encoding="utf-8",
        )
        workspace = root / "workspace.json"
        workspace.write_text(
            json.dumps(
                {
                    "schema": "endfield-character-workspace-v1",
                    "version": 1,
                    "character": {
                        "id": "test",
                        "display_name": "Test",
                        "build_id": "build",
                    },
                    "assets": {
                        "model": {
                            "blend": "assets/model/model.blend",
                            "fbx": "assets/model/model.fbx",
                            "material_properties": "assets/model/material_properties.json",
                            "material_count": 3,
                            "texture_count": 7,
                        },
                        "animations": {
                            "directory": "assets/animations",
                            "report": "reports/animation_export.json",
                            "path_audit": "reports/animation_path_audit.json",
                        },
                        "attachments": [
                            {
                                "id": "widget",
                                "display_name": "Widget",
                                "blend": "assets/attachments/widget/model.blend",
                                "fbx": "assets/attachments/widget/model.fbx",
                                "material_properties": "assets/attachments/widget/material_properties.json",
                                "animation_prefixes": [
                                    "A_widget_test_",
                                    "A_item_widget_test_",
                                ],
                            }
                        ],
                    },
                    "bundles": {"runtime_external": {"extracted_count": 4}},
                    "runtime": {
                        "character_unresolved_reference_count": 0,
                        "timeline_binding_count": 2,
                        "component_count": 5,
                        "component_type_counts": {
                            "MagicaBoneCloth": 2,
                            "RootMotion.FinalIK.LookAtIK": 1,
                        },
                    },
                    "animation_support": {
                        "state": "partial",
                        "supported": [
                            "main_skeleton_transform",
                            "humanoid_muscle",
                            "basic_twist_helper_bones",
                        ],
                        "preserved_unresolved": ["unknown_auxiliary_bones"],
                        "not_reconstructed": [
                            "ik_control_rig",
                            "lookat_solver",
                            "mc1_dynamics",
                            "timeline_orchestration",
                        ],
                    },
                }
            ),
            encoding="utf-8",
        )
        return workspace

    def test_loads_portable_workspace_and_rebases_animation_outputs(self):
        with tempfile.TemporaryDirectory() as temp:
            workspace = self.make_workspace(Path(temp))
            result = MODULE.load_workspace(workspace)
            self.assertEqual(result.character_id, "test")
            self.assertEqual(len(result.animations), 1)
            self.assertEqual(result.animations[0].source.name, "A_test_42.anim")
            self.assertEqual(result.animations[0].category, "body")
            self.assertEqual(result.animations[0].target_id, "body")
            self.assertEqual(result.animations[0].support_state, "supported")
            self.assertEqual(result.animations[0].unresolved_features, ())
            self.assertEqual(result.attachments[0].id, "widget")
            self.assertEqual(result.material_count, 3)
            self.assertIsNone(result.avatar_retarget)
            self.assertEqual(result.avatar_human_bone_count, 0)
            self.assertEqual(result.runtime_bundle_count, 4)
            self.assertEqual(result.excluded_effect_clip_count, 0)
            self.assertEqual(result.animation_support_state, "partial")
            self.assertIn(
                "basic_twist_helper_bones", result.animation_supported_features
            )
            self.assertEqual(
                result.animation_preserved_unresolved,
                ("unknown_auxiliary_bones",),
            )
            self.assertIn("ik_control_rig", result.animation_not_reconstructed)
            self.assertEqual(result.component_type_counts, (
                ("MagicaBoneCloth", 2),
                ("RootMotion.FinalIK.LookAtIK", 1),
            ))

    def test_classifies_non_body_animation_targets(self):
        self.assertEqual(MODULE.classify_animation("A_widget_yvonne_idle"), "attachment")
        self.assertEqual(MODULE.classify_animation("A_item_widget_yvonne_idle"), "attachment")
        self.assertEqual(MODULE.classify_animation("A_fx_yvonne_float"), "effects")
        self.assertEqual(MODULE.classify_animation("P_yvonne_effect"), "effect_asset")
        self.assertEqual(MODULE.classify_animation("A_actor_yvonne_onlycloth_idle"), "secondary")

    def test_marks_known_unreconstructed_channels_as_partial_without_rejecting_clip(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = self.make_workspace(root)
            audit_path = root / "reports/animation_path_audit.json"
            audit = json.loads(audit_path.read_text(encoding="utf-8"))
            audit["marker_files"] = {
                "ik": ["D:/old/A_test_42.anim"],
                "head_lookat": ["A_test_42.anim"],
            }
            audit_path.write_text(json.dumps(audit), encoding="utf-8")

            result = MODULE.load_workspace(workspace)

            self.assertEqual(len(result.animations), 1)
            self.assertEqual(result.animations[0].support_state, "partial")
            self.assertEqual(
                result.animations[0].unresolved_features,
                ("ik_control_rig", "lookat_solver"),
            )

    def test_creates_edit_safe_working_blends_without_overwriting_user_changes(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace_path = self.make_workspace(root)
            workspace = MODULE.load_workspace(workspace_path)

            body = MODULE.ensure_working_blend(workspace)
            attachment = MODULE.ensure_working_blend(workspace, "widget")
            self.assertEqual(body.relative_to(root).as_posix(), "blender/body.blend")
            self.assertEqual(
                attachment.relative_to(root).as_posix(),
                "blender/attachment_widget.blend",
            )
            body.write_text("user edit", encoding="utf-8")

            self.assertEqual(MODULE.ensure_working_blend(workspace), body)
            self.assertEqual(body.read_text(encoding="utf-8"), "user edit")

    def test_finds_importer_from_session_environment(self):
        with tempfile.TemporaryDirectory() as temp:
            importer = Path(temp) / "RuriRipperImporter"
            importer.mkdir()
            (importer / "__init__.py").write_text("", encoding="utf-8")
            previous = os.environ.get("ENDFIELD_RURI_IMPORTER")
            os.environ["ENDFIELD_RURI_IMPORTER"] = str(importer)
            try:
                self.assertEqual(
                    MODULE.find_importer_root(Path(temp) / "external-workspace"),
                    importer.resolve(),
                )
            finally:
                if previous is None:
                    os.environ.pop("ENDFIELD_RURI_IMPORTER", None)
                else:
                    os.environ["ENDFIELD_RURI_IMPORTER"] = previous

    def test_legacy_effect_exports_are_hidden_from_character_actions(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = self.make_workspace(root)
            effect = root / "assets/animations/A_fx_test_43.anim"
            effect.write_text("test", encoding="utf-8")
            report_path = root / "reports/animation_export.json"
            report = json.loads(report_path.read_text(encoding="utf-8"))
            report["exports"].append({
                "m_Name": "A_fx_test",
                "m_PathID": 43,
                "output": "D:/old/A_fx_test_43.anim",
            })
            report["exported_clip_count"] = 2
            report_path.write_text(json.dumps(report), encoding="utf-8")

            result = MODULE.load_workspace(workspace)

            self.assertEqual([record.name for record in result.animations], ["A_test"])
            self.assertEqual(result.excluded_effect_clip_count, 1)

    def test_loads_avatar_retarget_sidecar(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = self.make_workspace(root)
            avatar = root / "assets/model/avatar_retarget.json"
            avatar.write_text(json.dumps({
                "schema": "endfield-avatar-retarget-v1",
                "source": {"valid_human_bone_count": 25},
                "avatar": {"m_Avatar": {"m_Human": {}}},
            }), encoding="utf-8")
            document = json.loads(workspace.read_text(encoding="utf-8"))
            document["assets"]["model"]["avatar_retarget"] = (
                "assets/model/avatar_retarget.json"
            )
            workspace.write_text(json.dumps(document), encoding="utf-8")

            result = MODULE.load_workspace(workspace)

            self.assertEqual(result.avatar_retarget, avatar.resolve())
            self.assertEqual(result.avatar_human_bone_count, 25)

    def test_maps_attachment_animation_prefix_to_target(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = self.make_workspace(root)
            animation = root / "assets/animations/A_item_widget_test_idle_43.anim"
            animation.write_text("test", encoding="utf-8")
            report_path = root / "reports/animation_export.json"
            report = json.loads(report_path.read_text(encoding="utf-8"))
            report["exports"].append({
                "m_Name": "A_item_widget_test_idle",
                "m_PathID": 43,
                "output": "D:/old/A_item_widget_test_idle_43.anim",
            })
            report["exported_clip_count"] = 2
            report_path.write_text(json.dumps(report), encoding="utf-8")
            result = MODULE.load_workspace(workspace)
            widget = next(record for record in result.animations if record.path_id == 43)
            self.assertEqual(widget.category, "attachment")
            self.assertEqual(widget.target_id, "widget")

    def test_rejects_paths_outside_workspace(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = self.make_workspace(root)
            document = json.loads(workspace.read_text(encoding="utf-8"))
            document["assets"]["model"]["blend"] = "../outside.blend"
            workspace.write_text(json.dumps(document), encoding="utf-8")
            with self.assertRaisesRegex(MODULE.WorkspaceError, "escapes its root"):
                MODULE.load_workspace(workspace)

    def test_rejects_incomplete_animation_report(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = self.make_workspace(root)
            report = root / "reports/animation_export.json"
            document = json.loads(report.read_text(encoding="utf-8"))
            document["failed_clip_count"] = 1
            report.write_text(json.dumps(document), encoding="utf-8")
            with self.assertRaisesRegex(MODULE.WorkspaceError, "not a complete successful export"):
                MODULE.load_workspace(workspace)

    def test_plan_only_does_not_require_or_scan_a_game_install(self):
        powershell = shutil.which("powershell") or shutil.which("pwsh")
        if not powershell:
            self.skipTest("PowerShell is unavailable")
        repo = Path(__file__).resolve().parents[1]
        script = repo / "scripts" / "extract_endfield_character_workspace.ps1"
        profile = (
            repo
            / "profiles"
            / "endfield"
            / "characters"
            / "yvonne.20260711_22ed0593.json"
        )
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "plan"
            missing_game = Path(temp) / "game-does-not-exist"
            completed = subprocess.run(
                [
                    powershell,
                    "-NoProfile",
                    "-File",
                    str(script),
                    "-ProfilePath",
                    str(profile),
                    "-GameRoot",
                    str(missing_game),
                    "-OutputPath",
                    str(output),
                    "-PlanOnly",
                ],
                check=False,
                capture_output=True,
                text=True,
            )
            self.assertEqual(completed.returncode, 0, completed.stderr)
            self.assertEqual(
                [path.relative_to(output).as_posix() for path in output.rglob("*")],
                ["extraction_plan.json"],
            )
            plan = json.loads((output / "extraction_plan.json").read_text("utf-8"))
            self.assertEqual(plan["schema"], "endfield-character-extraction-plan-v1")
            self.assertEqual(plan["profile_source"], str(profile.resolve()))
            self.assertFalse(plan["batch_action_blends"])
            self.assertTrue(plan["model"]["require_humanoid_avatar"])
            self.assertEqual(
                plan["animation_selection"]["exclude_regex"],
                "(?i)^(?:A_fx_|P_)",
            )
            self.assertEqual(
                plan["animation_selection"]["effect_animation_policy"],
                "audit-and-exclude-from-character-actions",
            )


if __name__ == "__main__":
    unittest.main()
