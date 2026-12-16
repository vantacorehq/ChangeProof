import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from changeproof.runner import (
    ChangeProofError,
    _run_pytest,
    changed_files,
    determine_verdict,
    resolve_commit,
    verify,
)


def run_git(root: Path, *args: str) -> str:
    result = subprocess.run(["git", *args], cwd=root, text=True, capture_output=True, check=True)
    return result.stdout.strip()


class RefResolutionTests(unittest.TestCase):
    def test_resolve_commit_rejects_option_like_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            run_git(root, "init", "-q")
            with self.assertRaises(ChangeProofError):
                resolve_commit(root, "--help")


class ChangedFilePathTests(unittest.TestCase):
    def test_changed_files_preserves_spaces_and_newlines(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            run_git(root, "init", "-q")
            run_git(root, "config", "user.email", "test@example.invalid")
            run_git(root, "config", "user.name", "ChangeProof test")
            (root / "base.txt").write_text("base\n", encoding="utf-8")
            run_git(root, "add", "base.txt")
            run_git(root, "commit", "-qm", "base")
            base = run_git(root, "rev-parse", "HEAD")

            odd_name = " tests/test_case\nname.py "
            odd_path = root / odd_name
            odd_path.parent.mkdir(parents=True)
            odd_path.write_text("def test_case():\n    assert True\n", encoding="utf-8")
            run_git(root, "add", "-A")
            run_git(root, "commit", "-qm", "add unusual test path")
            head = run_git(root, "rev-parse", "HEAD")

            self.assertEqual(changed_files(root, base, head), [odd_name])


class VerdictTests(unittest.TestCase):
    def test_proof_requires_clean_candidate_suite(self):
        counts = {"PROVEN": 1, "REGRESSION": 0, "BROKEN": 0}
        self.assertEqual(determine_verdict(counts, 1, 0), "PROVEN")
        self.assertEqual(determine_verdict(counts, 1, 1), "NEEDS_ATTENTION")

    def test_baseline_internal_error_cannot_prove_change(self):
        counts = {"PROVEN": 1, "REGRESSION": 0, "BROKEN": 0}
        self.assertEqual(determine_verdict(counts, 3, 0), "NEEDS_ATTENTION")

    def test_regression_or_broken_case_blocks_proof(self):
        counts = {"PROVEN": 2, "REGRESSION": 1, "BROKEN": 0}
        self.assertEqual(determine_verdict(counts, 1, 0), "NEEDS_ATTENTION")


class EndToEndTests(unittest.TestCase):
    def test_changed_test_must_fail_on_base_and_pass_on_head(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            run_git(root, "init", "-q")
            run_git(root, "config", "user.email", "test@example.invalid")
            run_git(root, "config", "user.name", "ChangeProof test")
            (root / "app.py").write_text("def doubled(value):\n    return value\n", encoding="utf-8")
            run_git(root, "add", "app.py")
            run_git(root, "commit", "-qm", "base implementation")
            base = run_git(root, "rev-parse", "HEAD")

            (root / "app.py").write_text("def doubled(value):\n    return value * 2\n", encoding="utf-8")
            (root / "tests").mkdir()
            (root / "tests" / "test_app.py").write_text(
                "from app import doubled\n\ndef test_doubled():\n    assert doubled(3) == 6\n",
                encoding="utf-8",
            )
            run_git(root, "add", "app.py", "tests/test_app.py")
            run_git(root, "commit", "-qm", "fix doubled and add regression test")

            report = verify(root, base, "HEAD", "python -m pytest", 30)
            self.assertEqual(report["summary"]["PROVEN"], 1)
            self.assertEqual(report["verdict"], "PROVEN")
            self.assertEqual(report["evidence"][0]["outcome"], "PROVEN")
            self.assertEqual(report["base_commit"], base)

    def test_candidate_test_fixtures_are_overlaid_into_baseline(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            run_git(root, "init", "-q")
            run_git(root, "config", "user.email", "test@example.invalid")
            run_git(root, "config", "user.name", "ChangeProof test")
            (root / "app.py").write_text('def value():\n    return "old"\n', encoding="utf-8")
            run_git(root, "add", "app.py")
            run_git(root, "commit", "-qm", "base")
            base = run_git(root, "rev-parse", "HEAD")

            (root / "app.py").write_text('def value():\n    return "new"\n', encoding="utf-8")
            fixture_dir = root / "tests" / "fixtures"
            fixture_dir.mkdir(parents=True)
            (fixture_dir / "expected.txt").write_text("new\n", encoding="utf-8")
            (root / "tests" / "test_app.py").write_text(
                "from pathlib import Path\nfrom app import value\n\n"
                "def test_value():\n"
                "    expected = (Path(__file__).parent / 'fixtures' / 'expected.txt')"
                ".read_text().strip()\n"
                "    assert value() == expected\n",
                encoding="utf-8",
            )
            run_git(root, "add", "app.py", "tests")
            run_git(root, "commit", "-qm", "fix value and add fixture-backed test")

            report = verify(root, base, "HEAD", "python -m pytest", 30)
            self.assertEqual(report["summary"]["PROVEN"], 1)
            self.assertEqual(report["verdict"], "PROVEN")

    def test_verify_accepts_linked_git_worktree(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "source"
            root.mkdir()
            run_git(root, "init", "-q")
            run_git(root, "config", "user.email", "test@example.invalid")
            run_git(root, "config", "user.name", "ChangeProof test")
            (root / "app.py").write_text("def value():\\n    return 1\\n", encoding="utf-8")
            run_git(root, "add", "app.py")
            run_git(root, "commit", "-qm", "base")
            base = run_git(root, "rev-parse", "HEAD")

            (root / "app.py").write_text("def value():\\n    return 2\\n", encoding="utf-8")
            (root / "tests").mkdir()
            (root / "tests" / "test_app.py").write_text(
                "from app import value\\n\\ndef test_value():\\n    assert value() == 2\\n",
                encoding="utf-8",
            )
            run_git(root, "add", "app.py", "tests/test_app.py")
            run_git(root, "commit", "-qm", "change implementation and add test")
            worktree = Path(tmp) / "linked-worktree"
            run_git(root, "worktree", "add", "--detach", str(worktree), "HEAD")

            self.assertTrue((worktree / ".git").is_file())
            report = verify(worktree, base, "HEAD", "python -m pytest", 30)
            self.assertEqual(report["verdict"], "PROVEN")
            self.assertEqual(report["summary"]["PROVEN"], 1)

    def test_verify_rejects_changed_test_file_with_no_collected_cases(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            run_git(root, "init", "-q")
            run_git(root, "config", "user.email", "test@example.invalid")
            run_git(root, "config", "user.name", "ChangeProof test")
            (root / "app.py").write_text("VALUE = 1\n", encoding="utf-8")
            run_git(root, "add", "app.py")
            run_git(root, "commit", "-qm", "base")
            base = run_git(root, "rev-parse", "HEAD")

            (root / "tests").mkdir()
            (root / "tests" / "test_helpers.py").write_text(
                "HELPER_VALUE = 2\n", encoding="utf-8"
            )
            run_git(root, "add", "tests/test_helpers.py")
            run_git(root, "commit", "-qm", "add helper-only test module")

            with self.assertRaisesRegex(ChangeProofError, "no comparable JUnit test cases"):
                verify(root, base, "HEAD", "python -m pytest", 30)

    def test_verify_rejects_non_positive_timeout(self):
        with self.assertRaisesRegex(ChangeProofError, "positive number"):
            verify(Path("."), "base", "head", timeout=0)

    def test_timeout_with_byte_output_is_reported_cleanly(self):
        timeout = subprocess.TimeoutExpired(
            cmd=["pytest"],
            timeout=1,
            output=b"partial stdout",
            stderr=b"partial stderr",
        )
        with (
            patch("changeproof.runner.subprocess.run", side_effect=timeout),
            self.assertRaisesRegex(
                ChangeProofError, "(?s)partial stdout.*partial stderr"
            ),
        ):
            _run_pytest(Path("."), ["pytest"], Path("report.xml"), 1)


if __name__ == "__main__":
    unittest.main()
