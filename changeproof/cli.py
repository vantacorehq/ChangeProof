from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .runner import ChangeProofError, verify, write_report


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="changeproof", description="Check whether changed tests distinguish a code change from its base revision.")
    p.add_argument("--version", action="version", version="%(prog)s 0.2.0")
    sub = p.add_subparsers(dest="command", required=True)
    run = sub.add_parser("verify", help="run changed tests against base code and candidate code")
    run.add_argument("--base", default="origin/main", help="base Git ref (default: origin/main)")
    run.add_argument("--head", default="HEAD", help="candidate Git ref (default: HEAD)")
    run.add_argument("--test-command", default="python -m pytest", help="pytest command (default: python -m pytest)")
    run.add_argument("--timeout", type=int, default=180, help="timeout per test run in seconds")
    run.add_argument("--format", choices=("text", "json", "markdown"), default="text")
    run.add_argument("--output", type=Path, help="write report to this path")
    return p


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    if args.timeout < 1:
        parser().error("--timeout must be positive")
    try:
        report = verify(Path.cwd(), args.base, args.head, args.test_command, args.timeout)
    except (ChangeProofError, FileNotFoundError, OSError, ValueError) as exc:
        print(f"changeproof: error: {exc}", file=sys.stderr)
        return 2
    if args.output:
        output = args.output
        if args.format == "json" and output.suffix.lower() != ".json":
            output = output.with_suffix(".json")
        write_report(report, output)
        print(f"Report written to {output}")
    elif args.format == "json":
        print(json.dumps(report, indent=2, ensure_ascii=False))
    elif args.format == "markdown":
        from .runner import render_markdown
        print(render_markdown(report))
    else:
        summary = report["summary"]
        print(f"ChangeProof · {report['base']}...{report['head']}")
        print(f"Verdict: {report['verdict']}")
        print("  " + "  ".join(f"{k}: {v}" for k, v in summary.items()))
        for item in report["evidence"]:
            print(f"{item['outcome']:13} {item['nodeid']}")
            print(f"              {item['explanation']}")
    return 0 if report["verdict"] == "PROVEN" else 1


if __name__ == "__main__":
    raise SystemExit(main())
