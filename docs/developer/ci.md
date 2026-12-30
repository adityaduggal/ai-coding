# CI: what runs where

CI is the gate. Local checks give fast feedback, but they can be skipped
(`--no-verify`) and they differ by machine. A Windows-only pass hid a test that
fails on Linux in #183.

| Check | Local | CI |
| --- | --- | --- |
| pre-commit hooks (format, lint, commitlint) | on `git commit` | `pre-commit / run`, on the changed files |
| unit tests | `python3 scripts/finish-commands.py --test` | `lint` job, `pytest -n auto` |
| doc, gitignore, adapter and token checks | `python3 scripts/...` | `lint` job |
| commit and PR title format | commit-msg hook | `Commit format` workflow |
| security (gitleaks, pip-audit, semgrep) | not run | `Security` workflow |

## How CI keeps fast

- `push` runs only for `master` and `version-*`. A pull request runs through
  `pull_request` once per push.
- A new push to a pull request cancels the old run (`concurrency`). Runs on
  `master` are never cancelled.
- `lint` installs from `requirements-ci.txt` with the pip cache, and caches the
  gitleaks binary.
- Unit tests run in parallel (`pytest-xdist`).
- A pull request that changes only `docs/` or `*.md` skips the unit tests. The
  `lint` job still runs, so the required check name still reports as passed.

The required check names are `lint` and `pre-commit / run`
(`docs/developer/branch-protection.md`). Do not rename them.

## Docs check of an app

`.github/workflows/docs-check-reusable.yml` lints the docs, checks the links, limits
the asset sizes and fails a pull request that changes app code without docs
(`docs/specs/doc-generator.md`). An app calls it from `.github/workflows/docs.yml`:

```yaml
name: docs
on:
  push:
    branches: ["version-*"]
  pull_request:
    types: [opened, synchronize, reopened, labeled, unlabeled]
jobs:
  docs:
    uses: adityaduggal/ai-coding/.github/workflows/docs-check-reusable.yml@master
```

An app can override the lint rules with its own `.markdownlint-cli2.jsonc`.
