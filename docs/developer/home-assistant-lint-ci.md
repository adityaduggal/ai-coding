# Home Assistant lint and CI

A repo of type `home-assistant` has two checks. Both run on each push and pull
request. Spec: `docs/specs/home-assistant-lint-ci.md`.

## Pre-commit

`check-yaml` fails on the Home Assistant tags `!secret` and `!include`. The base
config uses `yamllint` instead. It reads the tags without error.

| File | Purpose |
|---|---|
| `standards/home-assistant/base/.pre-commit-config.yaml` | Hooks: gitleaks, `no-commit-to-branch` (main), merge-conflict, json, toml, yamllint, commitlint, forbid-secret-files |
| `standards/home-assistant/base/.yamllint` | 2-space indent, line length 120 (warning), `on` and `off` allowed |

`setup-repo.py <repo> --type home-assistant` copies both files, and
`commitlint.config.js`. It never overwrites a file the repo has.

`standards/linters.json` lets the guard accept an edit to a `.yaml` file when the
repo has the `yamllint` hook or the `check-yaml` hook.

## CI

| Workflow | Check name | Does |
|---|---|---|
| `pre-commit.yml` | `pre-commit / run` | Runs the hooks on the changed files |
| `check-config.yml` | `check-config / run` | Runs `hass --script check_config` in the Home Assistant container |

Both are small callers that `setup-repo.py` writes. They pin the shared workflow
in ai-coding to a commit. To move the pin, put a newer ai-coding commit after the `@`.

`check-config` writes a stub `secrets.yaml` first
(`scripts/ha-stub-secrets.py`). Each `!secret` gets the value `stub`. A real
secret never reaches CI. A repo without `configuration.yaml` passes with a notice.

Inputs of the shared workflow: `ha-version` (image tag, default `stable`) and
`config-dir` (default `.`). Pin `ha-version` to the version of the server, so CI
checks the same Home Assistant that runs at home.

## Check it locally

```sh
pre-commit run --all-files
python3 scripts/ha-stub-secrets.py <config dir>
docker run --rm -v <config dir>:/config --entrypoint hass \
  ghcr.io/home-assistant/home-assistant:stable --script check_config -c /config
```

Add `check-config / run` to the required checks of the branch ruleset after the
first green run.
