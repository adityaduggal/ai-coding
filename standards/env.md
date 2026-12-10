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

Run `python3 scripts/check-env.py` before the first code change (`rules/env-check.md`).
