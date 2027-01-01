# ChangeProof

[![CI](https://github.com/vantacorehq/ChangeProof/actions/workflows/ci.yml/badge.svg)](https://github.com/vantacorehq/ChangeProof/actions/workflows/ci.yml) ![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white) ![License: MIT](https://img.shields.io/badge/License-MIT-8A7BDA)

<p align="center">
  <img src="docs/architecture.svg" alt="Change verification pipeline" width="100%">
</p>
Comparative evidence that a changed test distinguishes the candidate implementation from its base revision.

ChangeProof is a local Git and pytest tool. It runs candidate tests against both the base snapshot and the candidate snapshot, then reports whether the tests detect the change.

## Quick start

Requirements: Python 3.10+, Git on `PATH`, pytest, and the target project's test dependencies.

```bash
python -m pip install '.[dev]'
git fetch origin
changeproof verify --base origin/main
```

Without installing the CLI:

```bash
python -m changeproof verify --base origin/main --format markdown
```

Write a JSON report:

```bash
changeproof verify --base origin/main --format json --output changeproof-report.json
```

## Verification model

1. Resolves the supplied base and candidate refs to immutable commit IDs.
2. Reads the Git diff and requires at least one changed test file (`test_*.py`, `*_test.py`, or a file under `tests/`).
3. Exports both snapshots into temporary directories.
4. Copies candidate test modules, the complete candidate `tests/` tree (including fixtures), root and nested `conftest.py` files, and pytest configuration into the base snapshot.
5. Runs pytest in both snapshots and compares JUnit XML by test case.

| Verdict | Base snapshot | Candidate snapshot | Interpretation |
|---|---|---|---|
| `PROVEN` | fails | passes | Test distinguishes the change |
| `NOT_PROVEN` | passes | passes | Test does not demonstrate the change |
| `BROKEN` | fails | fails | Test cannot prove the change yet |
| `REGRESSION` | passes | fails | Candidate introduced a test failure |
| `INCONCLUSIVE` | skipped or missing | any | Insufficient comparable evidence |

The command exits 0 only when at least one changed test is `PROVEN`, there are no `BROKEN` or `REGRESSION` results, the candidate suite exits cleanly, and the baseline exits with pytest's normal pass/fail status (0 or 1). It exits 1 when the report needs attention and 2 for execution or configuration errors.

## GitHub Actions

ChangeProof can run as a composite action in a pull-request workflow. Fetch full Git history and install the target project's test dependencies before invoking it; ChangeProof does not guess or install project-specific dependencies.

```yaml
name: Change evidence
on:
  pull_request:
jobs:
  changeproof:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - run: python -m pip install pytest
      - uses: vantacorehq/ChangeProof@main
        with:
          base-ref: ${{ github.event.pull_request.base.sha }}
          head-ref: ${{ github.event.pull_request.head.sha }}
          report-path: changeproof-report.md
      - if: always()
        uses: actions/upload-artifact@v4
        with:
          name: changeproof-report
          path: changeproof-report.md
```

The action fails the job when evidence needs attention. The Markdown report can be uploaded as a workflow artifact.

## Interpretation and limitations

`PROVEN` is comparative test evidence, not a formal proof of implementation correctness. Tests that depend on network services, clocks, randomness, external state, or machine-specific configuration can be noisy. Keep fixtures deterministic and isolate external dependencies.

Both snapshots run with the same interpreter and installed environment. ChangeProof currently targets Python/pytest projects. `bench_changeproof.py` measures bounded JUnit parsing over 5,000 cases and reports p50/p99 latency and p50 throughput; CI archives the Python 3.12 measurements.

## Development

```bash
python -m pip install -e '.[dev]'
python -m unittest discover -s tests -v
ruff check .
python bench_changeproof.py
```

## Security and data handling

- ChangeProof itself makes no network calls.
- Git snapshots are extracted into temporary directories and removed automatically.
- Test commands execute project code. Run it only on repositories and test suites you trust.
- Source code, test output, and reports are not uploaded by the tool.

## License

MIT. See [LICENSE](LICENSE).
