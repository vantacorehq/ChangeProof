# Changelog

## 0.2.0 — 2026-12-09

- Hardened Git ref handling by resolving refs to immutable commit IDs before diff and archive operations.
- Improved JUnit parsing for namespace-qualified reports and pytest module names without package prefixes.
- Rejects empty or unmatched evidence instead of reporting an ambiguous result.
- A PROVEN verdict now requires a clean candidate suite and a comparable baseline run.
- CI now builds source and wheel distributions and smoke-tests the installed wheel.
- Added a reusable composite GitHub Action for pull-request workflows.

## 0.1.0 — 2026-12-09

- Initial CLI for comparing candidate tests against base and candidate Git snapshots.
- JUnit XML parsing and per-test evidence classification.
- JSON and Markdown reports.
- Standard-library core with pytest as the project test runner.
