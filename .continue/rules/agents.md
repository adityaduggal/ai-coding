<!-- Generated from AGENTS.md by scripts/sync-agent-files.py. Do not edit. -->

# AGENTS.md

AI rules for working with code in this repo and the repos that use it: Frappe apps and the Home Assistant repo (haos-control).

## Rules

- Before the first code change, run the env check: `rules/env-check.md`.
- Env variables and repo policy (`ai-coding.json`): `standards/env.md`. No env: `docs/developer/env-check.md`.
- Steps, model tiers and skills for each kind of work: `standards/WORKFLOWS.md`.
- When to start which agent, and when to start none: `rules/agent-start.md`.
- Baseline for every change: `rules/vendor/karpathy-guidelines.md`
  (think before coding, simplicity first, surgical changes, goal-driven execution).
- Frappe apps: `rules/frappe-rules.md`. It says which vendored file to read for each task.
- Any call to a Home Assistant server: `rules/home-assistant.md` (tiers, confirm before write).
- Every change: gh issue, branch, micro-commits, PR, user merges, cleanup (`rules/gh-workflow.md`).
- Commits, branch names, labels: `standards/GIT-STANDARDS.md`.
- Never commit `.env`, keys or backups: `standards/gitignore.txt`, applied by `scripts/sync-gitignore.py`.
- Branches: `rules/git-branches.md`. Tokens: `rules/token-savings.md`.
- Session names start with `aic-`, `rig-` or `rc-` by repo (`rules/session-names.md`).
- Every long command has a time limit: `rules/time-limits.md`.
- Every log has a size limit before it is created: `rules/logs.md`.
- Deterministic task: write a script, not a skill (`rules/scripts-over-skills.md`).
- Before you build a skill, script or action, search for an existing one: `rules/reuse-first.md`.
- Session start: `scripts/sync-repos.py` runs as a hook. GitHub SSH and commit summary: `docs/developer/env-check.md`.
- After `/clear`: `ExitWorktree` (action `keep`) only when the hook says so, or when `EnterWorktree` fails with
  "Already in a worktree session". Then `EnterWorktree` with a new name (`rules/git-branches.md`).
- Before the next issue: `python3 scripts/branch-check.py`, give its commands to the user (`rules/git-branches.md`).
- `AGENTS.md` is the only agent rules file. After you edit it, run
  `python3 scripts/sync-agent-files.py <repo root>` to update `CLAUDE.md`,
  `GEMINI.md` and `.continue/rules/`. Do not edit those files.
- Skills load by layer (global, repo type, version): `docs/developer/layers.md`.
  In each new repo or worktree, run `python3 scripts/sync-skills.py <path>`.
- Settings: `docs/developer/settings.md`. Sync with `python3 scripts/sync-settings.py`.

## Workflow

- Spec-driven: write the spec in `docs/specs/` before the code (`docs/specs/README.md`).
- Use the superpowers skills for brainstorming, plans, TDD and verification.

Good code solves today's problem simply, not tomorrow's problem prematurely.
