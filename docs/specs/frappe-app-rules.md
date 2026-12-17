---
title: Shared frappe-app-rules skill
status: in-progress
created: 2026-12-18
updated: 2026-12-18
---

## Why

Issues #136, #37, #119 and #135. `rigpl-v13` and `frappe-dev` each keep the v13
rules in their own words, and they disagree. Neither has the form layout rule.
Both fail the skill hard rules (`docs/specs/skill-guidelines.md`).

`scripts/find-existing.py` found no v13 skill. The best hit,
`FreekHeijting/Frappe_Claude_Skill_Package` (217 stars), covers v14 to v16.

## Design

One skill in ai-coding, written with `skill-creator` and checked by
`scripts/agent-docs-lint.py`:

```
skills/frappe-app-rules/
  SKILL.md             house rules for every major, and the 5 layout rules of #135
  references/v13.md    v13 differences, moved out of rules/frappe-rules.md
  references/testing.md
  references/branches.md
```

- `SKILL.md` tells the agent to read only `references/v<FRAPPE_MAJOR>.md`. The
  layout rules take under 25 lines.
- `standards/skills.json`: the `frappe-app` layer gets `frappe-app-rules` and
  drops `resolve-backport-conflicts`.
- `scripts/sync-skills.py`: also links, and unlinks, skills from the `skills/`
  folder of ai-coding.
- The name `frappe-v13` goes from workflows, specs and docs.
- `frappe-dev` says `FrappeTestCase` does not exist in v13. The bench has it
  (`frappe/tests/utils.py`), so the skill follows `rigpl-v13`.
- Stale or local lines of `frappe-dev` ("NOT ruff", site names) are not copied.

### App repos

One small PR for each app: delete `rigpl-v13` or `frappe-dev`, and move the
app-only facts to the app's `docs/`. Merge them after the ai-coding PR, because
the shared skill links from the ai-coding main checkout.

### Not in scope

The layout warning of #135 needs the script of #120. #135 stays open.

## Tasks

- [x] Write `skills/frappe-app-rules/` (#136, #119, #135).
- [x] Link skills from ai-coding in `scripts/sync-skills.py`, with tests.
- [x] Update `standards/skills.json` and replace the name `frappe-v13` (#136).
- [x] Move the v13 notes of `rules/frappe-rules.md` into `references/v13.md`.
- [ ] rigpl-erpnext: delete `rigpl-v13`, move app facts to `docs/` (#37).
- [ ] rohit-common: delete `frappe-dev`, move app facts to `docs/` (#37).

## Open Questions

None.
