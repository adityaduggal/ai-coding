# Frappe rules

The baseline rules for every Frappe app. The upstream files are vendored in `rules/vendor/`, pinned to a commit. Read the file for the task, not all of them.

| Task | Read |
|---|---|
| Any code change | `rules/vendor/karpathy-guidelines.md` |
| Frappe code change | `rules/vendor/frappe-agents.md` |
| Review a diff or PR | `rules/vendor/frappe-code-review.md` |

The frappe files come from `develop`. Some rules there do not apply to an older Frappe major. Use the notes for the major in `FRAPPE_MAJOR` (see `rules/env-check.md`).

## v13 notes

These differences apply to `version-13`, Python 3.8:

- Target `BASE_BRANCH` (`version-13`), not `develop`. There is no Mergify.
- `frappe.read_doc` does not exist. Use `frappe.get_doc`, then `doc.check_permission("read")`.
- `frappe.db.after_commit` does not exist. Use `frappe.enqueue(..., enqueue_after_commit=True)` for a side effect after the commit.
- `deprecation_warning` does not exist. Keep the old name as a wrapper that calls the new one.
- Studio, `es-button`, `es-badge` and the `var(--*)` design tokens are not in v13. Follow the existing v13 desk code.
- The user runs `bench migrate` and `bench run-tests`. The agent gives the command and does not run it.
- Code must run on Python 3.8: no `match`, no `X | Y` types at runtime, no `dict | dict`.

## Update the vendored files

Run `scripts/vendor-rules.sh` with the new commit. Read the diff before you commit it. Then check that the v13 notes are still correct.
