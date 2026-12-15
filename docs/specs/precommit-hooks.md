---
title: Pre-commit Hooks
status: in-progress
created: 2026-08-31
updated: 2026-12-10
---

## Why

The apps have no shared lint or pre-commit setup. Style differs from file to
file, and nothing stops a bad commit before CI. Frappe maintains a good
toolchain. If we copy it without change, we get its fixes for free, and a diff
against upstream shows our own changes.

This spec covers #15: the base files. The overlays (#16), the merge script
(#17), commitlint (#13) and CI (#21) are separate issues and are not in scope.

## Design

See [[frappe-apps-governance]] §3. The frappe version-16 pre-commit config is
the base, with a small overlay for each Frappe major (`standards/frappe/v13/`).

### Base files

`standards/frappe/base/` holds copies of the frappe `version-16` files, with
no edits:

| File | Source | Content |
|---|---|---|
| `.pre-commit-config.yaml` | `.pre-commit-config.yaml` | pre-commit-hooks v6.0.0, ruff v0.14.10, prettier v2.7.1, eslint v8.44.0, commitlint v9.23.0 |
| `ruff.toml` | the `[tool.ruff]` blocks of `pyproject.toml` | Rules, ignores and format options. The apps paste it into `pyproject.toml` (#17). |
| `.editorconfig` | `.editorconfig` | Tabs |
| `.eslintrc` | `.eslintrc` | ESLint rules |
| `SOURCE.md` | written by us | The frappe commit, the date, and a SHA-256 for each file |

Pinned source: `frappe/frappe` `version-16` at commit
`314dec450f578db4f4cd1987b152563648b32010` (2026-12-09). A pin is a commit
SHA, never a branch name.

### Upstream values that do not fit an app

The base keeps them. The overlay or the merge script changes them, so a diff
against upstream stays small and honest:

- `ruff.toml` has `target-version = "py314"`. The v13 overlay sets `py38` (#16).
- The config has `files: "frappe.*"`, `--branch develop`, the `island-tests`
  hook and `frappe/...` path excludes. These only make sense in the frappe
  repo. The merge script (#17) drops or rewrites them for an app.
- The commitlint hook has `additional_dependencies: ['conventional-changelog-conventionalcommits']`.
  It crashes under Node 26 and our config needs no preset. The v13 overlay (#16)
  and the merge script (#17) drop it, as ai-coding does (#92).
- The `ci:` block (autoupdate, `skip`) is for pre-commit.ci. We do not use it.

### Update the base

`scripts/update-frappe-base.py <commit sha>` downloads the files at that
commit with `gh api`, writes them, and rewrites `SOURCE.md`. A bump is one
commit: new files and new hashes together.

### Secrets and personal IDs

gitleaks (#57) is not in the base, because the base has no
edits. The merge script (#17) adds both hooks from ai-coding to the merged
`.pre-commit-config.yaml`. This keeps the base a pure copy.

### Tests

`tests/test_frappe_base.py` checks that:

- each file in `SOURCE.md` exists and its SHA-256 matches. This catches an
  edit made by hand.
- `SOURCE.md` names a 40-character commit SHA.
- `.pre-commit-config.yaml` parses and lists the five repos in the issue.

The test does not call the network.

## Tasks

- [x] Write `scripts/update-frappe-base.py` and a test for its output format
- [x] Run it at the pinned commit to create `standards/frappe/base/`
- [x] Write `tests/test_frappe_base.py`
- [x] Add `docs/developer/precommit-base.md`: what the base is and how to bump it
- [x] Check the base adds no hook of ours
- [x] #17: `scripts/apply-precommit.py` with `--check`, and `standards/frappe/v13/overlay.json` (the #16 values)
- [ ] Set status to `done` when #15 merges

## Open Questions

- Decided in #17: the gitleaks hook is the last repo of the same file, and the script copies `.gitleaks.toml`.
- Is `.eslintrc` needed? Frappe v16 may move to a flat config. It exists at
  the pinned commit, so we copy it. Check again at the next bump.
