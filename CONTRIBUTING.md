# Contributing

1. Open an issue for substantial behavior changes.
2. Keep the core dependency-free; optional development tools belong in the `dev` extra.
3. Add deterministic tests for every behavior change.
4. Run `python -m unittest discover -s tests -v`, `ruff check .`, and `python -m compileall -q changeproof`.
5. Do not include real secrets, private repositories, or customer data in fixtures.

Bug reports should include the exact command, Git refs, Python/Git/pytest versions, and a minimal reproducible repository.
