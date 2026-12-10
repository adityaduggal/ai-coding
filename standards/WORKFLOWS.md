# Workflows

Generated from `workflows.yml` by `scripts/render-workflows.py`. Do not edit.
Model tiers map to models in `models.yml`. Step 1 is always the env check
(`rules/env-check.md`). The agent asks before each commit. Steps marked
`user` are run by the user.

## feature

| Step | Tier | Skills | Who | Does |
|---|---|---|---|---|
| `check-env` | small | - | agent | Run python3 scripts/check-env.py. Stop and fix .env if it prints anything. |
| `plan` | large | superpowers:brainstorming, superpowers:writing-plans, frappe-app-dev, frappe-v13 | agent | Write the spec and its task list in docs/specs/. |
| `implement` | mid | superpowers:test-driven-development, frappe-app-dev, frappe-v13, code-style | agent | Write the failing test, then the code, one task at a time. |
| `run-tests` | small | - | user | Print the run-tests command. The user runs it. A small model reads the output and returns only the failures. |
| `migrate` | - | - | user | Print the bench migrate command when a patch or a doctype changed. The user runs it. |
| `review` | large | frappe-code-review | agent | Review the diff against the spec. |
| `docs` | mid | technical-writing | agent | Update the docs the change affects (doc-impact checkbox). |
| `commit` | small | - | agent | Ask the user, then make atomic commits. |
| `push` | - | - | user | Print the push command. The user runs it. |

## bugfix

| Step | Tier | Skills | Who | Does |
|---|---|---|---|---|
| `check-env` | small | - | agent | Run python3 scripts/check-env.py. Stop and fix .env if it prints anything. |
| `investigate` | mid | superpowers:systematic-debugging, fix-issue, frappe-v13 | agent | Find the cause before any change. Reproduce the bug. |
| `failing-test` | mid | superpowers:test-driven-development | agent | Write a test that fails for the bug. |
| `fix` | mid | frappe-app-dev, frappe-v13, code-style | agent | Make the smallest change that fixes the cause. |
| `run-tests` | small | - | user | Print the run-tests command. The user runs it. A small model reads the output and returns only the failures. |
| `migrate` | - | - | user | Print the bench migrate command when a patch or a doctype changed. The user runs it. |
| `review` | large | frappe-code-review | agent | Review the diff. |
| `commit` | small | - | agent | Ask the user, then make atomic commits. |
| `push` | - | - | user | Print the push command. The user runs it. |

## docs

| Step | Tier | Skills | Who | Does |
|---|---|---|---|---|
| `check-env` | small | - | agent | Run python3 scripts/check-env.py. Stop and fix .env if it prints anything. |
| `gather` | small | - | agent | Find the code and the issues the doc describes. Return file and line references only. |
| `write` | mid | technical-writing | agent | Write the doc for its reader (developer, manager or user). |
| `review` | mid | superpowers:verification-before-completion | agent | Check each statement against the code. |
| `commit` | small | - | agent | Ask the user, then make atomic commits. |
| `push` | - | - | user | Print the push command. The user runs it. |

## upgrade

| Step | Tier | Skills | Who | Does |
|---|---|---|---|---|
| `check-env` | small | - | agent | Run python3 scripts/check-env.py. Stop and fix .env if it prints anything. |
| `plan` | large | superpowers:brainstorming, superpowers:writing-plans, frappe-app-dev | agent | List the breaking changes between the two Frappe versions and the files they touch. |
| `implement` | mid | superpowers:test-driven-development, frappe-app-dev, code-style | agent | Apply the changes one task at a time. Add the lint and skill overlay for the new version. |
| `run-tests` | small | - | user | Print the run-tests command. The user runs it. A small model reads the output and returns only the failures. |
| `migrate` | - | - | user | Print the bench migrate command. The user runs it. |
| `review` | large | frappe-code-review | agent | Review the diff against the plan. |
| `commit` | small | - | agent | Ask the user, then make atomic commits. |
| `push` | - | - | user | Print the push command. The user runs it. |

## backport

| Step | Tier | Skills | Who | Does |
|---|---|---|---|---|
| `check-env` | small | - | agent | Run python3 scripts/check-env.py. Stop and fix .env if it prints anything. |
| `select` | small | - | agent | List the commits to backport and the target branch. |
| `cherry-pick` | mid | resolve-backport-conflicts, frappe-v13 | agent | Cherry-pick each commit. Resolve conflicts for the target version. |
| `run-tests` | small | - | user | Print the run-tests command. The user runs it. A small model reads the output and returns only the failures. |
| `migrate` | - | - | user | Print the bench migrate command when a patch or a doctype changed. The user runs it. |
| `review` | mid | frappe-code-review | agent | Check that the backport matches the original change. |
| `commit` | small | - | agent | Ask the user, then finish the commits. |
| `push` | - | - | user | Print the push command. The user runs it. |
