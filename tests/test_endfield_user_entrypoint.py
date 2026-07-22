import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


class EndfieldUserEntrypointTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.powershell = shutil.which("powershell") or shutil.which("pwsh")
        cls.repo = Path(__file__).resolve().parents[1]
        cls.entrypoint = cls.repo / "endfield.ps1"

    def test_plan_only_needs_no_game_blender_or_tool_setup(self):
        if not self.powershell:
            self.skipTest("PowerShell is unavailable")
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "plan"
            config = Path(temp) / "missing-config.json"
            completed = subprocess.run(
                [
                    self.powershell,
                    "-NoProfile",
                    "-File",
                    str(self.entrypoint),
                    "extract",
                    "-Character",
                    "yvonne",
                    "-Workspace",
                    str(output),
                    "-ConfigPath",
                    str(config),
                    "-PlanOnly",
                ],
                cwd=self.repo,
                check=False,
                capture_output=True,
                text=True,
            )
            self.assertEqual(completed.returncode, 0, completed.stderr)
            plan = json.loads((output / "extraction_plan.json").read_text("utf-8"))
            self.assertEqual(plan["character_id"], "yvonne")
            self.assertFalse(plan["batch_action_blends"])

    def test_configure_writes_only_local_machine_paths(self):
        if not self.powershell:
            self.skipTest("PowerShell is unavailable")
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            game = root / "game"
            game.mkdir()
            blender = root / "blender.exe"
            python = root / "python.exe"
            blender.write_bytes(b"")
            python.write_bytes(b"")
            config = root / "config.json"
            workspace_root = root / "workspaces"
            completed = subprocess.run(
                [
                    self.powershell,
                    "-NoProfile",
                    "-File",
                    str(self.entrypoint),
                    "configure",
                    "-GameRoot",
                    str(game),
                    "-BlenderPath",
                    str(blender),
                    "-PythonPath",
                    str(python),
                    "-WorkspaceRoot",
                    str(workspace_root),
                    "-ConfigPath",
                    str(config),
                ],
                cwd=self.repo,
                check=False,
                capture_output=True,
                text=True,
            )
            self.assertEqual(completed.returncode, 0, completed.stderr)
            document = json.loads(config.read_text("utf-8"))
            self.assertEqual(document["schema"], "endfield-user-config-v1")
            self.assertEqual(Path(document["game_root"]), game)
            self.assertEqual(Path(document["workspace_root"]), workspace_root)

    def test_imgui_workspace_launcher_is_direct_and_packaged(self):
        launcher = (self.repo / "open_endfield_workspace.bat").read_text(encoding="utf-8")
        self.assertIn("endfield.ps1", launcher)
        self.assertIn(" ui", launcher)
        project = (self.repo / "tools" / "EndfieldWorkspaceUI" / "EndfieldWorkspaceUI.csproj").read_text(encoding="utf-8")
        self.assertIn("Twizzle.ImGui-Bundle.NET", project)
        self.assertIn("OpenTK", project)
        release_script = (self.repo / "scripts" / "build_endfield_extractor_release.ps1").read_text(encoding="utf-8")
        self.assertIn("EndfieldWorkspaceUI", release_script)


if __name__ == "__main__":
    unittest.main()
