---
title: Atomic Commits
status: draft
created: 2026-08-31
updated: 2026-12-10
---

## Why

<!-- Problem/motivation: what breaks or slips through today without this. -->

## Design

See [[frappe-apps-governance]] §5. One logical change per commit, in Conventional Commits format, checked by commitlint. If a change touches an unformatted file, the `style:` commit comes first (§3).

## Tasks

<!-- Task checklist, filled in alongside the design. -->

## Open Questions

<!-- Anything still undecided. -->
