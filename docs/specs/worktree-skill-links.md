---
title: Skill links in new git worktrees
status: done
created: 2026-12-30
updated: 2026-12-30
---

## Why

Skill links are untracked, so `git worktree add` makes a worktree without them (#204).

## Design

`sync-skills.py <repo>` writes a `post-checkout` hook into the git hooks folder of
the repo. Worktrees share that folder. The session hook already runs this script,
so each controlled repo gets the hook without a new step.

The hook holds the path of the main ai-coding checkout and of the Python that
installed it. A `post-checkout` hook that this script did not write stays. With
`core.hooksPath` set, the script writes no hook, because other repos can share
that folder. `--check` writes nothing.

## Tasks

- [x] Install the hook and keep a foreign one
- [x] Test: a new worktree has the skill links
- [x] Document the hook in `docs/developer/layers.md`

## Open Questions

None.
