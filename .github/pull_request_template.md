## What this changes

<!-- One or two sentences. Link the issue it closes. -->

## How it was checked

- [ ] `ruff check .` and `ruff format --check .`
- [ ] `mypy` in `pipeline/` and `web/`
- [ ] `pytest` with `SCALESEAL_TEST_DATABASE_URL` set
- [ ] For a new adapter: a fixture from the real source and tests for its parser
- [ ] For a release-worthy change: an entry under `## [Unreleased]` in `CHANGELOG.md`
