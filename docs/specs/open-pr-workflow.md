---
title: Open a pull request from a workflow
status: in-progress
created: 2026-12-10
updated: 2026-12-10
---

## Why

[[auto-pr]] opens a draft pull request from a local `post-commit` hook
(`scripts/ship-branch.py`, 126 lines plus tests). It works only on a machine
that has set `core.hooksPath`, and it needs the push key on that machine.

A GitHub Actions workflow on `push` does the same job on GitHub. It works for
every tool and every machine, and the repo owns it. There is no hook to install
and no script to test.

Existing tools checked: a `push` workflow with `gh pr create` (chosen);
`peter-evans/create-pull-request` (opens PRs for file changes made by a job,
not for pushed branches); `gh-aw` (agent workflows, for tasks that need
reasoning; this task is fixed).

## Design

`.github/workflows/open-pr.yml` runs on `push` to any branch except `master`,
`main` and `version-*`. If the branch has no pull request, in any state, it:

1. Takes the title from the first commit of the branch.
2. Builds the body from `.github/pull_request_template.md`, fills `Closes #N`
   when the branch is named `<type>/<issue#>-<slug>`, and adds the commit list.
3. Runs `gh pr create --draft` against the default branch.

It never merges. The merge command is in the docs:
`gh pr ready N && gh pr merge N --squash` (plus `--auto` only when the repo allows auto-merge).

### Limits

- The repo setting "Allow GitHub Actions to create and approve pull requests"
  must be on, or the job fails. `docs/developer/open-pr.md` has the command.
- A PR opened with `GITHUB_TOKEN` does not start `pull_request` workflows. CI
  (`ci.yml`) also runs on `push`, so the `lint` check exists for the same commit.
- The workflow was not run on GitHub before this spec. Its first run is the push
  of the branch that adds it.

### Removed

`scripts/ship-branch.py`, `tests/test_ship_branch.py`, `.githooks/post-commit`.
[[auto-pr]] is marked `superseded`.

## Tasks

- [x] `.github/workflows/open-pr.yml`
- [x] Remove `ship-branch.py`, its test and the hook
- [x] Rewrite `docs/developer/auto-pr.md` as `docs/developer/open-pr.md`, update `rules/git-branches.md`
- [x] Mark [[auto-pr]] `superseded`
- [ ] First run on GitHub works (check the Actions tab after the push)

## Open Questions

- Rebased and force-pushed branches already have a PR, so the job skips them.
  A branch with a merged PR gets no new one: start a new branch.
