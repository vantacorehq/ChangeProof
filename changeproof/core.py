"""Core primitives for ChangeProof's test-evidence analysis."""
from __future__ import annotations

import math
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass(frozen=True)
class JUnitCase:
    nodeid: str
    outcome: str
    duration: float = 0.0
    message: str = ""


@dataclass(frozen=True)
class Evidence:
    nodeid: str
    outcome: str
    baseline: str
    candidate: str
    explanation: str

    def to_dict(self) -> dict[str, str]:
        return asdict(self)


def parse_junit(path: Path) -> dict[str, JUnitCase]:
    """Read pytest/JUnit XML into a stable node-id keyed mapping."""
    if not path.is_file():
        raise FileNotFoundError(f"JUnit report was not produced: {path}")
    try:
        root = ET.parse(path).getroot()
    except ET.ParseError as exc:
        raise ValueError(f"JUnit report is malformed: {path}: {exc}") from exc

    cases: dict[str, JUnitCase] = {}
    for element in root.iter("testcase"):
        classname = element.attrib.get("classname", "")
        name = element.attrib.get("name", "<unnamed>")
        nodeid = f"{classname}::{name}" if classname else name
        failure = element.find("failure")
        error = element.find("error")
        skipped = element.find("skipped")
        if failure is not None:
            outcome, detail = "failed", failure.attrib.get("message", "") or (failure.text or "").strip()
        elif error is not None:
            outcome, detail = "error", error.attrib.get("message", "") or (error.text or "").strip()
        elif skipped is not None:
            outcome, detail = "skipped", skipped.attrib.get("message", "")
        else:
            outcome, detail = "passed", ""
        try:
            duration = float(element.attrib.get("time", "0"))
            if not math.isfinite(duration) or duration < 0:
                duration = 0.0
        except ValueError:
            duration = 0.0
        cases[nodeid] = JUnitCase(nodeid, outcome, duration, detail[:500])
    return cases


def classify(baseline: str, candidate: str) -> tuple[str, str]:
    """Classify whether a test distinguishes the base code from the change."""
    if baseline in {"failed", "error"} and candidate == "passed":
        return "PROVEN", "The test fails against the base code and passes against the candidate."
    if baseline == "passed" and candidate == "passed":
        return "NOT_PROVEN", "The test passes on both versions; it does not demonstrate this change."
    if baseline == "passed" and candidate in {"failed", "error"}:
        return "REGRESSION", "The test passes on the base code but fails against the candidate."
    if baseline in {"failed", "error"} and candidate in {"failed", "error"}:
        return "BROKEN", "The test fails on both versions; it cannot prove the change."
    if "skipped" in {baseline, candidate}:
        return "INCONCLUSIVE", "The test was skipped in at least one run."
    return "INCONCLUSIVE", f"The outcomes ({baseline}, {candidate}) are not conclusive."


def build_evidence(
    base: dict[str, JUnitCase], head: dict[str, JUnitCase], candidate_paths: set[str]
) -> list[Evidence]:
    """Compare tests whose source files changed in the commit range."""
    rows: list[Evidence] = []
    for nodeid in sorted(set(base) | set(head)):
        module = nodeid.split("::", 1)[0].replace("\\", "/")
        # Some JUnit producers use a file path; pytest normally emits a dotted
        # Python module (optionally followed by a test class), not a filesystem path.
        matches = False
        for candidate in candidate_paths:
            module_name = Path(candidate).with_suffix("").as_posix().replace("/", ".")
            if (
                module == candidate
                or module.endswith("/" + candidate)
                or module == module_name
                or module.startswith(module_name + ".")
            ):
                matches = True
                break
        if not matches:
            continue
        before = base.get(nodeid)
        after = head.get(nodeid)
        if before is None or after is None:
            rows.append(
                Evidence(
                    nodeid,
                    "INCONCLUSIVE",
                    before.outcome if before else "missing",
                    after.outcome if after else "missing",
                    "The test exists in only one run; its identity could not be compared.",
                )
            )
            continue
        outcome, explanation = classify(before.outcome, after.outcome)
        rows.append(Evidence(nodeid, outcome, before.outcome, after.outcome, explanation))
    return rows
