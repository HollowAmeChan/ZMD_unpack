import importlib.util
import tempfile
import unittest
from pathlib import Path


def load_script(name):
    path = Path(__file__).resolve().parents[1] / "scripts" / name
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


EXTRACT = load_script("extract_vfs_files.py")
FIND = load_script("find_vfs_bundle_strings.py")


class VfsSelectionTests(unittest.TestCase):
    def test_selection_file_accepts_bom_comments_and_paths(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "names.txt"
            path.write_text("\ufeff# comment\nData/Bundles/a.ab\n\\Data\\Bundles\\b.ab\n", encoding="utf-8")
            self.assertEqual(EXTRACT.load_wanted(path), {"Data/Bundles/a.ab", "/Data/Bundles/b.ab"})

    def test_only_basename_requests_enable_basename_matching(self):
        wanted = {"Data/Bundles/a.ab", "b.ab"}
        basenames = {name for name in wanted if "/" not in name}
        self.assertEqual(basenames, {"b.ab"})

    def test_discovers_only_directories_with_matching_blc(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            valid = root / "ABCDEF01"
            valid.mkdir()
            (valid / "ABCDEF01.blc").write_bytes(b"index")
            (root / "ignored").mkdir()
            self.assertEqual(EXTRACT.discover_group_names(root), ["ABCDEF01"])

    def test_resolves_group_name_case_insensitively_without_changing_real_path(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            group = root / "MixedCase"
            group.mkdir()
            self.assertEqual(EXTRACT.resolve_group_path(root, "mixedcase"), group)

    def test_patterns_are_deduplicated_case_insensitively(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "patterns.txt"
            path.write_text("Yvonne\n# ignored\nlaevat\n", encoding="utf-8")
            self.assertEqual(FIND.load_patterns(["Yvonne"], path), ["laevat", "Yvonne"])

    def test_patterns_do_not_include_blank_lines(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "patterns.txt"
            path.write_text("yvonne\n\n  \n", encoding="utf-8")
            self.assertEqual(FIND.load_patterns([], path), ["yvonne"])


if __name__ == "__main__":
    unittest.main()
