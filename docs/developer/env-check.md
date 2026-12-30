# Env check

Four scripts keep a repo's environment and policy correct. `ai-coding.json` (committed) holds the policy, `.env` (git-ignored) holds the machine values. The rule is in `rules/env-check.md`. The variables are in `standards/env.md`.

| Script | What it does |
|---|---|
| `scripts/env-sync.py <repo>` | Creates `.env` from `.env.example`, adds missing keys, reports extra keys, git-ignores `.env`. `--check` changes nothing. `--init [--site SITE]` writes `.env.example`, `.nvmrc` and `ai-coding.json` from the repo (`--type tooling`: the manifest only; `--type home-assistant`: the manifest with base branch `main` and an `.env.example` with `GH_REPO`, `GIT_REMOTE` and `BASE_BRANCH`). SITE comes from `--site`, else a prompt, else the default `dev-rigpl-v12`. |
| `scripts/sync-gitignore.py <repo> [--check]` | Writes the managed `.gitignore` block from `standards/gitignore.txt` (`.env`, `.env.*` but not `.env.example`, `*.pem`, `*.key`, `*.bak`). Lines outside the block stay. Reports a listed file that git tracks, with its `git rm --cached` command. `--check` writes nothing and exits 1 on a missing or stale block. `check-env.py` and CI run the same check, and the `forbid-secret-files` pre-commit hook (from `apply-precommit.py`) blocks a commit of such a file. |
| `scripts/setup-repo.py <repo> [--site SITE]` | One command to set a repo up: the steps below, each skipped when done, then `check-env.py`. It creates `requirements-dev.txt`, copies the lint config and `commitlint.config.js`, writes the ruff rules to `pyproject.toml` when it has no `[tool.ruff]`, writes `.github/workflows/pre-commit.yml` (the caller of the shared pre-commit check, pinned to a commit of the ai-coding default branch that has the reusable workflow; it says so when none has), runs `nvm install` for the `.nvmrc` version, `pre-commit install`, `sync-settings.py` and `sync-skills.py`. It does not make the issue or the branch. Exit 0 when `check-env.py` is clean. |
| `scripts/check-env.py <repo>` | Compares each value with the real bench, site, frappe major, Python, `.nvmrc`, remote and base branch. Checks the policy: protected branches, issue-numbered branch, pre-commit installed, requirements files. One line per failure, nothing on success. Open issues without a `priority:` label go to stderr as a note; `--no-issues` skips that. |
| `scripts/doctor.py <repo>` | Checks the local setup before a commit, one line per check with a fix hint: the `check-env.py` checks for the bench, plus the running Node version, `developer_mode`, the app on the site, `frappe` and `erpnext` on `version-<FRAPPE_MAJOR>` and clean, `bench doctor`, pending patches, the pre-commit hooks and git identity. Last line `ai-coding-doctor v1: N/N OK on <site> (<date>)`, exit 1 on any failure. On success it writes `<git dir>/ai-coding-doctor.json`. It only reads the bench and the site DB (`docs/specs/frappe-doctor.md`). |
| `scripts/env-prompt.py` | Claude Code `UserPromptSubmit` hook. Runs the check before each message. |

## What the hook does

Only a `frappe-app`, `home-assistant` or `tooling` (ai-coding) repo is checked. The hook is silent when all is well. The full requirement list is in `standards/env.md`.

- **Stop.** `check-env.py` fails. The agent sees the failure lines on every prompt. It is told not to change code and to tell the user the fix. The guard (`docs/developer/guardrails.md`) also denies file edits until the check passes.
- **Setup.** When `ai-coding.json` or `.env` is missing, the message has the setup steps. The one command is `setup-repo.py <repo> --site <site>`. The guard keeps these setup files editable while the check fails: `.env*`, `ai-coding.json`, `.nvmrc`, `.pre-commit-config.yaml` and `requirements*.txt`, and its deny message names the command.
- **Fix first.** Claude settings, skill links or md size caps are out of date. Shown on every prompt until fixed. Old settings also make the guard deny file edits (rule `sync-drift`), so a repo cannot keep working on old rules. The message gives the sync command and, as an escape, the `.env` line `AI_CODING_SKIP=<step>:<date>` that skips the step until that date (`standards/env.md`, "Skip a step for a set time"). Only the user adds the line. A repo whose settings are too old to hold the guard needs one manual `sync-settings.py` run first.
- **Optional.** Shown once per session: `nvm install && nvm use`, `.env` drift, a protected branch that GitHub does not protect. The agent does not run them. The user decides.

If the hook fails, it prints nothing and the prompt goes on.

## GitHub SSH

