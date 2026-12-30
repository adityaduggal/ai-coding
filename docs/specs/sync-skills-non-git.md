---
title: sync-skills.py in a folder that is not a git repo
status: done
created: 2026-12-30
updated: 2026-12-30
---

## Why

`sync-skills.py` crashed with `CalledProcessError` in a folder that is not a git repo (#249).
The crash stopped the sync part way.

## Design

The sync runs as in a repo. Only the git exclude is skipped, so `exclude()` returns when the
folder is not a git repo. The folder gets `.claude/` and `.agents/`, and its unused skills and
plugins are switched off.

Rejected: write nothing in such a folder. Sessions there would load every global skill and plugin.

## Tasks

- [x] Test for a non-git folder
- [x] Fix `exclude()`

## Open Questions

None.
