import tempfile
import unittest
from pathlib import Path

from changeproof.runner import _overlay_head_tests


class CandidateSnapshotOverlayTests(unittest.TestCase):
    def test_removed_tests_fixtures_and_configs_do_not_leak_into_baseline(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            head = root / "head"
            baseline = root / "baseline"
            (head / "tests" / "fixtures").mkdir(parents=True)
            (baseline / "tests" / "fixtures").mkdir(parents=True)

            (head / "tests" / "test_current.py").write_text(
                "def test_current():\n    assert True\n", encoding="utf-8"
            )
            (head / "tests" / "fixtures" / "kept.txt").write_text(
                "candidate fixture\n", encoding="utf-8"
            )
            (baseline / "tests" / "test_removed.py").write_text(
                "def test_removed():\n    assert False\n", encoding="utf-8"
            )
            (baseline / "tests" / "fixtures" / "removed.txt").write_text(
                "stale fixture\n", encoding="utf-8"
            )
            (baseline / "pytest.ini").write_text("[pytest]\n", encoding="utf-8")

            _overlay_head_tests(head, baseline)

            self.assertTrue((baseline / "tests" / "test_current.py").is_file())
            self.assertTrue((baseline / "tests" / "fixtures" / "kept.txt").is_file())
            self.assertFalse((baseline / "tests" / "test_removed.py").exists())
            self.assertFalse((baseline / "tests" / "fixtures" / "removed.txt").exists())
            self.assertFalse((baseline / "pytest.ini").exists())


if __name__ == "__main__":
    unittest.main()
