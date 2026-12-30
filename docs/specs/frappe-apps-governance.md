---
title: Frappe Apps Governance (rigpl-erpnext, rohit-common)
status: draft
created: 2026-12-10
updated: 2026-12-10
---

## Why

`rigpl-erpnext` and `rohit-common` have no shared rules for lint, commits,
versions, env setup, agent workflows or docs. Each repo has its own partial
setup:

- `rohit-common` has a v13-style pre-commit (black, isort, flake8). It has no CI.
- `rigpl-erpnext` has no pre-commit and no Python lint config.
- Durable rules from 131 past agent sessions live only in Claude memory.
  Other agents (Codex, Cursor, open models) cannot read them.

This spec makes ai-coding the single, tool-neutral source of these rules.
The work is tracked as epics and sub-issues in ai-coding. This spec does
not change the apps. Each sub-issue does that later.

## Current state

| Item | rigpl-erpnext | rohit-common |
|---|---|---|
| App type | Company customization app | Shared India-compliance and utility app |
| Depends on | erpnext, rohit_common | erpnext (imported, but not in `required_apps`) |
| Size | 41 doctypes, 63 reports, 71 patches, 101 tests, ~57k py lines | 24 doctypes, 24 patches, 40 tests |
| Hooks | 54 doc_events, 4 class overrides | 14 doc_events (with `*`) |
| Version | `__version__` 13.0.0, `app_version` 0.0.1 | same mismatch |
| Packaging | `setup.py` | `setup.py` + `pyproject.toml` (black/isort only) |
| Lint | `.editorconfig` (4 spaces) | pre-commit v13 style, `.flake8` max-line 200 |
| CI | `ai-docs.yml` | none |
| Agent file | `AGENTS.md`, `CLAUDE.md` = `@AGENTS.md` | same |
| Agent docs | `docs/ai/` | `docs/claude/` |

Bench `~/v12`: frappe 13.58.22, erpnext 13.55.2, all apps on `version-13`.
Python 3.8.10 (Ubuntu 20.04 on WSL). `.nvmrc` asks for node 14.21.

### Upstream tooling per Frappe version

| Tool | v13 | v14 | v15 | v16 |
|---|---|---|---|---|
| Python format | black fork (99) + isort | ruff-format, tabs | ruff-format | ruff-format |
| Python lint | flake8 (erpnext) | ruff 0.2.0 | ruff 0.13.2 | ruff 0.14.10 |
| JS | none | prettier 2.7.1 | prettier + eslint 8.44 | same |
| commitlint | none | CI | pre-commit + CI | same |
| semgrep | in-repo rules | `frappe/semgrep-rules` | same | same |
| pip-audit | none | yes | yes | yes |
| Python | >=3.7 | >=3.10 | >=3.11 | >=3.14 |
| Node | none | >=14 | >=18 | >=24 |

All branches use semantic-release. Majors are cut by hand.
`[tool.bench.frappe-dependencies]` starts in v14. frappe `develop` is now
v17-dev and ships `AGENTS.md` and `code_review.md`.

## Design

### 1. Tool-neutral rules

- The rules live in ai-coding `rules/` and `standards/`.
- Each app keeps `AGENTS.md` as the canonical agent file, at 80 lines or fewer.
- `scripts/sync-agent-files.py` generates the per-tool adapters from
  `AGENTS.md`: `CLAUDE.md` (`@AGENTS.md`), `.cursor/rules/*.mdc` and
  `.continue/rules/`. This follows the pattern of `multica-ai/andrej-karpathy-skills`.
- Baseline rules, vendored and pinned to a commit:
  - The four Karpathy principles: think before coding, simplicity first,
    surgical changes, goal-driven execution.
  - frappe `develop` `AGENTS.md` and `code_review.md`.
- The durable memory rules move into each app `AGENTS.md`:
  - The agent never pushes, migrates or runs tests. The user does.
  - The agent asks before each commit.
  - `run-tests` always uses `--skip-before-tests --skip-test-records`.
  - To re-run a patch, bump its suffix in `patches.txt`. Never add a `_v2` file.
  - Reports use `frappe.get_list`, so User Permissions apply.

### 2. Configuration, not hard-coded values

Each app has `.env.example` (committed) and `.env` (git-ignored):

```sh
BENCH_PATH=~/v12
SITE=dev-rigpl-v12
FRAPPE_MAJOR=13
PYTHON_VERSION=3.8
NODE_VERSION=14.21
GH_REPO=adityaduggal/rigpl-erpnext
GIT_REMOTE=upstream
BASE_BRANCH=version-13
```

Scripts and `AGENTS.md` read these values. `FRAPPE_MAJOR` selects the
lint overlay and the skill overlay.

Before the first code change of a session, run `scripts/check-env.py`.
It fails when a variable is missing or does not match the real bench,
site, branch, remote, Python or node. The rule is in `rules/env-check.md`.
Each workflow in `standards/workflows.yml` starts with this check.

### 3. Lint and pre-commit: the v16 toolchain with a py38 overlay

`standards/frappe/base/` holds the frappe version-16 files without change:
`.pre-commit-config.yaml`, `[tool.ruff]`, `.editorconfig` (tabs) and the
CI linters (semgrep, pip-audit, commitlint).

`standards/frappe/v13/` overrides only these values:

- `target-version = "py38"`. The v16 value (py314) rewrites code into syntax
  that fails on Python 3.8.
