---
title: One task of one issue per tier subagent (#155)
status: in-progress
created: 2026-12-18
updated: 2026-12-18
---

## Why

A tier subagent could get a whole plan or several issues. Its context grew and
each turn cost more.

## Design

- The tier subagent prompt (`scripts/sync-agents.py`) allows one task of one
  issue, no commit without approval, and a return of 10 lines or less.
- `rules/token-savings.md` tells the main agent what to give a subagent.
- The `implement` steps of `feature` and `upgrade` use
  `superpowers:subagent-driven-development`.
- The main agent shows the change summary and asks before each commit, also for
  subagent work. It then commits, and the task review runs on that commit.

## Approaches

1. Rule and agent prompt only. Cheapest.
2. Approach 1 and `superpowers:subagent-driven-development`. Chosen: it reuses
   a skill. It costs one review subagent for each task.
3. Approach 1 and a PreToolUse hook on `Agent`. Rejected: text matching is
   brittle. Look again when #112 has data.
