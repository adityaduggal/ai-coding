---
title: Frappe rules that the linters miss
status: done
created: 2026-12-30
updated: 2026-12-30
---

## Why

Ruff, prettier and eslint check style. They do not know Frappe (#120).

## Design

- [frappe/semgrep-rules](https://github.com/frappe/semgrep-rules) (MIT) finds the
  code patterns. This repo does not copy the rules.
- `scripts/frappe-lint.py [files]` finds what semgrep does not. It checks the
  given files, or all tracked files when there are none, so old code does not
  block new work. It reports:
  - a line of `patches.txt` that names no module of the app. It skips
    `execute:` lines, section headers and modules of other apps
  - a file `<name>_v<N>.py` under `patches/` when `<name>.py` is beside it
  - a `.py` file under `www/` or `templates/` in a folder without `__init__.py`
- Existing tool searched: `validate_patches` of `agritheory/test_utils`. It does
  not fit: it looks only under `patches/`, does not take a v13 suffix after the
  module, and checks none of the other two rows.
- DocType layout (#135): for a DocType JSON it warns when a labelled Section
  Break is not collapsible, or when the columns of a section differ by more than
  2 fields. Hidden fields do not count. A section with a child table or a long
  text field is not checked for balance. A warning keeps exit code 0, so a
  pre-commit hook needs `verbose: true` to show it. Custom Field fixtures stay a
  review rule.
- Upstream layout rules checked for #135, none covers balance or topic grouping,
  so the rule text in the skill is our own:
  `sbknext/forge-frappe-skill` (18 stars: two columns, collapsible only for
  advanced blocks), `UnityAppSuite/frappe-claude` (24 stars: lists the break
  types), `OpenAEC-Foundation/Frappe_Claude_Skill_Package` (223 stars) and
  `kehwar/frappe_tweaks` (0 stars): no layout rule found by code search.
- Rows that no tool checks are in `skills/frappe-app-rules`.
- The run in pre-commit and CI of the apps is in #121 and #122.

Run semgrep on an app:

```sh
git clone --depth 1 https://github.com/frappe/semgrep-rules <dir>
uvx --no-build-package semgrep semgrep scan --metrics=off --config <dir>/rules <app>
```

`--no-build-package` picks a release that runs on Ubuntu 20.04.

## Tasks

- [x] Run semgrep on both apps and record the count of findings on #120
- [x] `scripts/frappe-lint.py` with tests
- [x] Add the rows with no tool to the skill

## Open Questions

None.
