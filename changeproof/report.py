"""JSON and Markdown evidence reports."""
from __future__ import annotations
import json
from datetime import datetime, timezone
from pathlib import Path

def build_report(repository: str, diff: dict, before_snapshot: dict, after_snapshot: dict,
                 before_tests: dict, after_tests: dict, verdict: str) -> dict:
    return {"schema_version": 1, "tool": {"name": "ChangeProof", "version": "0.1.0"},
            "generated_at": datetime.now(timezone.utc).isoformat(), "repository": repository,
            "change": diff, "snapshots": {"before": before_snapshot, "after": after_snapshot},
            "tests": {"before": before_tests, "after": after_tests}, "verdict": verdict,
            "limitations": ["A passing command covers only the supplied command and environment.",
                            "This comparison does not prove correctness, test quality, or causation.",
                            "Matching output hashes do not prove that tests exercised changed behavior."]}

def write_json(report: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")

def render_markdown(report: dict) -> str:
    change, before, after = report["change"], report["tests"]["before"], report["tests"]["after"]
    lines = ["# ChangeProof evidence report", "", f"- Repository: {report['repository']}",
             f"- Generated: {report['generated_at']}", f"- Verdict: **{report['verdict'].upper()}**",
             f"- Revisions: {change['base']} -> {change['head']}",
             f"- Diff: {change['files_changed']} files, +{change['additions']} / -{change['deletions']}",
             f"- Patch SHA-256: {change['patch_sha256']}", "", "## Test execution", "",
             "| Snapshot | Exit | Result | Duration | Output SHA-256 |", "|---|---:|---|---:|---|"]
    for name, item in (("Before", before), ("After", after)):
        lines.append(f"| {name} | {item['exit_code']} | {'PASS' if item['passed'] else 'FAIL'} | {item['duration_seconds']:.3f}s | {item['output_sha256']} |")
    lines.extend(["", "## Changed files", ""])
    for item in change["files"]:
        lines.append(f"- {item['path']} (+{item['additions']}, -{item['deletions']})")
    lines.extend(["", "## Interpretation", "", "This verdict compares the supplied test command only; it is not a proof of program correctness.", "", "## Limitations", ""])
    lines.extend(f"- {value}" for value in report["limitations"])
    return "\n".join(lines) + "\n"

def write_markdown(report: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_markdown(report), encoding="utf-8")
