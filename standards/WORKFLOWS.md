# Workflows

Generated from `workflows.yml` by `scripts/render-workflows.py`. Do not edit.
Model tiers map to models in `models.yml`. Run a step in an agent of its tier
(small `chores`, `digest`, `Explore`, `patcher`, `writer`; mid `builder`; large
`thinker`, `reviewer`; data in `agents.yml`). Step 1 is always the env check
(`rules/env-check.md`). The agent asks before each commit. Steps marked
`user` are run by the user. A `scripts/` path below is relative to the
ai-coding root. In another repo, run `python3 <ai-coding root>/scripts/<name>`.

## feature

| Step | Tier | Skills | Who | Does |
|---|---|---|---|---|
| `check-env` | small | - | agent | Run python3 scripts/check-env.py. Stop and fix .env if it prints anything. |
| `issue` | mid | - | agent | Make a gh issue first (gh issue create, after the user agrees). Branch as <type>/<issue#>-<slug> (rules/gh-workflow.md). |
| `plan` | large | superpowers:brainstorming, superpowers:writing-plans, frappe-app-dev, frappe-app-rules | agent | Write the spec and its task list in docs/specs/. |
| `implement` | mid | superpowers:subagent-driven-development, superpowers:test-driven-development, frappe-app-dev, frappe-app-rules, code-style | agent | Use one fresh subagent for each task. Write the failing test, then the code. Ask before each commit (rules/token-savings.md). |
| `run-tests` | small | - | user | Print the run-tests command. The user runs it. A small model reads the output and returns only the failures. |
| `migrate` | - | - | user | Print the bench migrate command when a patch or a doctype changed. The user runs it. |
| `review` | large | frappe-code-review | agent | Review the diff against the spec. |
| `docs` | small | technical-writing | agent | Update the docs the change affects (doc-impact checkbox). |
| `commit` | small | - | agent | Run scripts/commit-summary.py. Tell the user which files changed or were added, and why. After they agree, make atomic commits. If a file you touched was not formatted, commit `style: format <file>` first. |
| `local-test` | - | - | user | In an app repo, the agent puts the output of finish-commands.py --test <branch> in its job report. The user runs the commands. |
| `push` | - | - | user | Print the push command. The user runs it. |
| `pr` | small | - | agent | Run python3 scripts/pr-preview.py and show the user what the PR holds. Ask the user - include anything else in this PR, or go ahead? If a draft PR is open, do not decide - ask the user to add to it or create a new PR. Then open it with gh pr create --draft (or check the draft that open-pr opened). Title in commit format, linked issue, test evidence, doc-impact box. The agent never marks it ready. |
| `merge` | - | - | user | After the tests pass (CI green, and the user's run-tests for a code change), the user marks the PR ready and merges it (gh pr ready N && gh pr merge N --squash, plus --auto when the repo allows it). The agent never marks ready and never merges. |
| `after-merge` | small | - | agent | Run python3 scripts/after-merge.py <pr>. Comment on each linked issue, tick the finished tasks, close an issue when its tasks are done, and update the epic. Then stop. Ask the user to run /clear, and start nothing new until they do or say `continue without clear`. |
| `cleanup` | - | - | user | Delete the merged branches, local and remote - only branches whose PR is merged, never one with work in progress. GitHub deletes the remote branch on merge. The user ends the session, then runs gh poi, which also removes clean, unlocked worktrees. Without gh poi, the user runs the commands of branch-check.py. |

## bugfix

| Step | Tier | Skills | Who | Does |
|---|---|---|---|---|
| `check-env` | small | - | agent | Run python3 scripts/check-env.py. Stop and fix .env if it prints anything. |
| `issue` | mid | - | agent | Make a gh issue first (gh issue create, after the user agrees). Branch as <type>/<issue#>-<slug> (rules/gh-workflow.md). |
| `investigate` | mid | superpowers:systematic-debugging, fix-issue, frappe-app-rules | agent | Find the cause before any change. Reproduce the bug. |
| `failing-test` | mid | superpowers:test-driven-development | agent | Write a test that fails for the bug. |
| `fix` | mid | frappe-app-dev, frappe-app-rules, code-style | agent | Make the smallest change that fixes the cause. |
| `run-tests` | small | - | user | Print the run-tests command. The user runs it. A small model reads the output and returns only the failures. |
| `migrate` | - | - | user | Print the bench migrate command when a patch or a doctype changed. The user runs it. |
| `review` | large | frappe-code-review | agent | Review the diff. |
| `commit` | small | - | agent | Run scripts/commit-summary.py. Tell the user which files changed or were added, and why. After they agree, make atomic commits. If a file you touched was not formatted, commit `style: format <file>` first. |
| `local-test` | - | - | user | In an app repo, the agent puts the output of finish-commands.py --test <branch> in its job report. The user runs the commands. |
| `push` | - | - | user | Print the push command. The user runs it. |
| `pr` | small | - | agent | Run python3 scripts/pr-preview.py and show the user what the PR holds. Ask the user - include anything else in this PR, or go ahead? If a draft PR is open, do not decide - ask the user to add to it or create a new PR. Then open it with gh pr create --draft (or check the draft that open-pr opened). Title in commit format, linked issue, test evidence, doc-impact box. The agent never marks it ready. |
| `merge` | - | - | user | After the tests pass (CI green, and the user's run-tests for a code change), the user marks the PR ready and merges it (gh pr ready N && gh pr merge N --squash, plus --auto when the repo allows it). The agent never marks ready and never merges. |
| `after-merge` | small | - | agent | Run python3 scripts/after-merge.py <pr>. Comment on each linked issue, tick the finished tasks, close an issue when its tasks are done, and update the epic. Then stop. Ask the user to run /clear, and start nothing new until they do or say `continue without clear`. |
| `cleanup` | - | - | user | Delete the merged branches, local and remote - only branches whose PR is merged, never one with work in progress. GitHub deletes the remote branch on merge. The user ends the session, then runs gh poi, which also removes clean, unlocked worktrees. Without gh poi, the user runs the commands of branch-check.py. |

## docs

| Step | Tier | Skills | Who | Does |
|---|---|---|---|---|
| `check-env` | small | - | agent | Run python3 scripts/check-env.py. Stop and fix .env if it prints anything. |
| `issue` | mid | - | agent | Make a gh issue first (gh issue create, after the user agrees). Branch as <type>/<issue#>-<slug> (rules/gh-workflow.md). |
| `gather` | small | - | agent | Find the code and the issues the doc describes. Return file and line references only. |
| `write` | mid | technical-writing | agent | Write the doc for its reader (developer, manager or user). |
| `review` | mid | superpowers:verification-before-completion | agent | Check each statement against the code. |
| `commit` | small | - | agent | Run scripts/commit-summary.py. Tell the user which files changed or were added, and why. After they agree, make atomic commits. If a file you touched was not formatted, commit `style: format <file>` first. |
| `push` | - | - | user | Print the push command. The user runs it. |
| `pr` | small | - | agent | Run python3 scripts/pr-preview.py and show the user what the PR holds. Ask the user - include anything else in this PR, or go ahead? If a draft PR is open, do not decide - ask the user to add to it or create a new PR. Then open it with gh pr create --draft (or check the draft that open-pr opened). Title in commit format, linked issue, test evidence, doc-impact box. The agent never marks it ready. |
| `merge` | - | - | user | After the tests pass (CI green, and the user's run-tests for a code change), the user marks the PR ready and merges it (gh pr ready N && gh pr merge N --squash, plus --auto when the repo allows it). The agent never marks ready and never merges. |
| `after-merge` | small | - | agent | Run python3 scripts/after-merge.py <pr>. Comment on each linked issue, tick the finished tasks, close an issue when its tasks are done, and update the epic. Then stop. Ask the user to run /clear, and start nothing new until they do or say `continue without clear`. |
| `cleanup` | - | - | user | Delete the merged branches, local and remote - only branches whose PR is merged, never one with work in progress. GitHub deletes the remote branch on merge. The user ends the session, then runs gh poi, which also removes clean, unlocked worktrees. Without gh poi, the user runs the commands of branch-check.py. |

## upgrade

| Step | Tier | Skills | Who | Does |
|---|---|---|---|---|
| `check-env` | small | - | agent | Run python3 scripts/check-env.py. Stop and fix .env if it prints anything. |
| `issue` | mid | - | agent | Make a gh issue first (gh issue create, after the user agrees). Branch as <type>/<issue#>-<slug> (rules/gh-workflow.md). |
| `plan` | large | superpowers:brainstorming, superpowers:writing-plans, frappe-app-dev | agent | List the breaking changes between the two Frappe versions and the files they touch. |
| `implement` | mid | superpowers:subagent-driven-development, superpowers:test-driven-development, frappe-app-dev, code-style | agent | Use one fresh subagent for each task. Apply the changes and add the lint and skill overlay for the new version. Ask before each commit (rules/token-savings.md). |
| `run-tests` | small | - | user | Print the run-tests command. The user runs it. A small model reads the output and returns only the failures. |
| `migrate` | - | - | user | Print the bench migrate command. The user runs it. |
| `review` | large | frappe-code-review | agent | Review the diff against the plan. |
| `commit` | small | - | agent | Run scripts/commit-summary.py. Tell the user which files changed or were added, and why. After they agree, make atomic commits. If a file you touched was not formatted, commit `style: format <file>` first. |
| `local-test` | - | - | user | In an app repo, the agent puts the output of finish-commands.py --test <branch> in its job report. The user runs the commands. |
| `push` | - | - | user | Print the push command. The user runs it. |
| `pr` | small | - | agent | Run python3 scripts/pr-preview.py and show the user what the PR holds. Ask the user - include anything else in this PR, or go ahead? If a draft PR is open, do not decide - ask the user to add to it or create a new PR. Then open it with gh pr create --draft (or check the draft that open-pr opened). Title in commit format, linked issue, test evidence, doc-impact box. The agent never marks it ready. |
| `merge` | - | - | user | After the tests pass (CI green, and the user's run-tests for a code change), the user marks the PR ready and merges it (gh pr ready N && gh pr merge N --squash, plus --auto when the repo allows it). The agent never marks ready and never merges. |
| `after-merge` | small | - | agent | Run python3 scripts/after-merge.py <pr>. Comment on each linked issue, tick the finished tasks, close an issue when its tasks are done, and update the epic. Then stop. Ask the user to run /clear, and start nothing new until they do or say `continue without clear`. |
| `cleanup` | - | - | user | Delete the merged branches, local and remote - only branches whose PR is merged, never one with work in progress. GitHub deletes the remote branch on merge. The user ends the session, then runs gh poi, which also removes clean, unlocked worktrees. Without gh poi, the user runs the commands of branch-check.py. |

## backport

| Step | Tier | Skills | Who | Does |
|---|---|---|---|---|
| `check-env` | small | - | agent | Run python3 scripts/check-env.py. Stop and fix .env if it prints anything. |
| `issue` | mid | - | agent | Make a gh issue first (gh issue create, after the user agrees). Branch as <type>/<issue#>-<slug> (rules/gh-workflow.md). |
| `select` | small | - | agent | List the commits to backport and the target branch. |
| `cherry-pick` | mid | frappe-app-rules | agent | Cherry-pick each commit. Resolve conflicts for the target version. |
| `run-tests` | small | - | user | Print the run-tests command. The user runs it. A small model reads the output and returns only the failures. |
| `migrate` | - | - | user | Print the bench migrate command when a patch or a doctype changed. The user runs it. |
| `review` | mid | frappe-code-review | agent | Check that the backport matches the original change. |
| `commit` | small | - | agent | Run scripts/commit-summary.py. Tell the user which files changed or were added, and why. After they agree, finish the commits. If a file you touched was not formatted, commit `style: format <file>` first. |
| `local-test` | - | - | user | In an app repo, the agent puts the output of finish-commands.py --test <branch> in its job report. The user runs the commands. |
| `push` | - | - | user | Print the push command. The user runs it. |
| `pr` | small | - | agent | Run python3 scripts/pr-preview.py and show the user what the PR holds. Ask the user - include anything else in this PR, or go ahead? If a draft PR is open, do not decide - ask the user to add to it or create a new PR. Then open it with gh pr create --draft (or check the draft that open-pr opened). Title in commit format, linked issue, test evidence, doc-impact box. The agent never marks it ready. |
| `merge` | - | - | user | After the tests pass (CI green, and the user's run-tests for a code change), the user marks the PR ready and merges it (gh pr ready N && gh pr merge N --squash, plus --auto when the repo allows it). The agent never marks ready and never merges. |
| `after-merge` | small | - | agent | Run python3 scripts/after-merge.py <pr>. Comment on each linked issue, tick the finished tasks, close an issue when its tasks are done, and update the epic. Then stop. Ask the user to run /clear, and start nothing new until they do or say `continue without clear`. |
| `cleanup` | - | - | user | Delete the merged branches, local and remote - only branches whose PR is merged, never one with work in progress. GitHub deletes the remote branch on merge. The user ends the session, then runs gh poi, which also removes clean, unlocked worktrees. Without gh poi, the user runs the commands of branch-check.py. |

## ha-change

| Step | Tier | Skills | Who | Does |
|---|---|---|---|---|
| `check-env` | small | - | agent | Run python3 scripts/check-env.py. Stop and fix .env if it prints anything. |
| `issue` | mid | - | agent | Make a gh issue first (gh issue create, after the user agrees). Branch as <type>/<issue#>-<slug> (rules/gh-workflow.md). |
| `read-state` | small | - | agent | Read the current Home Assistant state the change touches (entities, automations, config). Read only. Change nothing. |
| `propose` | large | - | agent | Write the change as a YAML diff against the state you read. Say what it changes and what it can break. Do not apply it. |
| `approve` | - | - | user | The user reviews the YAML diff and says go or asks for changes. |
| `apply` | - | - | user | Print the apply command or the steps. The user applies the change to Home Assistant. The agent never applies it. |
| `verify` | mid | - | agent | Read the state again and check it matches the diff. Report any difference to the user. |
| `commit` | small | - | agent | Run scripts/commit-summary.py. Tell the user which files changed or were added, and why. After they agree, make atomic commits. If a file you touched was not formatted, commit `style: format <file>` first. |
| `push` | - | - | user | Print the push command. The user runs it. |
| `pr` | small | - | agent | Run python3 scripts/pr-preview.py and show the user what the PR holds. Ask the user - include anything else in this PR, or go ahead? If a draft PR is open, do not decide - ask the user to add to it or create a new PR. Then open it with gh pr create --draft (or check the draft that open-pr opened). Title in commit format, linked issue, test evidence, doc-impact box. The agent never marks it ready. |
| `merge` | - | - | user | After the tests pass (CI green, and the user's run-tests for a code change), the user marks the PR ready and merges it (gh pr ready N && gh pr merge N --squash, plus --auto when the repo allows it). The agent never marks ready and never merges. |
| `after-merge` | small | - | agent | Run python3 scripts/after-merge.py <pr>. Comment on each linked issue, tick the finished tasks, close an issue when its tasks are done, and update the epic. Then stop. Ask the user to run /clear, and start nothing new until they do or say `continue without clear`. |
| `cleanup` | - | - | user | Delete the merged branches, local and remote - only branches whose PR is merged, never one with work in progress. GitHub deletes the remote branch on merge. The user ends the session, then runs gh poi, which also removes clean, unlocked worktrees. Without gh poi, the user runs the commands of branch-check.py. |

## ha-suggest

| Step | Tier | Skills | Who | Does |
|---|---|---|---|---|
| `check-env` | small | - | agent | Run python3 scripts/check-env.py. Stop and fix .env if it prints anything. |
| `issue` | mid | - | agent | Make a gh issue first (gh issue create, after the user agrees). Branch as <type>/<issue#>-<slug> (rules/gh-workflow.md). |
| `inventory` | small | home-assistant-best-practices | agent | List what the house has at tier T0 only (rules/home-assistant.md). Entities by area and domain, the automations and scripts that exist, and the sensors and devices that no automation uses. Read only. Change nothing. |
| `suggest` | large | ha-suggest, home-assistant-best-practices | agent | Write a ranked list of automation suggestions from the inventory. For each one give the gain, the entities it uses, the tier of its writes and what it can break. Drop a suggestion that repeats an existing automation or needs a critical domain without a stated reason. |
| `approve` | - | - | user | The user picks which suggestions to build, and drops the rest. |
| `change` | mid | home-assistant-best-practices | agent | For each picked suggestion run the ha-change steps, from read-state to verify, on this issue and branch. Stop at the first diff the user does not approve. |
| `commit` | small | - | agent | Run scripts/commit-summary.py. Tell the user which files changed or were added, and why. After they agree, make atomic commits. If a file you touched was not formatted, commit `style: format <file>` first. |
| `push` | - | - | user | Print the push command. The user runs it. |
| `pr` | small | - | agent | Run python3 scripts/pr-preview.py and show the user what the PR holds. Ask the user - include anything else in this PR, or go ahead? If a draft PR is open, do not decide - ask the user to add to it or create a new PR. Then open it with gh pr create --draft (or check the draft that open-pr opened). Title in commit format, linked issue, test evidence, doc-impact box. The agent never marks it ready. |
| `merge` | - | - | user | After the tests pass (CI green, and the user's run-tests for a code change), the user marks the PR ready and merges it (gh pr ready N && gh pr merge N --squash, plus --auto when the repo allows it). The agent never marks ready and never merges. |
| `after-merge` | small | - | agent | Run python3 scripts/after-merge.py <pr>. Comment on each linked issue, tick the finished tasks, close an issue when its tasks are done, and update the epic. Then stop. Ask the user to run /clear, and start nothing new until they do or say `continue without clear`. |
| `cleanup` | - | - | user | Delete the merged branches, local and remote - only branches whose PR is merged, never one with work in progress. GitHub deletes the remote branch on merge. The user ends the session, then runs gh poi, which also removes clean, unlocked worktrees. Without gh poi, the user runs the commands of branch-check.py. |

## ha-restore

| Step | Tier | Skills | Who | Does |
|---|---|---|---|---|
| `check-env` | small | - | agent | Run python3 scripts/check-env.py. Stop and fix .env if it prints anything. |
| `issue` | mid | - | agent | Make a gh issue first (gh issue create, after the user agrees). Branch as <type>/<issue#>-<slug> (rules/gh-workflow.md). |
| `backup-state` | small | home-assistant-best-practices | agent | Read the backup list at tier T0. Report the newest backup, its age, its size, whether it is encrypted and where each copy is kept. Name the entities and add-ons that a restore must bring back. Read only. Change nothing. |
| `plan` | large | home-assistant-best-practices | agent | Write the drill plan. Restore into a spare Home Assistant instance, never into the live one. Give the backup to use, the steps, what to compare afterwards (integrations, entities, automations, add-ons, helpers) and the time limit. Say what the live server stays free of. |
| `approve` | - | - | user | The user reviews the plan and says go or asks for changes. |
| `apply` | - | - | user | Print the restore steps for the spare instance. The user restores the backup there. The agent never restores a backup and never touches the live server. |
| `verify` | mid | - | agent | Read the spare instance at tier T0 and compare it with the plan. List each entity, automation, helper, integration and add-on that is missing or different. Report the time the restore took. |
| `report` | small | - | agent | Write the result to docs (date, backup used, time taken, gaps, fixes to make). Open a gh issue for each gap, after the user agrees. |
| `commit` | small | - | agent | Run scripts/commit-summary.py. Tell the user which files changed or were added, and why. After they agree, make atomic commits. If a file you touched was not formatted, commit `style: format <file>` first. |
| `push` | - | - | user | Print the push command. The user runs it. |
| `pr` | small | - | agent | Run python3 scripts/pr-preview.py and show the user what the PR holds. Ask the user - include anything else in this PR, or go ahead? If a draft PR is open, do not decide - ask the user to add to it or create a new PR. Then open it with gh pr create --draft (or check the draft that open-pr opened). Title in commit format, linked issue, test evidence, doc-impact box. The agent never marks it ready. |
| `merge` | - | - | user | After the tests pass (CI green, and the user's run-tests for a code change), the user marks the PR ready and merges it (gh pr ready N && gh pr merge N --squash, plus --auto when the repo allows it). The agent never marks ready and never merges. |
| `after-merge` | small | - | agent | Run python3 scripts/after-merge.py <pr>. Comment on each linked issue, tick the finished tasks, close an issue when its tasks are done, and update the epic. Then stop. Ask the user to run /clear, and start nothing new until they do or say `continue without clear`. |
| `cleanup` | - | - | user | Delete the merged branches, local and remote - only branches whose PR is merged, never one with work in progress. GitHub deletes the remote branch on merge. The user ends the session, then runs gh poi, which also removes clean, unlocked worktrees. Without gh poi, the user runs the commands of branch-check.py. |
