---
title: Home Assistant lint and CI
status: in-progress
created: 2026-12-19
updated: 2026-12-19
---

## Why

Home Assistant YAML uses `!secret` and `!include`. The `check-yaml` hook fails
on these tags. No check reads the config the way Home Assistant does, so a bad
automation reaches `main`. Issue #178. Part of epic #182.

## Design

### Lint (pre-commit)

- `yamllint` reads the HA tags without error. It is the YAML hook of the type.
  `check-yaml` stays out of the base config.
- `standards/home-assistant/base/.yamllint` sets the rules: 2-space indent,
  line length 120 as a warning, `truthy` allows `on` and `off`, document start
  not required.
- `standards/linters.json`: `.yaml` and `.yml` list `yamllint` and `check-yaml`.
  The guard accepts an edit when the repo has either hook. Frappe repos keep
  `check-yaml` and are not affected.
- `standards/home-assistant/base/.pre-commit-config.yaml` holds: gitleaks,
  `no-commit-to-branch` (main), `check-merge-conflict`, `check-json`,
  `check-toml`, `yamllint`, `commitlint` (commit-msg), `forbid-secret-files`,
  as in the frappe config. The base branch is `main`.
- `setup-repo.py --type home-assistant` copies the base files and the two
  caller workflows when the repo does not have them. It never overwrites.

### CI

- `.github/workflows/ha-check-config-reusable.yml` (`workflow_call`): checks
  out the repo, runs `scripts/ha-stub-secrets.py` to write a stub
  `secrets.yaml`, then runs `hass --script check_config -c .` in the
  `ghcr.io/home-assistant/home-assistant` container. Input `ha-version`
  (default `stable`). The job fails on a non-zero exit of `check_config`.
- `scripts/ha-stub-secrets.py <config dir>` finds every `!secret <name>` in
  the YAML files and writes `<name>: stub` for each name that `secrets.yaml`
  does not have. It never overwrites a key, and a second run changes nothing.
  It writes only `secrets.yaml`. The file is git-ignored, so the stub never
  reaches a commit.
- `standards/workflows/ha-check-config-caller.yml` is the caller a repo copies.
  It pins the reusable workflow to an ai-coding commit (`@PIN@`), as
  `pre-commit-caller.yml` does. The job id is `check-config`, so the check is
  named `check-config / run`.
- A repo without `configuration.yaml` passes the job with a notice.

### Tests

- `linters.json`: `.yaml` maps to `yamllint`.
- The base config has the hooks above and no `check-yaml`.
- `yamllint` with the base `.yamllint` passes a file with `!secret` and
  `!include`, and fails a file with a tab or a duplicate key (skipped when
  `yamllint` is not installed).
- `ha-stub-secrets.py`: writes the missing keys, keeps existing keys, is
  idempotent, reads `!secret` in nested files.
- The reusable workflow has `workflow_call`, runs `check_config`, and runs the
  stub script. The caller has the `@PIN@` marker and the job id.
- `setup-repo.py --type home-assistant` writes the files and a second run
  changes nothing.

`hass --script check_config` needs the HA container. It runs in CI only. No
local test starts Docker.

## Tasks

- [ ] `standards/home-assistant/base/` (`.pre-commit-config.yaml`, `.yamllint`)
- [ ] `standards/linters.json`: `.yaml` and `.yml` accept `yamllint`
- [ ] `scripts/ha-stub-secrets.py` and its tests
- [ ] `ha-check-config-reusable.yml` and the caller template, with tests
- [ ] `setup-repo.py` copies the base files and callers for the type
- [ ] Docs: `docs/developer/` page for the type lint and CI

## Open Questions

- None.