If a repo has an SSH GitHub remote and `ssh -T git@github.com` does not say "successfully authenticated", the hook gives the agent the reason, the [GitHub SSH docs](https://docs.github.com/en/authentication/connecting-to-github-with-ssh) and the first-time steps. The agent walks the user through them one at a time. The user types each command with a leading `!` so it runs in the Claude Code session, because `ssh-keygen` and `gh auth login` ask questions. The check tells three failures apart, because each has a different fix:

| Cause | How it shows in `ssh -v` | Fix |
|---|---|---|
| No key | nothing is offered to GitHub | `! gh auth login -h github.com -p ssh` makes the key and uploads it |
| Key not on the account | the key is offered and refused | `! gh auth refresh -h github.com -s admin:public_key`, then `! gh ssh-key add <key>.pub` |
| Key locked | `Server accepts key`, then `Permission denied` | In a separate terminal: `SSH_AUTH_SOCK=<this session's socket> ssh-add <key>`. The key has a passphrase and is not in ssh-agent. A `!` command has no terminal, so `ssh-add` cannot ask for the passphrase there. | Check it by hand with `python3 scripts/gh-ssh-check.py [repo] [--guide]`.

## Session start sync

`scripts/sync-repos.py` runs as a global `SessionStart` hook. The repos are in `standards/repos.json`: ai-coding, rigpl-erpnext, rohit-common and haos-control. For each repo on this machine it fetches the base branch, then:

- on the base branch with no uncommitted changes: fast-forwards it
- on another branch: fast-forwards the local base branch without a checkout, so work in progress is not touched
- dirty, diverged, or checked out elsewhere: changes nothing and says why

The paths in `repos.json` start with `~` and do not fit every machine. A git-ignored `standards/repos.local.json` overrides them (`scripts/lib/repos.py`):

```json
{"code_root": "D:/coding", "paths": {"ai-coding": "D:/coding/ai-coding"}}
```

`paths` names the folder of one repo and wins. `code_root` is a folder that holds the repos by name: it is used for a repo whose path in `repos.json` does not exist. `CODE_ROOT` in the environment sets `code_root`. A worktree reads the file of the main checkout. On Windows, `~/ai-coding` may be a symlink to the real folder (`mklink /D %USERPROFILE%\ai-coding D:\coding\ai-coding`, or `New-Item -ItemType SymbolicLink`); the override makes the symlink unnecessary. A repo that is not a git repo on this machine is skipped.

After the pulls, the hook writes the settings with `sync-settings.py`: global, each dependent app, and the project or worktree of the session. The hook runs on startup, resume and `/clear`. An uncommitted `.claude/settings.json` that only the sync changed does not block a pull or `worktree-check.py`, and the agent is told to get it committed. A dependent app also gets the command to run when its skills differ from ai-coding. A repo with `copies` in `repos.json` gets the command `sync-repos.py --copy-shared <repo>` when a shared file in it differs from ai-coding (`docs/specs/collapse-guide.md`). ai-coding is pulled first, so the hooks and rules are current. Run it by hand with `python3 scripts/sync-repos.py [--check]`.

## Before a PR

`python3 scripts/pr-preview.py` prints what the PR will hold: the commits and files against the base branch, the files that are not in it (uncommitted or untracked), whether the branch is pushed, whether tests and docs are touched, and the linked issue with its open tasks. The agent shows it and asks one follow-up question: include anything else, or go ahead? The guard (`gh-pr-create-ask`) asks the user again when `gh pr create` runs.

## Branch cleanup after a merge

GitHub deletes the remote branch when the PR is merged (`delete_branch_on_merge`). The local branches and their clean, unlocked worktrees go with `gh poi`, which deletes only branches whose PR is merged. Without it, use the commands of `scripts/branch-check.py`. The session hook suggests `gh api -X PATCH repos/<owner>/<name> -F delete_branch_on_merge=true` when the setting is off, and `gh extension install seachicken/gh-poi` when the extension is missing, in every repo type, and `scripts/branch-check.py` prints the same command when merged branches exist.

## After a merge

`python3 scripts/after-merge.py <pr>` lists the issues a merged PR closes or mentions, with their state and their unchecked tasks, and the epic of each. It suggests the next 3 issues (`scripts/next-issue.py`). The agent comments on each, ticks the finished tasks, closes what is done, updates the epic, and asks the user to run `/clear` (`rules/gh-workflow.md`, step 7).

## Before a commit and before a new skill

- `python3 scripts/commit-summary.py` lists the staged files as changed, added, deleted and renamed. The agent tells the user why each changed, then commits after the user agrees (`rules/gh-workflow.md`).
- `python3 scripts/find-existing.py <keywords>` lists the repos that already do the job, most stars first. The guard asks before a new `SKILL.md` (`rules/reuse-first.md`).

## Linters are mandatory

The guard denies an edit to a file when no linter covers its type. `standards/linters.json` maps each extension to the pre-commit hook ids that lint it. The app's `.pre-commit-config.yaml` must have one of them. `.css` and `.ts` use `prettier` (`.ts` also `eslint`). `.html` needs `djlint` or `djlint-jinja`, because Frappe templates are Jinja and prettier breaks them. `.md` is covered by the md size lint. `.env*`, `.gitignore`, `.nvmrc`, `requirements*.txt` and a few more are exempt. To edit a new file type, add a linter hook to the app and its extension to `linters.json`. `check-env.py` also runs `pre-commit install-hooks` when the config has one of these hooks, so a hook that cannot install is a failure. A Bash write (`sed -i`, `tee`, `>`) gets the same linter check.

## Add it to an app

The hook runs from `~/ai-coding` on `master`. Merge and pull ai-coding first. Then, for each app (`rigpl-erpnext`, `rohit-common`), on a branch from `version-13`:

```sh
python3 ~/ai-coding/scripts/env-sync.py <app> --init    # writes .env.example and ai-coding.json
# edit BENCH_PATH, SITE and the other values, then commit both
python3 ~/ai-coding/scripts/env-sync.py <app>           # creates .env, git-ignores it
python3 ~/ai-coding/scripts/sync-gitignore.py <app>     # never-commit files (.env, keys) in .gitignore
python3 ~/ai-coding/scripts/sync-settings.py <app>      # writes the hook into .claude/settings.json
python3 ~/ai-coding/scripts/check-env.py <app>          # prints nothing when .env is right
```

Then run `pre-commit install`. Commit `.env.example`, `ai-coding.json` and `.claude/settings.json` in the app. Also replace hard-coded site names in the app `AGENTS.md` with `$SITE` (#31).

## Existing tools

`dotenv-sync` (PyPI) has a preflight command that lists keys missing from `.env`. `env-sync.py` does the same and also git-ignores `.env` and reads the main checkout's `.env` in a linked worktree. No tool compares values with a bench, a site or a git remote, so `check-env.py` stays.
