---
title: No commit prompt in app repos, opusplan model
status: done
created: 2026-12-18
updated: 2026-12-18
---

## Why

`git commit`, `gh issue create` and `gh issue comment` prompt in app repos, also
in auto mode. A temp file written through a shell variable is blocked on a
protected branch. Sessions stay on Opus after planning. Issue #151, part of #150.

## Design

- The `frappe-app` layer allows the three commands, also `git -C <path> commit`.
  The question in chat replaces the prompt. The guard rules stay.
- The guard expands environment variables, plain assignments and `$(mktemp)`
  before it checks a written path. An unknown variable stays in the path, so the
  write is still checked.
- The global layer sets `model` to `opusplan`.
- The guard rule `gh-pr-ready` denies with the reason (#132).

The `retired` block removes the old `ask` rules from targets, and the session
hook applies the settings (#152). An uncommitted `.claude/settings.json` is
ignored only when it differs from `HEAD` by the sync alone.

## Tasks

- [x] Guard: variable expansion and tests
- [x] Guard rule `gh-pr-ready`
- [x] Permission and model settings, with tests
- [x] Rules and docs
- [x] Retired rules and auto-applied settings (#152)

## Open Questions

- Keep #110 (Sonnet lead with advisor) as a later comparison, or close it.
