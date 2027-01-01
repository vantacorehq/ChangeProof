"""Git export, test execution and report generation."""
from __future__ import annotations

import json
import os
import shlex
import shutil
import subprocess
import tarfile
import tempfile
from collections.abc import Sequence
from pathlib import Path

from .core import build_evidence, parse_junit

TEST_CONFIGS = {"pytest.ini", "tox.ini", "setup.cfg", "conftest.py", "pyproject.toml"}


class ChangeProofError(RuntimeError):
    pass


def git(root: Path, *args: str) -> str:
    result = subprocess.run(["git", *args], cwd=root, text=True, capture_output=True, check=False)
    if result.returncode:
        detail = result.stderr.strip() or result.stdout.strip()
        raise ChangeProofError(f"git {' '.join(args)} failed: {detail}")
    return result.stdout.rstrip("\n")


def resolve_commit(root: Path, ref: str) -> str:
    """Resolve a user-supplied ref to a commit before using it in Git commands."""
    if not ref:
        raise ChangeProofError("Git refs must not be empty.")
    return git(root, "rev-parse", "--verify", "--end-of-options", f"{ref}^{{commit}}")


def _is_test_file(path: str) -> bool:
    p = Path(path)
    return p.suffix == ".py" and (
        p.name == "conftest.py"
        or p.name.startswith("test_")
        or p.name.endswith("_test.py")
        or "tests" in p.parts
    )


def changed_files(root: Path, base: str, head: str) -> list[str]:
    raw = git(root, "diff", "--name-only", "--diff-filter=ACMR", "-z", f"{base}...{head}")
    return [path for path in raw.split("\0") if path]


def _export(root: Path, ref: str, destination: Path) -> None:
    archive = subprocess.run(
        ["git", "archive", "--format=tar", ref], cwd=root, capture_output=True, check=False
    )
    if archive.returncode:
        raise ChangeProofError(
            f"Cannot export {ref}: {archive.stderr.decode(errors='replace').strip()}"
        )
    import io

    with tarfile.open(fileobj=io.BytesIO(archive.stdout), mode="r:") as tar:
        for member in tar.getmembers():
            target = (destination / member.name).resolve()
            if not target.is_relative_to(destination.resolve()):
                raise ChangeProofError(f"Unsafe path in Git archive: {member.name}")
            if not (member.isdir() or member.isfile()):
                raise ChangeProofError(
                    f"Git archive contains an unsupported link or special file: {member.name}"
                )
        if hasattr(tarfile, "data_filter"):
            tar.extractall(destination, filter="data")
        else:
            tar.extractall(destination)


def _is_overlay_file(relative: Path) -> bool:
    """Return whether a path belongs to the candidate test/configuration snapshot."""
    return (
        "tests" in relative.parts
        or _is_test_file(relative.as_posix())
        or relative.name in TEST_CONFIGS
    )


def _overlay_head_tests(head_root: Path, baseline_root: Path) -> None:
    """Make the baseline run the candidate's tests, fixtures and pytest configuration.

    This is a mirror, not a one-way copy: files deleted by the candidate must not
    survive in the baseline snapshot, otherwise the two runs execute different
    test suites and the comparison can produce misleading evidence.
    """
    head_files = {
        path.relative_to(head_root)
        for path in head_root.rglob("*")
        if path.is_file() and _is_overlay_file(path.relative_to(head_root))
    }
    baseline_files = {
        path.relative_to(baseline_root)
        for path in baseline_root.rglob("*")
        if path.is_file() and _is_overlay_file(path.relative_to(baseline_root))
    }

    for relative in baseline_files - head_files:
        (baseline_root / relative).unlink()

    for relative in head_files:
        source = head_root / relative
        target = baseline_root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)


def _decode_timeout_stream(stream: str | bytes | None) -> str:
    if stream is None:
        return ""
    if isinstance(stream, bytes):
        return stream.decode("utf-8", errors="replace")
    return stream


