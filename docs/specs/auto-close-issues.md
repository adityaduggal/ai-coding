---
title: Auto-close issues on PR merge and check for existing work
status: in-progress
created: 2026-12-11
updated: 2026-12-11
---

## Why

Issue #94 stayed open after PR #95 merged its work, because the PR body had only
`Closes #36`. Later, work on #94 started although it was on master. Issue #98.

## Existing tools

GitHub closes an issue when the PR body has a closing keyword for it. No tool
is needed: `open-pr.yml` writes the keywords. No tool checks for existing work
by issue number; `git log --grep` does it, wrapped in a small script.

## Design

- `open-pr.yml` writes `Closes #A, closes #B` for the branch issue and for each
  `(#N)` in the commit subjects of the branch.
- `scripts/issue-status.py <n>` prints the issue state and open tasks, and the
  base branch commits whose message names `#n` (squash bodies too). Exit 1 when
  there are some.
- `rules/gh-workflow.md` step 1 tells the agent to run it before work starts.

## Tasks

- [x] `open-pr.yml` closing keywords, with test
- [x] `scripts/issue-status.py`, with tests
- [x] Rule and docs

## Open Questions

- A PR that was opened by hand keeps its own body. The after-merge step still lists the issues to close.
