---
title: Indent style and pre-commit enforcement
status: draft
created: 2026-12-19
updated: 2026-12-19
---

## Why

Frappe and ERPNext use tabs. Both apps already say tabs in their config, but
the code does not match: rigpl-erpnext has 313 space files and 112 tab files,
and rohit-common has 96 and 63. Most space files date from Oct to Dec 2026.

Two causes:

- The pre-commit hook is not installed in either app, so the formatter never
  ran (#159).
- `standards/frappe/base/ruff.toml` ignores `W191` and `E101`, so lint does not
  catch the mix.

ai-coding has 85 `.py` files, all with tabs, and no formatter config. It has no
upstream to follow, so it uses PEP 8.

## Design

### Rules

1. A file never mixes tabs and spaces for indentation. This holds in every
   repo and every mode.
2. Frappe apps (rigpl-erpnext, rohit-common): tabs, Frappe's choice.
3. ai-coding and any repo that is not based on Frappe: 4 spaces, PEP 8.
4. The repo-wide choice for rigpl-erpnext and rohit-common (all tabs or all
   spaces) is **open**. Until it is decided, the apps use the `per-file` mode.

### The `indent` key

Each repo sets `indent` in `ai-coding.json`:

| Value | Meaning |
|---|---|
| `tab` | Every `.py` file uses tabs. |
| `space` | Every `.py` file uses 4 spaces. |
| `per-file` | A file keeps the style it has. A new file, or one with no indented line, uses tabs. |

Defaults: Frappe apps `per-file`, other repos `space`.

### The hook

`scripts/indent-format.py` is a pre-commit hook, published from ai-coding as
hook `indent-format` in `.pre-commit-hooks.yaml`. It replaces `ruff-format`.

1. Read the leading whitespace of each `INDENT` token with `tokenize`. Text
   inside strings and docstrings does not count.
2. Mixed file: exit 1, and name the file and the first line of each style. The
   hook does not fix it, because the right style is the user's call.
3. Otherwise run `ruff format --config "format.indent-style='<style>'"`, where
   the style comes from the `indent` key, or from the file in `per-file` mode.
4. All other ruff settings come from the app's `pyproject.toml`.

`E101` stops being ignored in `standards/frappe/base/ruff.toml`. `W191` stays
ignored while the apps use tabs.

### Switching a repo to one style later

1. Set `indent` to `tab` or `space` in `ai-coding.json`.
2. Run `pre-commit run indent-format --all-files`.
3. Commit the result alone: `style: convert <repo> to <tabs|4 spaces>`. Check
   `git diff -w HEAD~1` is empty.
4. Add the commit SHA to `.git-blame-ignore-revs`, in the next commit.

The apps pay for this once. No feature PR carries whitespace noise.

### ai-coding itself

Convert now with the steps above: `indent` is `space`, and `pyproject.toml` and
`.editorconfig` say 4 spaces. Scripts that write tab-indented text on purpose
(for example the overlay in `apply-precommit.py`) must produce the same output.

### Enforcement (#159)

A local hook can be skipped, so three layers lock it:

| Layer | Stops | Covers |
|---|---|---|
| Guard rules | `--no-verify`, `-n`, `SKIP=`, `core.hooksPath` override, and a commit without the hook installed | Claude Code |
| `pre-commit` CI workflow | A PR with an unformatted changed file | Everyone |
| Branch protection | A merge while the `pre-commit` check is red | Everyone. This is the real lock |

CI uses a reusable workflow in ai-coding. It runs `pre-commit run --from-ref
<base> --to-ref HEAD`, so old files that nobody touches do not fail. Each repo
calls it from a small workflow pinned to an ai-coding commit, as `ai-docs.yml`
does. `setup-repo.py` copies the caller.

## Tasks

#159, enforcement (P0):

- [x] Guard rules and tests for each skip form
- [x] Reusable workflow `.github/workflows/pre-commit-reusable.yml`, and ai-coding's own caller
- [x] `setup-repo.py` copies the caller workflow (`standards/workflows/pre-commit-caller.yml`)
- [x] `docs/developer/branch-protection.md` and `standards/ruleset.json`: `pre-commit / run` is a required check. The user runs the commands, after the callers are merged

#160, indent:

- [ ] `indent` key in `ai-coding.json`, with the defaults above
- [ ] `scripts/indent-format.py`, `.pre-commit-hooks.yaml` and tests
- [ ] Frappe lint layer: `indent-format` in place of `ruff-format`, and `E101` no longer ignored
- [ ] `skills/frappe-app-rules` rule 7 and `rules/frappe-rules.md`
- [ ] ai-coding: `pyproject.toml`, `.editorconfig`, ruff hooks, the convert commit and `.git-blame-ignore-revs`

Out of scope: running `setup-repo.py` and `pre-commit install` in the apps
(#121, #122), and rohit-common's move from black to ruff (#20).

## Open Questions

- All tabs or all spaces for rigpl-erpnext and rohit-common. The user decides
  later. The `indent` key makes it a config change plus one commit.
