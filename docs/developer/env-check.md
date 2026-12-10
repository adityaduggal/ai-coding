# Env check

Three scripts keep a Frappe app's `.env` correct. The rule is in `rules/env-check.md`. The variables are in `standards/env.md`.

| Script | What it does |
|---|---|
| `scripts/env-sync.py <repo>` | Creates `.env` from `.env.example`, adds missing keys, reports extra keys, git-ignores `.env`. `--check` changes nothing. `--init` writes `.env.example` from the repo. |
| `scripts/check-env.py <repo>` | Compares each value with the real bench, site, frappe major, Python, `.nvmrc`, remote and base branch. One line per failure, nothing on success. |
| `scripts/env-prompt.py` | Claude Code `UserPromptSubmit` hook. Runs the check before each message. |

## What the hook does

Only a `frappe-app` repo is checked. The hook is silent when all is well.

- **Major.** `check-env.py` fails. The agent sees the failure lines on every prompt. It is told not to change code and to tell the user the fix. The guard (`docs/developer/guardrails.md`) also denies file edits until the check passes.
- **Optional.** The hook suggests commands once per session: `pre-commit install`, `nvm install && nvm use`, `sync-settings.py`, `sync-skills.py`, `env-sync.py`. The agent does not run them. The user decides.

If the hook fails, it prints nothing and the prompt goes on.

## Add it to an app

The hook runs from `~/ai-coding` on `master`. Merge and pull ai-coding first. Then, for each app (`rigpl-erpnext`, `rohit-common`), on a branch from `version-13`:

```sh
python3 ~/ai-coding/scripts/env-sync.py <app> --init    # first time: writes .env.example
# edit BENCH_PATH, SITE and the other values, then commit .env.example
python3 ~/ai-coding/scripts/env-sync.py <app>           # creates .env, git-ignores it
python3 ~/ai-coding/scripts/sync-settings.py <app>      # writes the hook into .claude/settings.json
python3 ~/ai-coding/scripts/check-env.py <app>          # prints nothing when .env is right
```

Commit `.env.example` and `.claude/settings.json` in the app. Also replace hard-coded site names in the app `AGENTS.md` with `$SITE` (#31).

## Existing tools

`dotenv-sync` (PyPI) has a preflight command that lists keys missing from `.env`. `env-sync.py` does the same and also git-ignores `.env` and reads the main checkout's `.env` in a linked worktree. No tool compares values with a bench, a site or a git remote, so `check-env.py` stays.
