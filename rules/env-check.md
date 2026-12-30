# Check the environment before coding

These rules apply to every repo that uses ai-coding, for humans and for all agents.

## Rule

Before the first code change of a session, run the env check. If it fails, stop and fix the environment first. Do not guess a value.

```sh
python3 scripts/check-env.py
```

## What the check does

0. Fail if `ai-coding.json` is missing. A repo of type `tooling` skips the `.env` and bench checks.
1. Load `.env`. Fail if `.env` is missing, and name `.env.example` as the template.
2. Fail if a variable from `.env.example` is missing or empty in `.env`.
3. Compare each value with the real environment:
   - `BENCH_PATH` exists and contains `apps/frappe`.
   - `SITE` exists in `$BENCH_PATH/sites`.
   - `FRAPPE_MAJOR` matches the major of `frappe.__version__` in the bench.
   - `PYTHON_VERSION` matches `$BENCH_PATH/env/bin/python --version`.
   - `NODE_VERSION` matches `.nvmrc`.
   - `BASE_BRANCH` exists as `GIT_REMOTE/BASE_BRANCH` and the current branch contains it.
   - `GIT_REMOTE` is a remote of the repo, and `GH_REPO` matches its URL.
   - If `BENCH_PATH` is wrong, the check reports only that and skips the bench checks.
4. Check the repo policy in `ai-coding.json` (`standards/env.md`):
   - The work branch is not protected, and is named `<type>/<issue#>-<slug>`. Make a gh issue first. A detached HEAD passes the prompt hook, so read-only work in a new job is not blocked. The edit gate still denies edits until the branch exists.
   - `BASE_BRANCH` equals `base_branch`.
   - Each remote other than `GIT_REMOTE` is in `allowed_remotes`, has an HTTPS URL and has its push URL set to `DISABLED`. A repo without `.env` takes the remote of the base branch as `GIT_REMOTE`.
   - `.pre-commit-config.yaml` exists and the pre-commit hook is installed.
   - The commitlint hook runs on a valid message. A hook that crashes blocks every commit.
   - Frappe apps: the prod and dev requirements files exist.
5. Print one line per failure. Print nothing else on success.
6. Name the open issues without a `priority:` label, on stderr. This is a note, not a failure. It says nothing when `gh` fails.

## Why

A wrong value makes the agent work against the wrong site, branch, repo or Python version. The check catches this before any code changes, which costs less than a revert.
