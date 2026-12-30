---
name: frappe-app-rules
description: House rules for code in our Frappe and ERPNext apps. Use when you write or change a DocType, form layout, Custom Field fixture, controller, validation, report, patch, hooks.py entry, scheduled task, whitelisted method, query, test or desk JS, or when you plan or review such a change, even if the user does not name Frappe. Overrides frappe-app-dev where they conflict.
---

# Frappe app rules

The upstream skill `frappe-app-dev` targets newer Frappe. These rules win.

## Read the file for your major

`FRAPPE_MAJOR` in `.env` gives the major. Read `references/v<FRAPPE_MAJOR>.md`
before you write code, and no other major's file.

- [v13](references/v13.md)

Read these only when the task needs them:

- [references/testing.md](references/testing.md): write a test, or give a test command.
- [references/branches.md](references/branches.md): branch, push or open a PR.

Facts about one app (helpers, modules, settings) are in that app's `AGENTS.md` and `docs/`.

## House rules

1. **Reuse first.** Find the Frappe or ERPNext function that does the job, then
   one in an app that this app requires. Call it or wrap it (hooks,
   `override_whitelisted_methods`). Copy a formula only when a call is not
   possible, and cite the source file and lines.
2. **No N+1 reads or writes.** Fetch the rows before the loop with
   `frappe.get_all(..., filters=[["name", "in", names]])` or `frappe.qb`, then
   look them up in a dict. Fail loud with `frappe.throw` when a key is missing:
   a silent skip hides bad data. Reuse rows that you already fetched.
   `frappe.get_doc` per row is right only when the row must run hooks (save,
   submit, cancel). Chunk a long `IN` list. A single-row function is a thin
   wrapper over the batch one. No linter finds a query in a loop: check it in
   review, and guard a batch function in its test
   ([references/testing.md](references/testing.md)).
3. **Permissions.** `frappe.get_all`, `frappe.qb` and `frappe.db.sql` skip role
   permissions and User Permissions, and report `roles` only control who opens
   the report. Read the base DocType with `frappe.get_list`, and join in SQL
   only on the names it returned. Use `get_all` for master data that is not
   sensitive, or after a permission check. No linter finds this: check each
   report in review.
4. **SQL.** Pass values as parameters: `frappe.db.sql(q, {"k": v})`. Interpolate
   only fixed table or column names, never user input.
5. **Settings.** Read what ERPNext settings already hold before you add a
   field. Add it to the app's settings single, not a new settings DocType. Give an empty field a default in code, so it needs no patch.
6. **Patches.** Add the dotted path to `patches.txt`. To run a patch again, edit
   it and bump its suffix there. Never add a `_v2` file.
7. **Style.** Match the file you edit and do not reformat it. Keep the comment
   density low. The linters are in `pre-commit`. **Indent:** a new `.py` file
   uses tabs (Frappe's choice). An existing file keeps the indent it has. Never
   mix tabs and spaces in one file. `ai-coding.json` `indent` sets the mode
   (`docs/specs/indent-style.md`).
8. **Bench.** The user runs `bench migrate`, `backup` and `run-tests`. Give the
   command and do not run it. Read-only reads are allowed: `bench --site $SITE
   mariadb` with `SELECT` or `SHOW`, and `console` reads.

9. **Report explainer.** A changed Script Report has its explainer below the
   data (`rules/report-explainer.md` in ai-coding). Check this in code review.

## Skills to use alongside

- Plan: `superpowers:brainstorming`, then `superpowers:writing-plans`.
- Code: `superpowers:test-driven-development` and `code-style`. Use
  `frappe-app-dev` for API shapes only.
- Review: `frappe-code-review`. Commits, PRs and docs: `technical-writing`.

## DocType layout

Apply to each DocType JSON or Custom Field fixture whose `fields` or
`field_order` you write or edit. Leave other DocTypes as they are.

1. A labelled Section Break has `collapsible: 1`. Add `collapsible_depends_on`
   only when data must open the section.
2. Balance the columns: about the same field count in each (6 and 6, not 3 and
   9). Counts differ by at most 1, or 2 when two fields must stay together. Use
   2 columns, 3 at most for short fields.
3. One section holds one topic, and one topic stays in one section. Group by
   topic first, then split into columns. `field_order` is the tab order: the
   left column top to bottom, then the right.
4. Do not split a topic to balance columns. Move a whole sub-topic to its own
   section.
5. A child table or a long text field gets a full-width section.
