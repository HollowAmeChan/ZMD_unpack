import importlib.util
import unittest
from pathlib import Path


def load_script(name):
    path = Path(__file__).resolve().parents[1] / "scripts" / name
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


SELECT = load_script("select_vfs_string_hit_candidates.py")


class VfsStringHitCandidateTests(unittest.TestCase):
    def test_summarizes_unique_files_and_matches_deterministically(self):
        records = [
            {"file": "Data/B.ab", "file_length": 20, "match": "bbb"},
            {"file": "Data\\A.ab", "file_length": 10, "match": "aaa"},
            {"file": "Data/B.ab", "file_length": 20, "match": "aaa"},
            {"file": "Data/B.ab", "file_length": 20, "match": "aaa"},
        ]
        self.assertEqual(
            SELECT.summarize_hits(records),
            [
                {
                    "file": "Data/A.ab",
                    "file_length": 10,
                    "hit_count": 1,
                    "unique_matches": ["aaa"],
                },
                {
                    "file": "Data/B.ab",
                    "file_length": 20,
                    "hit_count": 3,
                    "unique_matches": ["aaa", "bbb"],
                },
            ],
        )

    def test_rejects_conflicting_lengths(self):
        records = [
            {"file": "Data/A.ab", "file_length": 10, "match": "aaa"},
            {"file": "Data/A.ab", "file_length": 11, "match": "bbb"},
        ]
        with self.assertRaisesRegex(ValueError, "conflicting lengths"):
            SELECT.summarize_hits(records)

    def test_rejects_missing_fields(self):
        with self.assertRaisesRegex(ValueError, "missing fields: match"):
            SELECT.summarize_hits([{"file": "Data/A.ab", "file_length": 10}])


if __name__ == "__main__":
    unittest.main()
