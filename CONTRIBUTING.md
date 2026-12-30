# Contributing

1. Install the tools: `make setup`, or `scripts/setup.ps1` on Windows.
2. Install the hooks: `uv run --no-sync pre-commit install`.
3. Work on a branch, one logical change per commit, with [Conventional Commits](https://www.conventionalcommits.org) in English.
4. Before opening a pull request, run `make check` and `make test` (`scripts/check.ps1` and `scripts/test.ps1` on Windows).

Rules that reviews look for:

- A feature, detector or model uses the past only. Add it to the causality tests.
- A bearing is never on both sides of a split.
- Choices are made on the learning bearings. The test bearings are not used for tuning.
- No text names a damaged bearing part as a fact: the data does not contain it.
- Recordings, secrets and trained networks are never committed.