def _run_pytest(
    project: Path, command: Sequence[str], junit_path: Path, timeout: int
) -> tuple[int, str]:
    if not command:
        raise ChangeProofError("Test command is empty.")
    executable = Path(command[0]).name.lower()
    is_pytest = executable in {"pytest", "py.test"} or (
        len(command) >= 3 and command[1:3] == ["-m", "pytest"]
    )
    if not is_pytest:
        raise ChangeProofError(
            "ChangeProof currently requires a pytest command so it can compare individual test outcomes."
        )
    args = list(command) + [f"--junitxml={junit_path}", "-q"]
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    try:
        result = subprocess.run(
            args,
            cwd=project,
            text=True,
            capture_output=True,
            timeout=timeout,
            env=env,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        output = (
            _decode_timeout_stream(exc.stdout)
            + "\n"
            + _decode_timeout_stream(exc.stderr)
        ).strip()
        raise ChangeProofError(f"pytest exceeded {timeout}s timeout: {output[-2000:]}") from exc
    output = (result.stdout + "\n" + result.stderr).strip()
    return result.returncode, output[-12000:]


def determine_verdict(counts: dict[str, int], base_exit_code: int, head_exit_code: int) -> str:
    """Require a clean candidate run before calling comparative evidence proven."""
    baseline_is_comparable = base_exit_code in {0, 1}
    candidate_is_clean = head_exit_code == 0
    has_proof = counts.get("PROVEN", 0) > 0
    has_blockers = counts.get("REGRESSION", 0) > 0 or counts.get("BROKEN", 0) > 0
    return (
        "PROVEN"
        if has_proof and not has_blockers and baseline_is_comparable and candidate_is_clean
        else "NEEDS_ATTENTION"
    )


def verify(
    root: Path,
    base: str,
    head: str,
    command_text: str = "python -m pytest",
    timeout: int = 180,
) -> dict:
    if timeout < 1:
        raise ChangeProofError("Timeout must be a positive number of seconds.")
    root = root.resolve()
    try:
        git(root, "rev-parse", "--show-toplevel")
    except ChangeProofError as exc:
        raise ChangeProofError("Run ChangeProof inside a Git working tree.") from exc
    base_commit = resolve_commit(root, base)
    head_commit = resolve_commit(root, head)
    changed = changed_files(root, base_commit, head_commit)
    test_paths = {p for p in changed if _is_test_file(p) and Path(p).name != "conftest.py"}
    if not test_paths:
        raise ChangeProofError(
            "No changed test files found in this range. Add or modify a test before asking "
            "ChangeProof to prove the change."
        )

    command = shlex.split(command_text)
    with tempfile.TemporaryDirectory(prefix="changeproof-") as tmp:
        temp = Path(tmp)
        base_dir, head_dir = temp / "base", temp / "head"
        base_dir.mkdir()
        head_dir.mkdir()
        _export(root, base_commit, base_dir)
        _export(root, head_commit, head_dir)
        _overlay_head_tests(head_dir, base_dir)

        base_xml, head_xml = temp / "base.xml", temp / "head.xml"
        base_code, base_output = _run_pytest(base_dir, command, base_xml, timeout)
        head_code, head_output = _run_pytest(head_dir, command, head_xml, timeout)
        base_cases, head_cases = parse_junit(base_xml), parse_junit(head_xml)
        evidence = build_evidence(base_cases, head_cases, test_paths)
        if not evidence:
            rendered = ", ".join(sorted(test_paths))
            raise ChangeProofError(
                "Pytest produced no comparable JUnit test cases for changed test files: "
                f"{rendered}. Check pytest collection and JUnit classname mapping."
            )
        counts = {
            key: sum(row.outcome == key for row in evidence)
            for key in ("PROVEN", "NOT_PROVEN", "BROKEN", "REGRESSION", "INCONCLUSIVE")
        }
        verdict = determine_verdict(counts, base_code, head_code)
        return {
            "schema_version": 1,
            "base": base,
            "head": head,
            "base_commit": base_commit,
            "head_commit": head_commit,
            "changed_files": changed,
            "changed_test_files": sorted(test_paths),
            "summary": counts,
            "verdict": verdict,
            "runs": {
                "base": {"exit_code": base_code, "tests": len(base_cases), "output": base_output},
                "head": {"exit_code": head_code, "tests": len(head_cases), "output": head_output},
            },
            "evidence": [row.to_dict() for row in evidence],
            "limitations": [
                "The same Python environment and installed dependencies are used for both snapshots.",
                "External services, time, randomness and environment-dependent tests can affect repeatability.",
                "PROVEN means the test distinguishes these two Git snapshots; it is not a formal proof of correctness.",
            ],
        }


def render_markdown(report: dict) -> str:
    summary = report["summary"]
    lines = [
        "# ChangeProof report",
        "",
        f"**Range:** `{report['base']}...{report['head']}`",
        f"**Verdict:** **{report['verdict']}**",
        "",
        "## Evidence summary",
        "",
        "| Proven | Not proven | Broken | Regression | Inconclusive |",
        "|---:|---:|---:|---:|---:|",
        (f"| {summary['PROVEN']} | {summary['NOT_PROVEN']} | {summary['BROKEN']} | "
         f"{summary['REGRESSION']} | {summary['INCONCLUSIVE']} |"),
        "",
        "## Changed tests",
        "",
    ]
    for item in report["evidence"]:
        lines += [
            f"### {item['outcome']}: `{item['nodeid']}`",
            "",
            f"Base: `{item['baseline']}` · Candidate: `{item['candidate']}`",
            "",
            item["explanation"],
            "",
        ]
    if not report["evidence"]:
        lines.append("No comparable test cases were reported for the changed test files.")
    lines += [
        "## Run details",
        "",
        (f"- Base tests: {report['runs']['base']['tests']} "
         f"(exit {report['runs']['base']['exit_code']})"),
        (f"- Candidate tests: {report['runs']['head']['tests']} "
         f"(exit {report['runs']['head']['exit_code']})"),
        "",
        "## Interpretation",
        "",
        *[f"- {item}" for item in report["limitations"]],
        "",
    ]
    return "\n".join(lines)


def write_report(report: dict, output: Path) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.suffix.lower() == ".json":
        output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    else:
        output.write_text(render_markdown(report), encoding="utf-8")
