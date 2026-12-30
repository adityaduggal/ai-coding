# Frappe rules

The baseline rules for every Frappe app. The upstream files are vendored in `rules/vendor/`, pinned to a commit. Read the file for the task, not all of them.

| Task | Read |
|---|---|
| Any code change | `rules/vendor/karpathy-guidelines.md` |
| Frappe code change | `rules/vendor/frappe-agents.md` |
| Review a diff or PR | `rules/vendor/frappe-code-review.md` |
| Add or change a Script Report | `rules/report-explainer.md` |

The frappe files come from `develop`. Some rules there do not apply to an older Frappe major. The differences for each major are in `skills/frappe-app-rules/references/v<FRAPPE_MAJOR>.md` (`FRAPPE_MAJOR`: `rules/env-check.md`).

## Indent

Python indent: a Frappe app uses tabs, and a file keeps its own style until the repo picks one (`indent` in `ai-coding.json`). Any other repo, ai-coding included, follows PEP 8: 4 spaces. No file mixes the two (`docs/specs/indent-style.md`).

## Update the vendored files

Run `scripts/vendor-rules.sh` with the new commit. Read the diff before you commit it. Then check that the reference files of the skill are still correct.
