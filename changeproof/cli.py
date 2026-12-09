"""ChangeProof command-line interface."""
from __future__ import annotations
import argparse
import json
import sys
import tempfile
from pathlib import Path
from . import __version__
from .git import GitError, make_snapshot, summarize_diff
from .report import build_report, write_json, write_markdown
from .runner import classify, run_tests

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="changeproof", description="Compare test results across two Git revisions.")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="action", required=True)
    verify = sub.add_parser("verify", help="Run one test command against baseline and candidate snapshots.")
    verify.add_argument("--repo", type=Path, default=Path.cwd())
    verify.add_argument("--base", required=True)
    verify.add_argument("--head", default="HEAD")
    verify.add_argument("--test", required=True, help="Command parsed as argv; no shell expansion is performed.")
    verify.add_argument("--timeout", type=int, default=300)
    verify.add_argument("--json", type=Path, default=Path("changeproof-report.json"))
    verify.add_argument("--markdown", type=Path, default=Path("changeproof-report.md"))
    verify.add_argument("--fail-on-regression", action="store_true")
    return parser

def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    repo = args.repo.resolve()
    try:
        diff = summarize_diff(repo, args.base, args.head)
        with tempfile.TemporaryDirectory(prefix="changeproof-") as temp:
            root = Path(temp)
            before = make_snapshot(repo, args.base, root / "before")
            after = make_snapshot(repo, args.head, root / "after")
            old_tests = run_tests(args.test, before.path, args.timeout)
            new_tests = run_tests(args.test, after.path, args.timeout)
            verdict = classify(old_tests, new_tests)
            report = build_report(str(repo), diff,
                {"revision": before.revision, "tree": before.tree, "archive_sha256": before.archive_sha256},
                {"revision": after.revision, "tree": after.tree, "archive_sha256": after.archive_sha256},
                old_tests.to_dict(), new_tests.to_dict(), verdict)
        write_json(report, args.json)
        write_markdown(report, args.markdown)
        print(json.dumps({"verdict": verdict, "json": str(args.json), "markdown": str(args.markdown)}, indent=2))
        if args.fail_on_regression and verdict == "regression": return 1
        return 2 if verdict == "inconclusive" else 0
    except (GitError, OSError, ValueError) as exc:
        print(f"changeproof: error: {exc}", file=sys.stderr)
        return 2

if __name__ == "__main__":
    raise SystemExit(main())
