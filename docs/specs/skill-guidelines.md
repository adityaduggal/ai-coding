---
title: Skill guidelines and hard rules
status: in-progress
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

### Comparison 1 (2026-12-18)

One skill (the DocType layout rule of #135), one run each. One shared task: add
six fields to a test form.

| Measure | `skill-creator` | `writing-skills` | No skill |
|---|---|---|---|
| Authoring agent, tokens | 58.0k | 66.7k | - |
| Authoring time | 47 s | 163 s | - |
| `SKILL.md` lines / bytes | 28 / 2226 | 49 / 2399 | - |
| Sections collapsible after the task | 6 of 6 | 4 of 6 | 0 of 3 |
| Old unbalanced sections fixed | 2 of 2 | 0 of 2 | 0 of 3 |

The `writing-skills` text limits the rules to sections the agent touches. #135
says the rules apply when a DocType is touched. Token counts include about the
same fixed agent overhead (the no-skill task run used 37.7k). Test agents that
an author started are not in the authoring count. One run each is weak evidence.

### Hard rules

A script runs them in pre-commit and CI. Each one blocks the commit.

1. `SKILL.md` has at most 500 lines.
2. `name` is 1-64 characters (lowercase letters, digits, hyphens) and matches the folder.
3. `description` is present, has at most 1024 characters and contains "Use when" or "Use this skill when"
   (`skill-creator` writes "Use this skill whenever").
4. No `/home/` or `C:\` path.
5. No version in the name.
6. Each link to `references/` points to an existing file.

Symlinked skill folders are skipped: they are external (`scripts/sync-skills.py`).
Vendored skills in real folders (a `SOURCE.md` next to `SKILL.md`) only warn.

### Script

Extend `scripts/agent-docs-lint.py` with the hard rules. Standard library only.

| Approach | Trade-off | Result |
|---|---|---|
| Extend our script | About 60 lines to maintain, only our rules | Chosen |
| `agnix` plus the missing rules | Many more rules, but a new dependency and rules to switch off | Rejected |

`scripts/token-report.py` flags a `description` over 1024 characters.

### Deltas from #137

No `docs/developer/skill-guidelines.md`. The authoring guide replaces it. Rules 6
to 9 of #137 (failure handling and confirmation, paths and scope, gotchas, test
on a real task) go in `rules/reuse-first.md` as short lines.

### Guard rule

`skill-guidelines` asks once per session on an edit of `SKILL.md`. It names the
authoring guide and the hard rules.

## Tasks

- [x] Compare `skill-creator` and `writing-skills` on one small skill.
- [x] Add the hard rules to `scripts/agent-docs-lint.py`, with tests.
- [x] Flag long descriptions in `scripts/token-report.py`, with a test.
- [x] Add the guard rule with `tests` entries, and once-per-session ask in `scripts/guard.py`.
- [x] Add the deltas and the authoring guide links to `rules/reuse-first.md`.
- [x] Link the guide from `docs/developer/token-budget.md`.
- [ ] Run the check on `rigpl-erpnext` (after rigpl-erpnext#349) and `frappe-dev`, and fix them.
- [ ] Later: after more test results, remove one of `skill-creator` or `writing-skills`.

## Open Questions

None. `rigpl-v13` gets the name `rigpl-erpnext`, with no exemption
(adityaduggal/rigpl-erpnext#349).
