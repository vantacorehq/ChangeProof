# ChangeProof

**Evidence-driven regression verification for Git changes.**

ChangeProof runs the same test command against two immutable Git revisions, compares the outcomes, and emits JSON and Markdown evidence. It is designed for code review and CI pipelines where a test result should be tied to exact source snapshots.

## Capabilities

- Resolve branches, tags, and commits to immutable commit IDs.
- Export tracked source snapshots without changing the working tree.
- Record Git tree IDs and SHA-256 hashes of source archives.
- Summarize changed paths and line counts; hash the binary-capable patch.
- Run one supplied test command independently on baseline and candidate.
- Capture argv, exit codes, durations, stdout/stderr, timeouts, and output hashes.
- Classify results as verified, regression, improvement, or inconclusive.
- Produce machine-readable JSON and review-friendly Markdown reports.

## Requirements

- Python 3.10+
- Git on PATH
- No runtime third-party dependencies

## Install

```bash
python -m pip install .
```

Development setup:

```bash
python -m pip install -e ".[dev]"
python -m pytest
```

## Quick start

Run inside a Git repository:

```bash
changeproof verify \
  --repo . \
  --base origin/main \
  --head HEAD \
  --test "python -m pytest" \
  --json artifacts/changeproof.json \
  --markdown artifacts/changeproof.md
```

The same command is available without installing the console entry point:

```bash
python -m changeproof.cli verify --base origin/main --head HEAD --test "python -m pytest"
```

The test command is parsed into an argument vector and launched **without a shell**. Pipes, redirects, shell operators, variable expansion, and shell built-ins are not interpreted. Put multi-step test logic in an executable script.

## Verdicts

| Verdict | Meaning |
|---|---|
| `verified` | The supplied command passed on both snapshots. |
| `regression` | Baseline passed; candidate failed or timed out. |
| `improvement` | Baseline failed or timed out; candidate passed. |
| `inconclusive` | Both runs failed, so the comparison cannot isolate a change-related failure. |

## CLI

```text
changeproof verify --base REV [--head REV] --test COMMAND
                   [--repo PATH] [--timeout SECONDS]
                   [--json PATH] [--markdown PATH]
                   [--fail-on-regression]
```

- `--base`: required baseline revision.
- `--head`: candidate revision; defaults to `HEAD`.
- `--test`: required command string, split using Python's `shlex`.
- `--timeout`: per-snapshot timeout from 1 to 86400 seconds; default 300.
- `--fail-on-regression`: return exit code 1 for a detected regression.

Exit codes: 0 for verified/improvement (and regression in default mode), 1 for strict regression, 2 for invalid input, execution/setup errors, or inconclusive comparison.

## Evidence format

Each report records resolved commits, tree IDs, source archive hashes, changed paths, line counts, patch digest, exact test argv, process results, output digests, generation timestamp, tool version, verdict, and interpretation limits.

Raw test output is included in JSON for diagnosis. Review reports before sharing: test output may contain local paths, environment details, or secrets printed by the test suite.

## Execution and security model

ChangeProof executes the test command you provide. Treat repository code and test suites as executable, potentially untrusted code. Use a disposable container or CI runner with restricted credentials and network access when inspecting untrusted changes. ChangeProof does not create a sandbox or make hostile code safe.

Snapshots contain tracked files from Git archives. Untracked files, submodule contents, Git LFS objects, and repository-specific build services are not reproduced. Symlinks and hard links in exported archives are rejected.

## Scope and limitations

ChangeProof compares the outcomes of a supplied command. It does not prove program correctness, test quality, security, or causation. A passing command only provides evidence for that command in the recorded environment. Matching output hashes do not prove that tests exercised changed behavior.

## License

MIT. See [LICENSE](LICENSE).
