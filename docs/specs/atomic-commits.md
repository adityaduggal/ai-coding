---
title: Atomic Commits
status: done
created: 2026-08-31
updated: 2026-12-10
---

## Why

Mixed commits hide the real change and make review and revert hard. One logical change per commit, in one format, fixes that.

## Design

See [[frappe-apps-governance]] §5. One logical change per commit, in Conventional Commits format, checked by commitlint. If a change touches an unformatted file, the `style:` commit comes first (§3). The rules are in `standards/GIT-STANDARDS.md`.

## Tasks

- [x] Write `standards/GIT-STANDARDS.md` (#9)
- [x] Add the `style:` commit-first rule (#9)
- [x] Link the standard from `AGENTS.md` (#9)

## Open Questions

None.
