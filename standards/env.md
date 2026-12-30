# Environment variables

Each repo has `.env.example` (committed) and `.env` (git-ignored). Copy the example to `.env` and set the values. Scripts and rules read the values from `.env`. They never name a bench, site or branch directly.

None are secret. `.env` is still git-ignored because the values differ for each machine.

| Variable | Meaning | Checked against |
|---|---|---|
| `BENCH_PATH` | Bench folder | contains `apps/frappe` |
| `SITE` | Development site | folder in `$BENCH_PATH/sites` |
| `FRAPPE_MAJOR` | Frappe major version | `frappe.__version__` in the bench |
| `PYTHON_VERSION` | Python `major.minor` of the bench | `$BENCH_PATH/env/bin/python --version` |
| `NODE_VERSION` | Node version | `.nvmrc` |
| `GH_REPO` | `owner/name` on GitHub | URL of `GIT_REMOTE` |
| `GIT_REMOTE` | Remote name for the repo | `git remote` |
| `BASE_BRANCH` | Branch the work starts from | the branch the work starts from |

`FRAPPE_MAJOR` also selects the lint overlay and the skill overlay.

### Home Assistant repos (type `home-assistant`)

A `home-assistant` repo has no bench. It needs these variables instead (`docs/specs/home-assistant-repo-type.md`). `GH_REPO`, `GIT_REMOTE` and `BASE_BRANCH` are as above. `.env.example` names every variable and holds no secret value. Only the first two rows must have a value.

| Variable | Meaning | Checked against |
|---|---|---|
| `HA_URL` | Home Assistant address | a LAN host: a private, loopback or link-local address, or a name that resolves only to those, also with a trailing dot |
| `HA_TOKEN_READ` | Long-lived token of a non-admin user (T0 and T1) | `GET $HA_URL/api/` answers 200 |
| `HA_TOKEN_ADMIN` | Long-lived token of an admin user (T2 and T3) | named in `.env.example`; may be empty |
| `HA_BACKUP_KEY` | Key that encrypts backups | named in `.env.example`; may be empty |
| `GDRIVE_*` | Google Drive backup settings (`GDRIVE_ACCOUNT`, `GDRIVE_CLIENT_ID`, `GDRIVE_CLIENT_SECRET`, `GDRIVE_REFRESH_TOKEN`, `GDRIVE_FOLDER`) | named in `.env.example`; may be empty |

Unlike the variables above, which are not secret, the tokens and keys are secrets: `.env` is git-ignored and gitleaks blocks them. The check never prints a token.

Run `python3 scripts/check-env.py` before the first code change (`rules/env-check.md`).

## Repo policy: `ai-coding.json`

Each repo (ai-coding, rigpl-erpnext, rohit-common) commits `ai-coding.json` at its root. It holds the rules that are the same on every machine. `.env` holds the values that differ by machine.

```json
{
  "type": "frappe-app",
  "base_branch": "version-13",
  "protected_branches": ["version-13", "version-13-hotfix"],
  "requirements": {"prod": "requirements.txt", "dev": "requirements-dev.txt"},
  "parked_branches": {
    "docs/shopfloor-roadmap": "Shop-floor epic #304: keep out of version-13 until the user says go"
  }
}
```

| Field | Meaning |
|---|---|
| `type` | `frappe-app` (needs `.env` and a bench), `tooling` (ai-coding itself: no bench) or `home-assistant` (no bench, no `requirements`; default base branch `main`) |
| `base_branch` | Branch the work starts from. `BASE_BRANCH` in `.env` must equal it. |
| `protected_branches` | Branches nobody works on or pushes to. Patterns such as `version-*` are allowed. ai-coding lists `master`. |
| `requirements` | Frappe apps only: the file of production packages and the file of development packages |
| `parked_branches` | Branches that stay unmerged on purpose, each with its reason. `scripts/branch-check.py` lists them and they do not block the next issue. Only the user adds a branch. The default is `{}`. |
| `allowed_remotes` | Git remotes other than `GIT_REMOTE` that the repo needs, each with its reason. Each one is read-only: an HTTPS URL, and `git remote set-url --push <name> DISABLED`. `scripts/check-env.py` reports every other remote. Only the user adds one. The default is `{}`. |
| `autonomous` | `true` lets a script push, open and merge a PR without the user, for an issue that the owner approved (`docs/developer/loop.md`). Only ai-coding has it, as a test. `scripts/approved-pr.py` reads it from `master` on GitHub, so a branch cannot turn it on. Only the user turns it on, or off by removing it. The default is `false`. |

`python3 scripts/env-sync.py <repo> --init` writes the file (`--type tooling` for ai-coding).

## What the env check enforces

`scripts/check-env.py` and the prompt hook `scripts/env-prompt.py` (`docs/developer/env-check.md`) enforce these. "Stop" means the agent changes no code, and the guard denies edits, until it is fixed. "Fix first" means the agent tells the user the command before work.

