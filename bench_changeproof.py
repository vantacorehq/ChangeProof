from __future__ import annotations

import tempfile
import time
from pathlib import Path

from changeproof.core import parse_junit

CASES = 5_000
SAMPLES = 51


def percentile(values: list[int], percent: int) -> int:
    ordered = sorted(values)
    return ordered[((len(ordered) - 1) * percent + 99) // 100]


def main() -> None:
    xml = ["<testsuite>"]
    xml.extend(
        f'<testcase classname="tests.test_module_{index % 25}" name="test_case_{index}" time="0.001"/>'
        for index in range(CASES)
    )
    xml.append("</testsuite>")
    payload = "".join(xml)
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "large-junit.xml"
        path.write_text(payload, encoding="utf-8")
        durations = []
        for _ in range(SAMPLES):
            started = time.perf_counter_ns()
            parsed = parse_junit(path)
            durations.append(time.perf_counter_ns() - started)
            if len(parsed) != CASES:
                raise RuntimeError(f"parser returned {len(parsed)} cases, expected {CASES}")
        p50 = percentile(durations, 50)
        p99 = percentile(durations, 99)
        print(
            f"changeproof-junit: cases={CASES} samples={SAMPLES} bytes={path.stat().st_size} "
            f"throughput_p50={CASES * 1e9 / p50:.0f} cases/s "
            f"latency_p50={p50 / CASES / 1e3:.3f} us/case "
            f"latency_p99={p99 / CASES / 1e3:.3f} us/case"
        )


if __name__ == "__main__":
    main()
