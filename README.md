<div align="center">

# ChangeProof

**Do your tests actually prove the change?**

A local Git + pytest tool that runs changed tests against the base code and the candidate code, then reports whether they distinguish the two.

[![CI](https://github.com/vantacorehq/ChangeProof/actions/workflows/ci.yml/badge.svg)](https://github.com/vantacorehq/ChangeProof/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/license-MIT-64748b.svg)](LICENSE)

</div>

Current version: `0.2.0`.\n\n## The problem

A green test suite does not necessarily mean a change is protected. A newly added test can pass even when the old implementation is still present. ChangeProof checks that distinction instead of counting green checks.

## Quick start

```bash
python -m pip install '.[dev]'
git fetch origin
changeproof verify --base origin/main
```

Or without installing the CLI:

```bash
python -m changeproof verify --base origin/main --format markdown
```

Write a machine-readable report:

```bash
changeproof verify --base origin/main --format json --output changeproof-report.json
```

## How it works

1. Resolves both user-supplied refs to immutable commit IDs, then reads the Git diff between those commits. The report records both refs and resolved IDs.
2. Requires at least one changed test file (`test_*.py`, `*_test.py`, or a file under `tests/`).
3. Exports both Git snapshots into temporary directories.
4. Copies the complete candidate `tests/` tree (including fixture data), test modules, root/nested `conftest.py` files, and pytest configuration into the base snapshot, so the same candidate tests run against old and new production code.
5. Runs pytest in both snapshots and parses JUnit XML by test case.
6. Classifies comparable tests:

| Result | Base code | Candidate code | Meaning |
|---|---|---|---|
| `PROVEN` | fails | passes | Test distinguishes the change |
| `NOT_PROVEN` | passes | passes | Test does not demonstrate the change |
| `BROKEN` | fails | fails | Test cannot prove the change yet |
| `REGRESSION` | passes | fails | Candidate introduced a test failure |
| `INCONCLUSIVE` | skipped/missing | any | Insufficient comparable evidence |

The command exits `0` only when at least one changed test is `PROVEN`, there are no `BROKEN` or `REGRESSION` results, the candidate suite exits cleanly, and the baseline exits with pytest's normal pass/fail status (`0` or `1`). A candidate suite with unrelated collection or execution failures cannot receive a `PROVEN` verdict. It exits `1` when the report needs attention and `2` for an execution/configuration error.

## GitHub Actions

ChangeProof can run as a composite action in a pull-request workflow. Fetch full
Git history and install the target project's test dependencies before invoking
the action; ChangeProof deliberately does not guess or install project-specific
dependencies.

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
      - run: python -m pip install pytest  # plus your project's test dependencies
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

The action fails the job when evidence needs attention. The generated Markdown
report is available at the configured path and can be uploaded as an artifact.

## Requirements

- Python 3.10+
- Git available on `PATH`
- pytest and the project's test dependencies installed in the current Python environment
- A base ref and candidate ref present locally (fetch remote refs first)

ChangeProof currently targets Python/pytest repositories. Both snapshots run with the same interpreter and installed environment; this keeps the tool small and makes the comparison reproducible within one environment.

## Important interpretation

`PROVEN` is comparative evidence, not a formal proof that the implementation is correct. Tests that depend on network services, clocks, randomness, external state, or machine-specific configuration may produce noisy results. Keep test fixtures deterministic and isolate external dependencies.

The base snapshot receives candidate test files and pytest configuration, but retains the base production code. This is the key comparison: **the new test must fail before the change and pass after it**.

## GitHub topics

The repository is categorized with focused topics so developers searching for test engineering and Python tooling can find it:

`python` `pytest` `testing` `test-quality` `regression-testing` `test-coverage` `mutation-testing` `git` `developer-tools` `software-quality` `continuous-integration` `quality-assurance` `test-automation` `cli` `test-engineering`

These topics describe implemented functionality; ChangeProof does not claim AI, security scanning, or language support it does not provide. The canonical topic list is also stored in [`.github/topics`](.github/topics).

## Development

```bash
python -m pip install -e '.[dev]'
python -m unittest discover -s tests -v
ruff check .
```

## Security and data handling

- No network calls are made by ChangeProof itself.
- Git snapshots are extracted into temporary directories and removed automatically.
- Test commands execute project code. Run ChangeProof only on repositories and test suites you trust.
- The tool does not upload source code, test output, or reports.

## License

MIT. See [LICENSE](LICENSE).