- Also ignore `UP007` and `UP045`. PEP 604 annotations are a runtime risk on 3.8.
- Also ignore `UP030` and `UP031`. frappe v14 ignores them for translation strings.
- Install pre-commit with `uv tool install pre-commit --python 3.12` and set
  `default_language_version: python: python3.12`. pre-commit-hooks v6 needs
  Python 3.9 or later. The system Python is 3.8.
- JS hooks use nvm node 24. `bench build` stays on node 14.

The overlay gets smaller at each upgrade. v16 needs no overlay.

Dry run (ruff 0.14.10, v13 overlay, check only):

| App | Lint findings | Auto-fixable | Files to format |
|---|---|---|---|
| rohit-common | 658 | 454 | 153 of 211 |
| rigpl-erpnext | 1465 | 858 | 406 of 568 |

Rollout is gradual, one touched file at a time. If a change touches a file
that is not formatted, make two commits:

1. `style: format <file>`, with only the formatter output and auto-fixes.
2. The real change.

CI lints only changed files: `pre-commit run --from-ref origin/version-13`.
`version-12` is frozen, so backports need no extra handling.

### 4. Versions and requirements

- SemVer: MAJOR is the Frappe major (13). MINOR comes from a `feat` commit.
  PATCH comes from a `fix` commit.
- `__version__` is the only source. `app_version` in `hooks.py` reads it.
- semantic-release runs with `branches: ["version-13"]`. It makes tags like `v13.1.0`.
- Declare the dependencies in `required_apps`. Add `erpnext` to `rohit_common`.
- Add `[tool.bench.frappe-dependencies]` to `pyproject.toml`, ready for v14:
  `frappe = ">=13.0.0,<14.0.0"`, `erpnext = ">=13.0.0,<14.0.0"`.
- Each README has a compatibility matrix: app version, frappe, erpnext,
  Python and node.
- A script compares `requirements.txt` with the frappe and erpnext v13 pins.

### 5. Git

- Branch name: `<type>/<issue#>-<slug>`, from `version-13`.
  The `no-commit-to-branch` hook blocks commits to `version-13`.
- One logical change per commit, in Conventional Commits format.
  commitlint types: `build chore ci docs feat fix perf refactor revert style test`.
- `standards/labels.yml` holds the label taxonomy. A script adds the labels
  to all three repos. It never deletes an existing label.
- The issue and PR templates are shared. The PR template has a linked issue,
  test evidence and a doc-impact checkbox.

### 6. Workflows, models and tokens

`standards/workflows.yml` defines five workflows: feature, bugfix, docs,
upgrade and backport. For each step it lists the model tier and the skills
that load. Nothing loads "just in case".

`standards/models.yml` maps tiers to models for each provider:

| Tier | Jobs | Claude | Open model (example) |
|---|---|---|---|
| large | plan, review | Opus / Fable | Qwen3-Coder, DeepSeek |
| mid | implement, docs | Sonnet | Qwen3-Coder 30B |
| small | search, test runner | Haiku | small local model (Ollama) |

Skills:

- Use `frappe/skills` (pinned) as the Frappe skill base. Install it per repo
  into `.agents/skills`, which every agent tool can read.
- The `frappe-app-rules` skill of ai-coding holds the house rules and, in one
  file for each major, the differences (v13, py3.8, no Pilot). It replaces the
  `rigpl-v13` and `frappe-dev` skills.
- Heavy skills are user-invoked only: `deep-app-audit`, `ship-it`,
  `draft-security-advisory`.
- Enable large plugins per project, not globally. For example,
  `seo-aeo-geo-ultimate` (27 skills) belongs only to rigpl website work.
- Add v14, v15 and v16 overlays at each upgrade.

Token budget:

- `scripts/token-report.py` measures the always-on tokens: agent files,
  skill descriptions, MCP tools and the SessionStart hook output.
  CI fails above 5,000 tokens.
- Measure `rtk gain` first. Then add rtk filters for `bench`, `git log`,
  pytest and pip output.
- An agent never reads a full log. The small-tier test runner returns
  only the failures.

### 7. Documentation

- Rename `docs/claude/` to `docs/ai/` in rohit-common, so the name is tool-neutral.
- Each app uses the folders of `docs-index.md`: `docs/ai/`, `docs/developer/`,
  `docs/sysadmin/`, `docs/user/` and `docs/designs/`.
- Shared rules live only in ai-coding. The apps link to them and do not copy them.
- Each PR has a doc-impact checkbox. The `no-docs-needed` label skips it.
- Issue #2 links each setup guide as it is written.

## Tasks

Each epic and sub-issue is a GitHub issue in ai-coding:

- [ ] E1 Tool-neutral agent rules: #3 (#4–#7)
- [ ] E2 Git standards: #8 (#9–#13)
- [ ] E3 Lint and pre-commit: #14 (#15–#23)
- [ ] E4 Versions and requirements: #24 (#25–#28)
- [ ] E5 WSL environment: #29 (#30–#33, #50)
- [ ] E6 Workflows and models: #34 (#35–#38)
- [ ] E7 Documentation workflow: #39 (#40–#42)
- [ ] E8 Token budget and on-demand skills: #43 (#44–#48)
- [ ] E9 Security and guardrails by layer: #53 (#54–#58)

## Open Questions

- Which open models and providers come first: Ollama local, OpenRouter, or both?
- Decided (#205): `rohit-common` does not keep the `erpnext-apps` remote. It is removed.
