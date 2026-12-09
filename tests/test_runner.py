import subprocess
import tempfile
import unittest
from pathlib import Path

from changeproof.runner import verify


def run_git(root: Path, *args: str) -> str:
    result = subprocess.run(["git", *args], cwd=root, text=True, capture_output=True, check=True)
    return result.stdout.strip()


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


if __name__ == "__main__":
    unittest.main()
