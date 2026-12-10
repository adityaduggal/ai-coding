---
title: Workflows and model tiers (epic #34), with enforced env check
status: draft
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
     denies file edits until the check has passed in this session. The
     guard runs `check-env.py` once and caches a pass in the session
     temp directory, keyed by repo path and the mtime of `.env`.
     A failed check denies the edit and shows the failure lines.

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
`claude` (Opus or Fable, Sonnet, Haiku), `ollama` and `openrouter`.
It also has a short `how_to_read` note for each agent tool.
`scripts/lib/workflows.py` has `resolve(workflow, step_id, provider)`, which
returns the model. A test proves that every step of every workflow resolves
for every provider. This meets "each step resolves to a model".

### frappe-v13 skill

One `frappe-v13` overlay skill replaces `rigpl-v13` and `frappe-dev`. It
holds only the v13 differences: Python 3.8, no Pilot, patch re-run rule.
It loads in layer `frappe-app:13` in `standards/skills.json`. `sync-skills`
already reads that file.

## Tasks

Order matters. Each task is one commit, written test first.

- [ ] T1 Env standard (#30): write `standards/env.md` with the variables
  `BENCH_PATH, SITE, FRAPPE_MAJOR, PYTHON_VERSION, NODE_VERSION, GH_REPO,
  GIT_REMOTE, BASE_BRANCH`. State that none are secret and `.env` is
  git-ignored. Link it from `AGENTS.md`. Test: a test parses the variable
  list in `env.md` and compares it with `.env.example` (T2).
- [ ] T2 Example file (#31): add `.env.example` here with the v13 values
  from the spec, and add `.env` to `.gitignore`. The app repos get their
  copy in their own PRs. Test: `git check-ignore .env` succeeds.
- [ ] T3 Env loader (#32): `scripts/lib/env.py` with `load(repo) -> dict`
  and `require(repo, names) -> dict` (raises `EnvError` with one line).
  Reuse the parse in `layers.read_env`: move it to `env.py` and import it
  from `layers.py`. Add `scripts/lib/env.sh` for shell scripts. Tests:
  missing `.env`, empty value, quoted value, process env wins.
- [ ] T4 Env check (#50): `scripts/check-env.py [repo]`, Python 3.8, no
  dependencies. Implements the six checks in `rules/env-check.md`. Each
  check is a function `check_<name>(env, repo) -> list of str`.
  Tests use a temp fake bench (`apps/frappe/__init__.py` with
  `__version__`, `sites/<site>/`, `env/bin/python` stub) and a temp git
  repo. Cases: all good prints nothing and exits 0; wrong `SITE`, wrong
  `FRAPPE_MAJOR`, wrong `BASE_BRANCH`, wrong `GH_REPO` each print one line
  and exit 1; missing `.env`; variable in `.env.example` missing from `.env`.
- [ ] T5 Gate in the guard: add check `env-check-passed` to
  `scripts/guard.py` and a rule in the `frappe-app` layer for `tool: edit`.
  The rule needs inline `tests` like the other rules. Cases: deny on a
  failing env, allow after a pass, re-check when `.env` changes, allow
  edits to `.env.example` and to files outside the repo.
  Optional, same task: a SessionStart hook line in
  `standards/claude-settings.json` that runs `check-env.py`.
- [ ] T6 Workflows (#35): write `standards/workflows.yml` and
  `scripts/render-workflows.py` (with `--check`). Add the CI step. Link
  `standards/WORKFLOWS.md` from `AGENTS.md`. Tests: every workflow has
  `check-env` as step 1; every tier is one of the three; every skill name
  exists in `standards/skills.json`; push, migrate and run-tests are
  `user_only`; the rendered file matches the YAML.
- [ ] T7 Model tiers (#36): write `standards/models.yml` and
  `scripts/lib/workflows.py` with `resolve(workflow, step_id, provider)`.
  Test: every step of every workflow resolves for `claude`, `ollama` and
  `openrouter`; an unknown provider raises.
- [ ] T8 frappe-v13 skill (#37): merge `rigpl-v13` and `frappe-dev` into one
  `frappe-v13` skill in `~/.agents/skills`, then list it under
  `frappe-app:13` in `standards/skills.json`. Remove the two old names
  from every layer. Test: `tests/test_sync_skills.py` case for the layer.
  The skill files live outside this repo, so list the new skill source
  (or move it into the repo) as the first decision of this task.
- [ ] T9 Token check: run `scripts/token-report.py . --repo-only --max 5000`
  after T6 to T8. Fix any overflow.

Not in this plan: #38 (v14, v15, v16 overlays). It waits for an upgrade.
Leave #38 open, and keep the `skills` and `layers` format ready for it.

## Open Questions

- T5: is a guard that denies edits too strict while the user fixes `.env`?
  The alternative is `ask` instead of `deny`. Recommendation: `deny`,
  because a wrong env is the failure this plan exists to stop, and the user
  fixes `.env` in one step.
- T8: where does the `frappe-v13` source live? Recommendation: in this repo
  under `skills/frappe-v13/`, so it has a PR and a test, and `sync-skills`
  copies it to the store.
- Which open models go in `models.yml` first (the governance spec asks the
  same)? Recommendation: one Ollama and one OpenRouter entry, as #36 says.
