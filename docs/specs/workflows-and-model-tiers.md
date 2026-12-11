---
title: Workflows and model tiers (epic #34), with enforced env check
status: in-progress
created: 2026-12-10
updated: 2026-12-10
---

## Why

Each kind of work needs a defined workflow, and each step needs the cheapest
model tier that can do it. Epic #34 defines both (#35, #36, #37, #38).

Every workflow must start with the env check (`rules/env-check.md`, #50).
Today that rule is only text in `AGENTS.md`. Nothing stops an agent from
editing code with a wrong `SITE`, `FRAPPE_MAJOR` or `BASE_BRANCH`. This plan
makes the env check a hard gate, and it builds the env pieces that the check
needs (#30, #31, #32, #50). Those belong to epic #29, but #34 cannot meet its
"first step of each workflow" requirement without them.

Spec: `docs/specs/frappe-apps-governance.md` §2 and §6.

## Design

### Env enforcement, in three layers

1. **Data.** `standards/env.md` lists the variables. `scripts/lib/env.py`
   loads `.env` and fails with one clear line on a missing variable.
2. **Check.** `scripts/check-env.py` compares each value with the real
   environment, as `rules/env-check.md` lists. It prints one line per
   failure and nothing on success. Exit 1 on failure.
3. **Gate.** Two things make it hard to skip:
   - Every workflow in `standards/workflows.yml` has `check-env` as step 1.
     A unit test fails if any workflow does not.
   - A guard rule in `standards/guardrails.json` (layer `frappe-app`)
     denies file edits in the repo while `check-env.py` fails. The guard
     runs the check on each edit, with no cache: the check is cheap and a
     cache could hide a changed branch. Edits to `.env` and `.env.example`
     stay allowed, so the user can fix them. The failure lines go into the
     deny message.

The guard keeps the existing rule: if the guard itself errors, it allows the
action (`scripts/guard.py` docstring). A missing `.env` is not a guard
error. It is an env check failure and denies the edit.

### Workflows

`standards/workflows.yml` has five workflows: `feature`, `bugfix`, `docs`,
`upgrade`, `backport`. Each step has:

- `id`, and `do` (one line)
- `tier`: `large`, `mid`, `small`
- `skills`: list of skills that load for the step (empty is allowed)
- `user_only: true` for push, migrate and run-tests. The agent prints the
  command and the user runs it.

Step 1 of every workflow is `check-env` (tier `small`, no skills).
The style-commit-first rule (#22) is not part of this plan.

`standards/WORKFLOWS.md` is rendered from the YAML by
`scripts/render-workflows.py`. CI runs it with `--check`, the same pattern
as `sync-agent-files.py --check`.

### Model tiers

`standards/models.yml` maps each tier to a model for each provider:
`claude` only (Opus or Fable, Sonnet, Haiku). Decision: no open models
yet. The format allows more providers later without a code change.
It also has a short `how_to_read` note for each agent tool.
`scripts/lib/workflows.py` has `resolve(workflow, step_id, provider)`, which
returns the model. A test proves that every step of every workflow resolves
for the `claude` provider. This meets "each step resolves to a model".

### frappe-v13 skill

One `frappe-v13` overlay skill replaces `rigpl-v13` and `frappe-dev`. It
holds only the v13 differences: Python 3.8, no Pilot, patch re-run rule.
Decision: it lives in the `version-13` branch of each app repo, under
`.agents/skills/frappe-v13/`, not in ai-coding. It travels with the code it
describes, and other branches never see it. ai-coding only drops the two old
names from `standards/skills.json`.

## Tasks

Order matters. Each task is one commit, written test first.

- [x] T1 Env standard (#30): write `standards/env.md` with the variables
  `BENCH_PATH, SITE, FRAPPE_MAJOR, PYTHON_VERSION, NODE_VERSION, GH_REPO,
  GIT_REMOTE, BASE_BRANCH`. State that none are secret and `.env` is
  git-ignored. Link it from `AGENTS.md`. Test: a test parses the variable
  list in `env.md` and compares it with `.env.example` (T2).
- [x] T2 Example file (#31): add `.env.example` here with the v13 values
  from the spec, and add `.env` to `.gitignore`. The app repos get their
  copy in their own PRs. Test: `git check-ignore .env` succeeds.
- [x] T3 Env loader (#32): `scripts/lib/env.py` with `load(repo) -> dict`
  and `require(repo, names) -> dict` (raises `EnvError` with one line).
  Reuse the parse in `layers.read_env`: move it to `env.py` and import it
  from `layers.py`. Add `scripts/lib/env.sh` for shell scripts. Tests:
  missing `.env`, empty value, quoted value, process env wins.
- [x] T4 Env check (#50): `scripts/check-env.py [repo]`, Python 3.8, no
  dependencies. Implements the six checks in `rules/env-check.md`. Each
  check is a function `check_<name>(env, repo) -> list of str`.
  Tests use a temp fake bench (`apps/frappe/__init__.py` with
  `__version__`, `sites/<site>/`, `env/bin/python` stub) and a temp git
  repo. Cases: all good prints nothing and exits 0; wrong `SITE`, wrong
  `FRAPPE_MAJOR`, wrong `BASE_BRANCH`, wrong `GH_REPO` each print one line
  and exit 1; missing `.env`; variable in `.env.example` missing from `.env`.
- [x] T5 Gate in the guard: add edit check `env-check` to
  `scripts/guard.py` and a rule in the `frappe-app` layer for `tool: edit`.
  The rule needs inline `tests` like the other rules. Cases: deny on a
  failing env, allow on a good env, allow edits to `.env`, `.env.example`
  and files outside the repo. No SessionStart hook: the guard already
  runs the check.
- [x] T6 Workflows (#35): write `standards/workflows.yml` and
  `scripts/render-workflows.py` (with `--check`). Add the CI step. Link
  `standards/WORKFLOWS.md` from `AGENTS.md`. Tests: every workflow has
  `check-env` as step 1; every tier is one of the three; every skill name
  exists in `standards/skills.json`; push, migrate and run-tests are
  `user_only`; the rendered file matches the YAML.
- [x] T7 Model tiers (#36): write `standards/models.yml` (provider `claude`
  only) and `scripts/lib/workflows.py` with
  `resolve(workflow, step_id, provider)`. Test: every step of every
  workflow resolves for `claude`; an unknown provider raises.
- [ ] T8 frappe-v13 skill (#37): in `rigpl-erpnext` and `rohit-common`, on
  a branch from `version-13`, merge `rigpl-v13` and `frappe-dev` into
  `.agents/skills/frappe-v13/`, then open one PR per app. This part is
  outside this repo and waits for a session in each app. ai-coding side,
  done: `frappe-v13` is in `external_skills` of `workflows.yml`, the old
  skills were never in `standards/skills.json`, and `layers.md` names the
  new location.
- [x] T9 Token check: run `scripts/token-report.py . --repo-only --max 5000`
  after T6 to T8. Fix any overflow.

- [x] T10 Env sync (#32): `scripts/env-sync.py` keeps `.env` in step with
  `.env.example`, and `--init` writes the example for an app.
- [x] T11 Prompt hook: `scripts/env-prompt.py` runs the check before each
  message in a frappe-app and suggests optional commands once per session.
  It is wired in the `frappe-app` layer of `standards/claude-settings.json`.
  Docs: `docs/developer/env-check.md`.
- [ ] T12 Roll out to `rigpl-erpnext` and `rohit-common`: after ai-coding is
  merged and pulled, run the four commands in `docs/developer/env-check.md`
  in each app and open one PR per app. Outside this repo.

- [x] T13 Repo policy: `ai-coding.json` (type, base branch, protected
  branches, prod and dev requirements) for all three repos. `check-env.py`
  enforces: protected branch, issue-numbered branch, pre-commit installed,
  base branch match, requirements files. ai-coding is type `tooling`.
- [x] T14 Linters mandatory: guard rule `linter-defined` and
  `standards/linters.json`. No linter for a file type, no edit.
- [x] T15 Fix-first checks in the prompt hook: settings, skills and md size
  caps. Setup steps when `ai-coding.json` or `.env` is missing. GitHub
  branch protection hint.
- [x] T21 GitHub workflow mandatory: `rules/gh-workflow.md`, guard rules
  against commit and local merge on a protected branch, and the steps
  `issue`, `pr`, `merge` and `cleanup` in every workflow. `.css`, `.ts` and
  `.html` linters added to `standards/linters.json`.
- [x] T22 Session and commit rules (#83): GitHub SSH check and guide,
  `scripts/commit-summary.py`, `scripts/sync-repos.py` as a `SessionStart`
  hook, `scripts/find-existing.py` and `rules/reuse-first.md`, guard rule
  `new-skill`.
- [x] T23 After-merge rule (#85): `scripts/after-merge.py`, the `after-merge`
  workflow step, and the rule to update issues and epic, then ask for `/clear`.
- [x] T24 Branch cleanup and the pre-PR question (#87): `scripts/pr-preview.py`,
  guard rule `gh-pr-create-ask`, hints for `delete_branch_on_merge` and `gh poi`,
  and the rule text in `rules/gh-workflow.md`.
- [x] T16 Models enforced (requirement 8, #93): `scripts/sync-agents.py` writes
  `~/.claude/agents/ai-large.md`, `ai-mid.md` and `ai-small.md` (model from
  `models.yml`, provider `claude`). A `SessionStart` hook runs it and names the
  tier subagents. Checked first with `find-existing.py`: gearbox (17 stars),
  claude-router (8) and others route by guessing the task; none reads our
  `models.yml`, where the tier of each step is already set. So a 60-line script.
  One global directory, not one per repo: the agents are the same everywhere.
- [ ] T17 Micro-commits (requirement 9): a guard rule that asks before a
  commit that stages more than N files or lines. Pick N from the atomic
  commits standard.
- [ ] T18 Version control (requirement 10): one version source and SemVer
  tags in all three repos (#25). Add a `version_file` field to
  `ai-coding.json` and check it.
- [ ] T19 Gate ai-coding itself: a `tooling` layer so the edit gate and the
  prompt hook run in ai-coding too. Today only `frappe-app` has them.
- [ ] T20 Requirements install check: verify the prod and dev packages are
  installed in the bench env (#26, #28).

Not in this plan: #38 (v14, v15, v16 overlays). It waits for an upgrade.
Leave #38 open, and keep the `skills` and `layers` format ready for it.

## Decisions

- T5 guard denies edits when the env check fails.
- The `frappe-v13` skill lives in the `version-13` branch of each app.
- No open models in `models.yml` for now.

## Open Questions

None.
