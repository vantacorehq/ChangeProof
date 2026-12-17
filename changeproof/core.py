"""Core primitives for ChangeProof's test-evidence analysis."""
from __future__ import annotations

import math
import xml.etree.ElementTree as ET
from collections import Counter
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


def _local_name(tag: str) -> str:
    """Return an XML local name, including for namespace-qualified JUnit."""
    return tag.rsplit("}", 1)[-1]


def _child(element: ET.Element, name: str) -> ET.Element | None:
    return next((item for item in element if _local_name(item.tag) == name), None)


MAX_JUNIT_BYTES = 64 * 1024 * 1024


def parse_junit(path: Path) -> dict[str, JUnitCase]:
    """Read a bounded JUnit XML report into a stable node-id keyed mapping."""
    if not path.is_file():
        raise FileNotFoundError(f"JUnit report was not produced: {path}")
    with path.open("rb") as report:
        payload = report.read(MAX_JUNIT_BYTES + 1)
    if len(payload) > MAX_JUNIT_BYTES:
        raise ValueError(
            f"JUnit report exceeds the {MAX_JUNIT_BYTES}-byte safety limit: {path}"
        )
    if b"<!DOCTYPE" in payload or b"<!ENTITY" in payload:
        raise ValueError("JUnit report must not contain DTD or entity declarations")
    try:
        root = ET.fromstring(payload)
    except ET.ParseError as exc:
        raise ValueError(f"JUnit report is malformed: {path}: {exc}") from exc

    cases: dict[str, JUnitCase] = {}
    for element in root.iter():
        if _local_name(element.tag) != "testcase":
            continue
        classname = element.attrib.get("classname", "")
        name = element.attrib.get("name", "<unnamed>")
        nodeid = f"{classname}::{name}" if classname else name
        if nodeid in cases:
            raise ValueError(f"JUnit report contains duplicate test identity: {nodeid}")
        failure = _child(element, "failure")
        error = _child(element, "error")
        skipped = _child(element, "skipped")
        if failure is not None:
            outcome = "failed"
            detail = failure.attrib.get("message", "") or (failure.text or "").strip()
        elif error is not None:
            outcome = "error"
            detail = error.attrib.get("message", "") or (error.text or "").strip()
        elif skipped is not None:
            outcome = "skipped"
            detail = skipped.attrib.get("message", "") or (skipped.text or "").strip()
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


def _matches_changed_test(nodeid: str, candidate_paths: set[str], unique_stems: set[str]) -> bool:
    module = nodeid.split("::", 1)[0].replace("\\", "/")
    dotted_module = module.replace("/", ".")
    for candidate in candidate_paths:
        normalized = candidate.replace("\\", "/")
        module_name = Path(normalized).with_suffix("").as_posix().replace("/", ".")
        if (
            module == normalized
            or module.endswith("/" + normalized)
            or dotted_module == module_name
            or dotted_module.startswith(module_name + ".")
        ):
            return True

        # pytest may omit the tests/ package prefix from JUnit classname when
        # the test directory is not a Python package. Only use the basename
        # when it is unique among changed test files; never guess on collisions.
        stem = Path(normalized).stem
        if stem in unique_stems and (
            dotted_module == stem or dotted_module.startswith(stem + ".")
        ):
            return True
    return False


def build_evidence(
    base: dict[str, JUnitCase], head: dict[str, JUnitCase], candidate_paths: set[str]
) -> list[Evidence]:
    """Compare JUnit cases belonging to changed test files."""
    stem_counts = Counter(Path(path).stem for path in candidate_paths)
    unique_stems = {stem for stem, count in stem_counts.items() if count == 1}
    rows: list[Evidence] = []
    for nodeid in sorted(set(base) | set(head)):
        if not _matches_changed_test(nodeid, candidate_paths, unique_stems):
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
