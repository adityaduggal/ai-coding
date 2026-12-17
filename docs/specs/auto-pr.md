---
title: Push and open a pull request on commit
status: superseded
created: 2026-12-10
updated: 2026-12-10
---

## Why

A finished commit that stays local is lost work when the worktree goes. Pushing
and opening a pull request by hand after each commit is a fixed sequence, so a
script does it (`rules/scripts-over-skills.md`). The user then only reviews and
merges.

## Design

`scripts/ship-branch.py` runs from a git `post-commit` hook (`.githooks/post-commit`).
After each commit on a short-lived branch it:

1. Pushes the branch with `git push -u origin <branch>`.
2. Opens a draft pull request if the branch has none, against the repo's
   default branch. The title is the subject of the first commit on the branch.
   The body lists the commits and has `Closes #N` when the branch name is
   `<type>/<issue#>-<slug>`.
3. Prints the commands to merge:
   `gh pr ready N && gh pr merge N --squash` (plus `--auto` only when the repo allows auto-merge). The script never merges
   (`rules/git-branches.md`: the user merges).

It does nothing on `master`, `main`, `version-N` or `version-N-hotfix`, on a
detached HEAD, during a rebase, cherry-pick or merge, or when `SHIP_BRANCH=0`.

A failure (no network, no key, no `gh` login) prints one line and exits 0. The
hook must never fail or undo a commit. The next commit tries again.

Install in a repo: `git config core.hooksPath .githooks`.

Each push publishes the commit. The PII scan already checks commit messages
(`no-pii-in-posts`) and staged files; the script adds no scan.

## Tasks

- [x] `tests/test_ship_branch.py`: skip cases, first push and PR, existing PR, failure is quiet
- [x] `scripts/ship-branch.py` and `.githooks/post-commit`
- [x] Document in `docs/developer/auto-pr.md`

## Open Questions

- Other repos (the apps) get the hook through pre-commit's `post-commit` stage.
  Decide with the merge script (#17).
