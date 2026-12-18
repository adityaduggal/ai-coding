---
title: Doctor for the local setup of a Frappe app (#64)
status: done
created: 2026-12-19
updated: 2026-12-19
---

## Why

`check-env.py` checks that `.env` matches the bench and that the repo policy
holds. It stops at the files. A developer can still commit with Node 22, with
`developer_mode` off, with a stopped Redis, with patches that did not run, or
with a core app on the wrong branch. The checks depend on the Frappe major
(`FRAPPE_MAJOR`), so the script belongs in ai-coding, not in one app (decision
in #64).

## Design

`scripts/doctor.py [repo]` prints one line per check, `✔ <check>` or
`✘ <check>: <problem>` with an indented `fix: <hint>`. It exits 1 on any ✘. The
last line is `ai-coding-doctor v1: N/N OK on <site> (<date>)`. On success it
writes `<git dir>/ai-coding-doctor.json` with `version`, `date`, `site` and
`result`.

It reuses the `check-env.py` checks (site, frappe major, Python, remote, base
branch). The values come from `.env`, so the Python and Node versions follow
`FRAPPE_MAJOR` with no table in the script. New checks:

| Check | Pass when | Hint |
|---|---|---|
| node | `node --version` starts with `NODE_VERSION` | `nvm use <NODE_VERSION>` |
| developer mode | `developer_mode` is 1 in the site `site_config.json` | set `developer_mode` to 1 |
| app installed | `bench --site $SITE list-apps` names the app | `bench --site $SITE install-app <app>` |
| core apps | `frappe` and `erpnext` in the bench are on `version-<FRAPPE_MAJOR>` with a clean `git status` | `git -C <app> switch version-<major>` |
| services | `bench --site $SITE doctor` exits 0 (database, Redis, scheduler, workers) | `bench start`, then `bench --site $SITE enable-scheduler` |
| patches | each line of the app `patches.txt` is in `tabPatch Log` | `bench --site $SITE migrate` (the user runs it) |
| pre-commit | `pre-commit` is on `PATH` and the `pre-commit` and `commit-msg` hooks exist | `pre-commit install` |
| git identity | `user.name` and `user.email` are set | `git config user.name ...` |

The patch check reads with `bench --site $SITE mariadb -e "SELECT ..."`, a
read-only query. The script never runs `migrate`.

Out of scope: the `Dev-Check` commit trailer that reads the stamp (#65), and a
version pin for `pre-commit`.

## Tasks

- [x] `scripts/doctor.py` and `tests/test_doctor.py` with mocks for each check
- [x] Row in `docs/developer/env-check.md`

## Open Questions

- Should the guard refuse a commit when the stamp is older than 7 days? That is #65.
