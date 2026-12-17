---
title: Skill guidelines and hard rules
status: draft
created: 2026-12-18
updated: 2026-12-18
---

## Why

Issue #137. No document says how to make a skill. A bad skill wastes tokens or
fires at the wrong time.

Goal: the best skill output for the fewest tokens, with a script that blocks a
skill which breaks a hard rule.

## Design

### Authoring guide

We do not write our own guide. Two candidates stay under test:
Anthropic `skill-creator` and superpowers `writing-skills`. One is removed
after the tests (see Tasks).

| Candidate | Result |
|---|---|
| Anthropic `skill-creator` | Under test |
| superpowers `writing-skills` | Under test |
| agentskills.io specification and best practices | Source of the hard rules |
| `skills-ref` | Rejected as a gate: its README says it is for demonstration only |
| `somasays/skill-creator` (9 stars) | Rejected: little use, weak upkeep |

### Hard rules

A script runs them in pre-commit and CI. Each one blocks the commit.

1. `SKILL.md` has at most 500 lines.
2. `name` is 1-64 characters (lowercase letters, digits, hyphens) and matches the folder.
3. `description` is present, has at most 1024 characters and contains "Use when".
4. No `/home/` or `C:\` path.
5. No version in the name.
6. Each link to `references/` points to an existing file.

Vendored upstream skills only warn.

### Guard rule

`skill-guidelines` asks once per session on an edit of `SKILL.md`. It names the
authoring guide and the hard rules.

## Tasks

- [ ] Compare `skill-creator` and `writing-skills` on one small skill.
- [ ] Add the hard rules as a script check, with tests.
- [ ] Add the guard rule, with `tests` entries.
- [ ] Link the guide from `rules/reuse-first.md` and `docs/developer/token-budget.md`.
- [ ] Run the check on our own skills and fix them.
- [ ] Later: after more test results, remove one of `skill-creator` or `writing-skills`.

## Open Questions

- Script: extend `scripts/agent-docs-lint.py`, or adopt `agnix` and add only the gaps?
- Rule 5 fails `rigpl-v13` in rigpl_erpnext. Rename it or exempt it?