| # | Requirement | How | Result |
|---|---|---|---|
| 1 | pre-commit is enforced | `.pre-commit-config.yaml` exists and the hook is installed | stop |
| 2 | Each repo defines its branch and requirements | `ai-coding.json`; `BASE_BRANCH` must match; both requirement files must exist | stop |
| 3 | Protected branches are protected | The work branch is never protected; GitHub protection is checked and a command is suggested (`docs/developer/branch-protection.md`) | stop, hint |
| 4 | Linting is mandatory | The guard denies an edit when no linter covers the file type (`standards/linters.json`) | edit denied |
| 5 | Prod and dev requirements are defined | `requirements.prod` and `requirements.dev` in `ai-coding.json` | stop |
| 6 | ai-coding sets the settings for all apps | `sync-settings.py --check` | fix first |
| 7 | ai-coding md limits apply | `agent-docs-lint.py` | fix first |
| 8 | ai-coding picks the model for each step | `standards/models.yml`; enforcement is not built yet | planned |
| 9 | Issue first, then micro-commits | The branch must be `<type>/<issue#>-<slug>`; commitlint needs `(#issue)`; a size check is not built yet | stop |
| 10 | Version control on all three repos | SemVer and one version source (#25); not built yet | planned |
| 11 | Skills load by layer | `sync-skills.py --check` | fix first |

| 12 | GitHub SSH works | `scripts/gh-ssh-check.py` runs in the hook; when it fails, the docs link and the first-time steps are given once per session | fix first |
| 13 | The user is told what each commit holds | `scripts/commit-summary.py` before each commit; the agent explains each file in one line and commits after the user agrees | rule |
| 14 | Script before skill | `rules/scripts-over-skills.md` | rule |
| 15 | Dependent repos are current at session start | `scripts/sync-repos.py` as a `SessionStart` hook: ai-coding, rigpl-erpnext and rohit-common (`standards/repos.json`) | fix first |
| 16 | Reuse first: no new skill if a better or similar one exists; more stars wins | `scripts/find-existing.py`; the guard asks before a new `SKILL.md` | ask |

| 17 | A PR is always a draft; the user marks it ready and merges only after the tests pass | guard rule `gh-pr-create-not-draft`; `gh pr ready` is denied for the agent; `rules/gh-workflow.md` | deny |
| 18 | After a merge the agent updates the issues and the epic, then asks the user to clear the context | `scripts/env-prompt.py` tells the agent to run `scripts/after-merge.py <pr>` when the prompt says a PR is merged; the `after-merge` step of every workflow | hint |
| 19 | Before a PR is created the agent shows what it holds and asks whether to add anything else | `scripts/pr-preview.py`; the guard asks (`gh-pr-create-ask`) | ask |
| 20 | After a merge the merged local and remote branches are deleted, never a branch with work in progress | GitHub `delete_branch_on_merge`, `gh poi`, `scripts/branch-check.py` | hint |

| 21 | commitlint runs: a crashing hook blocks every commit | `check-env.py` runs `pre-commit run commitlint` on a valid message when the config has the hook | stop |
| 22 | Claude settings are current: new hooks and deny rules reach every repo | the guard rule `sync-drift` runs `sync-settings.py --check` and denies edits while it fails; skills and agent docs drift stay "fix first" | edit denied |
| 23 | No long command without a time limit | `scripts/guard.py` (`time-limit`) denies tests, long work and background commands without `timeout`; `rules/time-limits.md` | deny |

### Why a row is `rule` or `hint`

A `rule` or `hint` row has a step that a script cannot force. Each such row needs a written reason here: a new one fails `tests/test_env_standard.py` without it.

- **Row 13** The agent's one-line note on each file is free text, so no script can judge it. `commit-summary.py` gives the data. The user chose to allow `git commit` (`standards/claude-settings.json`), so there is no ask before it, and the user sees the note in chat.
- **Row 14** Whether a task is deterministic is a judgement. The check point is row 16: the guard asks before a new `SKILL.md`, and `find-existing.py` shows the alternatives.
- **Row 18** The hook starts `after-merge.py` when the user says a PR is merged. The agent still writes the issue comments, which need judgement, and only the user can clear the context. A hook cannot run `/clear`, so new work is denied until the user clears, or says `continue without clear` (`scripts/lib/cleargate.py`).
- **Row 20** The agent never deletes a branch: the user runs the commands in a second terminal. So there is no agent step to force. The hook checks the two things a script can: the GitHub setting `delete_branch_on_merge`, and that `gh poi` is installed. `branch-check.py` lists what is left before the next issue.

### Skip a step for a set time

The user may skip a step with one line in `.env`: `AI_CODING_SKIP=<step>:<YYYY-MM-DD>`, several steps separated by commas. The step is skipped through that date, then it is mandatory again. Each message of a skippable step ends with the exact line to add. While a skip is active, the hook says so once per session.

- Skippable steps are in `standards/skippable.json`: `sync-settings`, `sync-skills`, `agent-docs`, `gh-ssh`. A step that protects data (protected branch, issue-numbered branch, the deny rules for force-push and `gh pr ready`) is not listed.
- A step without a date, an unknown step, a bad date or a past date is not skipped.
- Only the user sets it. The guard denies an agent edit of the variable (rules `skip-agent-edit` and `skip-agent-set`). `.env` is git-ignored, so a skip stays on one machine.
- `.env.example` does not list it, and `env-sync.py` does not call it an extra key.

When `ai-coding.json` or `.env` is missing, the hook prints the setup steps.
