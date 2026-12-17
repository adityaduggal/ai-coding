---
title: Local test commands and app lint config (#150, #133)
status: done
created: 2026-12-18
updated: 2026-12-18
---

## Why

Bench runs the main checkout. After a commit in a worktree, the user does not
get the commands to try that code. `setup-repo.py` also copies a `ruff.toml`
that overrides `[tool.ruff]` in `pyproject.toml`.

## Design

`scripts/finish-commands.py --test <branch>` prints, for a `frappe-app` repo:

1. `git -C <main checkout> switch --detach <branch>`
2. `bench --site <site> migrate` when a patch, a DocType JSON, `<app>/hooks.py`,
   a file under `fixtures/` or a `.json` file in the app package (not under
   `public/`) changed, `bench build --app <app>` when a file in `public/`
   changed, `bench restart` when a Python file changed
3. a comment that lists the changed DocTypes, reports and pages to check in the browser
4. one `bench --site <site> run-tests --app <app> --module <module>
   --skip-before-tests --skip-test-records` for each changed or matching test
   module under `<app>/`. A matching module is `test_<name>.py` in the folder of
   the changed file or in its `tests/` folder. Never `--doctype`. With no test
   module, a comment says so.
5. `git -C <main checkout> switch <base branch>`
6. the lines of step 2 again. After `migrate`, a comment says that the site DB
   keeps the branch's schema and Patch Log rows, so delete the Patch Log row of
   a branch patch before you test the edited patch again.

When `ai-coding.json` is missing and the branch has `<app>/hooks.py`, it prints
one line that names `setup-repo.py` and exits 1.

`SITE` and `BENCH_PATH` come from the app `.env`. The changed files are the diff
of the branch from the base branch. The script only prints. The cleanup
commands stay in the default mode, which runs after the push.

A `local-test` step (user only) follows `commit` in `feature`, `bugfix`,
`upgrade` and `backport`. `rules/gh-workflow.md` says when the agent runs both
modes.

`setup-repo.py` copies no `ruff.toml`. When `pyproject.toml` has no
`[tool.ruff]`, it writes the base sections with the version overlay, through
`ruff_sections` and `merge_ruff` of `apply-precommit.py`.

No app `AGENTS.md` template exists in this repo, so the rule is only in
`rules/gh-workflow.md`. The app `AGENTS.md` files change in #121 and #122.

## Tasks

- [x] `finish-commands.py --test`, the `local-test` step and the rule
- [x] `setup-repo.py` writes ruff rules to `pyproject.toml`
