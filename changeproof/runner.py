"""Run a supplied test command on both immutable source snapshots."""
from __future__ import annotations
import hashlib
import shlex
import subprocess
import time
from dataclasses import asdict, dataclass
from pathlib import Path

@dataclass(frozen=True)
class TestResult:
    command: list[str]
    exit_code: int
    duration_seconds: float
    stdout: str
    stderr: str
    output_sha256: str
    timed_out: bool
    @property
    def passed(self) -> bool:
        return self.exit_code == 0 and not self.timed_out
    def to_dict(self) -> dict:
        result = asdict(self)
        result["passed"] = self.passed
        return result

def run_tests(command: str, cwd: Path, timeout: int = 300) -> TestResult:
    if not command.strip():
        raise ValueError("Test command cannot be empty.")
    if not 1 <= timeout <= 86400:
        raise ValueError("Timeout must be between 1 and 86400 seconds.")
    argv = shlex.split(command, posix=True)
    if not argv:
        raise ValueError("Test command has no executable.")
    started, timed_out = time.monotonic(), False
    try:
        p = subprocess.run(argv, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
        code, out, err = p.returncode, p.stdout, p.stderr
    except subprocess.TimeoutExpired as exc:
        timed_out, code = True, 124
        out = exc.stdout.decode("utf-8", "replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        err = exc.stderr.decode("utf-8", "replace") if isinstance(exc.stderr, bytes) else (exc.stderr or "")
        err += f"\nChangeProof: command exceeded {timeout}s timeout."
    except OSError as exc:
        code, out, err = 127, "", f"Unable to start test command: {exc}"
    digest = hashlib.sha256((out + "\0" + err).encode("utf-8")).hexdigest()
    return TestResult(argv, code, time.monotonic() - started, out, err, digest, timed_out)

def classify(before: TestResult, after: TestResult) -> str:
    if before.passed and not after.passed: return "regression"
    if not before.passed and after.passed: return "improvement"
    if before.passed and after.passed: return "verified"
    return "inconclusive"
