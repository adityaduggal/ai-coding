---
title: Self-improving ai-coding loop
status: in-progress
created: 2026-12-30
updated: 2026-12-30
---

Epic: #207. Only the owner (adityaduggal) changes this file and the epic. The loop may suggest a change in a comment on the epic.

Items marked **(call)** are the designer's choice, not the owner's words. Check these first.

## Why

Most of the weekly Claude Pro allowance goes unused, and the improvement of ai-coding waits for the owner's time. A loop can use the spare part of the allowance on work that the owner approved.

### Goals

- Approved work in ai-coding moves forward without the owner present.
- The owner always has enough of the limits left for urgent work.
- The owner approves an epic once, not each step.
- All repos get one documentation standard, controlled by ai-coding.

### Non-goals

- Other repos. Each gets its own epic after this one works.
- A GPU server, a cloud server or open-weight models. Decide with the data of phase 1.

### Failures, even if the loop runs

- The owner reaches a limit because of the loop.
- The loop spends money.
- The loop weakens its own rules.
- The loop makes work for itself: many issues or PRs that nobody needs.

## Approaches

| Approach | Trade-off | Result |
|---|---|---|
| Timer and script on the home server | Full control of pacing, and it can reach the home network later. The owner maintains a VM. | **Picked by the owner** |
| GitHub Actions | No server. The Claude login token is in the secrets of a public repo, and there is no access to the home network. | Rejected |
| Claude cloud schedules | Least to build. Daily run cap and weak control of pacing. | Rejected |

## Design

### Overview

A systemd timer starts `scripts/loop.py` every 30 minutes **(call)**. The script makes every decision that code can make. Claude only plans, writes and reviews.

1. Stop if the stop switch is set or another run is active.
2. Find approved work. If there is none, exit. This step uses no tokens.
3. Read the usage. If the pacing rules say no, exit.
4. Take the next open task of the epic. Prepare a clean worktree on the branch of the epic.
5. Run Claude on that one task.
6. Run the checks. If they fail, give Claude the failures, at most 2 times. If they pass, commit, push the branch, and create or update the draft PR.
7. Write one line to the usage log.

**One branch for each epic.** Its tasks go on that branch in order, one or more commits each. Each commit has the trailer `Loop-Task: <number>`. The commits on the branch are the record of what is done, so a crash loses at most one task. The script does not tick the boxes in the epic: `scripts/after-merge.py` lists them for the owner after the merge.

### Approval

- The owner puts the label `approved` on an epic. The script accepts the label only if the GitHub event shows that `adityaduggal` added it and `adityaduggal` wrote the epic.
- Any change of the text or the title after the label cancels the approval, also by `adityaduggal`. An agent in the owner's session uses the owner's login, so GitHub cannot tell them apart.
- An agent never adds the label. The guard rule `owner-approves` denies it and gives the steps for the owner. The owner gets a Telegram message for each accepted epic. What is left: a script or a browser that an agent runs in the owner's session. On the VM this is closed, because the loop has its own identity and its Claude has no shell.
- An approved epic covers its checklist tasks. The loop needs no approval for each task.
- If the loop finds work outside the epic, it writes a suggestion in a comment. It does not start the work.
- One approved epic at a time **(call)**. The lowest issue number goes first.
- Keep an epic to about 5 tasks **(call)**, so that its PR stays small enough to review. An epic the size of #207 is split into smaller approved epics, one for each phase.

### Pacing

The weekly limit sets the pace. The line below is for **total** use, the owner's and the loop's together. When the owner works more, the loop works less.

| Part of the week that has passed | Highest total use at which a task may start |
|---|---|
| 0% | 0% |
| 50% | 25% |
| 90% | 70% |
| 100% | 90% |

Between two rows the line is straight. For example, at 70% of the week the line is at 47.5%.

A task starts only if all of these are true:

- Weekly use, plus the usual cost of a task, is under the line. The usual cost is the median of the last 10 tasks. Before there are 10, use 3% **(call)**.
- 5-hour use is under 70%, or under 85% in the last 30 minutes of the window.
- The owner is not active **(call)**. The script reads the usage after each task and at each check. If 5-hour use grew by more than 1 percentage point between two readings with no loop task between them, the owner is working, and the script skips this check.

One task runs at a time, with a turn limit and a time limit.

The part of the week that has passed comes from `resetsAt` minus 7 days. This is right only if the reset time stays the same during the week. Phase 1 checks that. If it moves, the pacing goes back to the owner before phase 3.

**How the usage is read.** A `claude -p` run with `--output-format stream-json --verbose` prints a `rate_limit_event`. Tested on 2026-12-30 with Claude Code 2.1.358. The fields are `rate_limit_info.unifiedWindows.five_hour` and `.seven_day`, each with `utilization` (0 to 1) and `resetsAt` (Unix seconds). The script gets them from one very small Haiku call (about 660 tokens). If the event or a field is missing, the script does not start a task.

**Money.** The script stops if `isUsingOverage` is true. It refuses to start if `ANTHROPIC_API_KEY` is set. It never turns on usage credits.

### Models

`standards/models.yml` picks the model of each step: Opus for plan and review, Sonnet for code and docs, Haiku for search and usage checks. The loop never uses a model above Opus. The comment in `models.yml` that offers Fable for the large tier changes to "only when the owner asks". When a newer model comes out, the loop suggests the change, and the owner makes it. The first fix is due now: the file has Opus 5.5 and Sonnet 5.5, and the latest are 5.6.

### A lean start

A one-word test run loaded about 36,000 tokens before any work. The target for the loop is under 10,000 **(call)**.

- `--bare` is not possible: it does not read a subscription login.
- The loop runs as its own Linux user with its own Claude settings, no MCP servers and no plugins. The owner's `~/.claude` (rules, hooks, plugins) does not load. This matters: in the test, the owner's session hook changed `model` in `~/.claude/settings.json`.
- The task prompt holds the epic text, the task, and the rules that the task needs.

### Context size

The loop has no long session, so nothing builds up.

- Each task is a new `claude -p` process with an empty context. It ends with the task.
- The memory between tasks is in files: the commits, the epic, the spec and the usage log. The script builds the prompt from them.
- A step that needs only a result, such as the review, is a process of its own.
- If a task passes 50% of the context **(call)**, it is too big. The script stops it, keeps no half work, and suggests on the epic to split the task.

### Rules that stop a run today

The rules stay as they are for the owner's own sessions. The loop does not remove them. The script does these steps in place of the agent, and a check replaces each question.

| Step today | In the loop |
|---|---|
| Ask before an issue | The epic approval covers it |
| Ask before a commit | The script commits. The commit summary goes in the PR |
| The user runs the tests | The script runs them, and CI runs them again |
| The user pushes | The script pushes its own branch only |
| Ask before a PR | One draft PR for each epic |
| The user marks ready and merges | The owner does, except for a low-risk PR (below) |

`rules/gh-workflow.md` gets a short section that says this.

### Safety

- **Claude gets no shell and no web access.** It has only the tools to read, search and edit files, and only inside the worktree. So it cannot read a token or call GitHub. The script runs the tests and gives Claude the result.
- **Claude never holds the GitHub key.** The key belongs to another Linux user than the one that runs Claude. The script does all GitHub writes, from a fixed list: comment, create an issue under the cap, push a loop branch, create or update its PR, and mark ready and merge a low-risk PR. It has no function to add a label or to edit the text of an epic.
- **Separate identity.** The script uses a GitHub App, not the owner's login, so approval by the owner can be proved. The app has no permission to change workflow files, and it is not on the bypass list of the ruleset.
- **Input.** ai-coding is public. The loop reads only the epic text and comments by `adityaduggal`. Text from anyone else never reaches the prompt.
- **Code that Claude wrote** runs on the machine only in a sandbox with no network, no tokens and no home folder. In CI it runs with a read-only GitHub token that is not left on disk, and with no secrets.
- **The machine** holds no production or Home Assistant passwords. On the server it is a VM of its own.
- **Stop switch.** Remove the label `approved`, or create the file `~/.config/aic-loop/stop`. After 3 failed tasks in a row the script creates the file itself and comments on the epic.

### Alerts

Any error stops the run and sends the owner a Telegram message with the reason and the machine. The owner also gets a message each day in the last 3 days before the Claude login ends **(call)**. The same text comes at most once in 24 hours. Telegram and not the Claude app, because the Claude app cannot help when the Claude login has ended. Setup: `docs/developer/loop.md`.

A machine that is off cannot send a message. Phase 3 adds an alert from another machine when no check ran for some hours.

### Auto-merge

**Changed by the owner on 2026-12-30, as a test in ai-coding:** a session with an approved epic pushes, opens and merges with `scripts/approved-pr.py`, also code. The files in `standards/autonomous.json` wait for the owner. The rules are in `docs/developer/loop.md`. The text below stays the design for the unattended loop on the VM.

Off until 5 loop PRs in a row were merged by the owner with no change **(call)**. The owner then turns it on. A PR merges without the owner only if CI is green, a review by Opus in a fresh session found no problem, and **every** changed file is low-risk:

- docs: the `README.md` at the root, `docs/user/` and `docs/admin/`. Not `docs/developer/`, because `AGENTS.md` sends agents there for rules
- tests: new files `tests/test_*.py` only. A change to an existing test, or a `conftest.py`, can weaken other tests

All other files wait for the owner. In practice, auto-merge is for epics that hold only docs or only new tests. An epic with one code change waits.

The script checks this. For every path except `README.md`, `docs/user/`, `docs/admin/` and `tests/`, GitHub checks it too: `CODEOWNERS` with a required owner review. `CODEOWNERS` cannot tell a new test from a changed one, so for `tests/` the script and the Opus review are the only checks.

The owner is the only code owner and cannot review their own PR. For those PRs the owner uses the bypass that the ruleset already gives the admin.

### Few open issues

ai-coding had 56 open issues on 2026-12-30, before #207.

- The loop creates no issue when 40 or more are open, and has at most 5 of its own open **(call)**.
- Tasks are a checklist in the epic, not separate issues.
- Before it creates an issue, the loop searches for a similar one.
- Once a week it comments a list of issues to close or join. The owner closes them. A merged PR closes the issues it names, as today.

### Scorecard

The usage log is a JSON Lines file on the machine, limited to 1000 lines (`rules/logs.md`): date, epic, task, model, tokens, limit use before and after, result. Once a week the script updates one comment on the epic with:

- PRs merged without a change, merged with changes, closed and reverted
- weekly use at reset, split between loop and owner
- weekly use for each merged PR

If the share of PRs merged without a change goes down two weeks in a row, the loop says so and suggests a cause.

### Documentation standard

ai-coding holds the standard, the templates and the check. The other repos get them through the existing sync.

| Level | Reader | Style |
|---|---|---|
| USER | Uses the screens | One task on each page, each click as a step, a picture where it helps. No knowledge assumed |
| ADMIN (power user) | Sets up, gives permissions, fixes problems | Settings, checks, what to do when it fails |
| CODER | Changes the code | How it works and why, setup, tests |

- Folders: `docs/user/`, `docs/admin/` and `docs/developer/` for the CODER level. `docs/developer/` keeps its name, because `AGENTS.md` and the rules link to it. The README is short and links to the three.
- CI fails if code changed (`scripts/` here, the app code in a Frappe app) and no docs changed, unless the PR has the label `no-docs-needed`. The loop gives the reason in the PR, and the owner adds the label.
- This replaces the levels in #69 (developer, manager, user) and the folders in #40. #41 becomes the CI check.
- In this epic only ai-coding gets the new docs. Each other repo moves its docs in its own epic.

### Known risks

- Anthropic's terms assume "ordinary, individual usage" of a Pro plan. One owner who runs their own work appears to be allowed, but no source confirms it for a timer. If Anthropic objects, the loop stops.
- The last 10% of the week is about 17 hours. The 5-hour limits may not allow 20% of the weekly limit in that time. Phase 1 measures this.
- WSL sleeps with the PC, so the usage checks of phase 1, which run on WSL, have gaps.

### Later, each with its own epic

1. Home repos: haos-control, homelab-proxmox and nixos-config. They stay as they are for now.
2. rigpl-erpnext and rohit-common: production goes to v14, then v15, then v16. Each version runs on production for one month before the next step. When production moves up, the older version gets no more changes.
3. Users report issues inside ERPNext, and the AI answers there. User text can hold company data, so it goes to a private repo, and the AI treats it as a report, not as an instruction.
4. Company policies and work instructions (such as HR and dealer policy) with an approval workflow in ERPNext.

### Left to the builder

The layout of the code, names in the log, the sandbox tool, the turn and time limits, and the text of the prompts.

## Tasks

Phase 0, owner setup (the agent prepares the commands, the owner runs them):

- [ ] Create the VM on the home server (Proxmox), and set up Telegram on it. The owner chose on 2026-12-30 to start there and not on WSL: users, keys, login and sandbox belong to one machine, so WSL first means the setup twice
- [ ] Create the GitHub App and the label `approved`
- [ ] Replace the branch protection of `master` with the ruleset, with `CODEOWNERS` and required owner review on the protected paths
- [x] Delete the repo secret `ANTHROPIC_API_KEY`. No workflow uses it, and it allows paid API use. Checked on 2026-12-30: the repo has no secrets
- [ ] Create the Claude token for the loop with `claude setup-token`

Phase 1, usage and pacing. Plan below: "Plan for phase 1".

- [x] 1.1 Current models in `standards/models.yml`
- [x] 1.2 Usage reader
- [x] 1.3 Pacing rules
- [x] 1.4 Command and log
- [x] 1.6 Telegram alerts, login check, and a log that survives damage. Done before 1.5
- [ ] 1.5 One week of baseline data in `docs/developer/token-budget.md` (#112). Check that the weekly reset time does not move

Phase 2, watched runs, on the VM:

- [x] `ci.yml`: read-only token, not left on disk
- [ ] Linux users, loop settings and lean start. Measure the startup tokens. Check that a `claude setup-token` login still gives the usage limits and its end date
- [x] Approval check, with tests for a label or an epic by another person (`scripts/loop-approval.py`), and the guard rule `owner-approves`
- [ ] Task runner, sandbox, commit, push and draft PR
- [x] `open-pr.yml` ignores pushes by the loop, so there is one PR and not two
- [x] "Loop runs" section in `rules/gh-workflow.md`
- [ ] One watched run on a small approved epic

Before the VM, asked by the owner on 2026-12-30:

- [x] `scripts/approved-pr.py` and the flag `autonomous` in `ai-coding.json`
- [ ] A GitHub identity of its own for the agents on the PC of the owner

Phase 3, scheduled runs:

- [ ] Timer on the VM, stop switch, stop after 3 failures
- [ ] Alert when no check ran for some hours, sent from another machine than the loop
- [ ] Issue cap, weekly list of issues to close, scorecard

Phase 4, documentation standard:

- [ ] Standard, templates and CI check
- [ ] ai-coding docs in the three levels

Phase 5, auto-merge:

- [ ] Low-risk check, with tests for each protected path
- [ ] The owner turns it on after 5 clean PRs

## Plan for phase 1

> For agents: use superpowers:subagent-driven-development or superpowers:executing-plans, one task at a time.

**Goal:** a command that reads the Pro limits, logs them, and says if the loop may start a task.

**Architecture:** two modules without side effects in `scripts/lib/` (`usage.py` reads the event, `pacing.py` decides) and one command, `scripts/loop-usage.py`, that calls Claude and writes the log. Nothing in this phase starts work.

**Constraints for every task**

- Python 3.8, standard library only, plus PyYAML through `scripts/lib/workflows.py`. Tests use `unittest`, like the other files in `tests/`.
- No test calls Claude or the network. The tests use a saved event.
- Percent values are 0 to 100. The event gives 0 to 1.
- Do not read `~/.claude/.credentials.json` or call an API that is not documented.
- Tokens by model for #112 come from the existing tool `ccusage`, not from new code.

**Cases that are easy to miss.** Each has a test below: a missing or malformed event, a window whose reset time has passed, a damaged line in the log, `claude` missing or hanging, and `ANTHROPIC_API_KEY` set.

### Task 1.1: Current models

Files: `standards/models.yml`, `tests/test_models.py`, `tests/test_sync_agents.py`.

- [x] In both tests, change the expected ids to `claude-opus-5-6` and `claude-sonnet-5-6`. Haiku stays `claude-haiku-5-5`. Run `python3 -m pytest tests/test_models.py tests/test_sync_agents.py -q`: it fails.
- [x] Change the same two ids in `models.yml`. Replace the Fable comment with `# The loop never uses a model above Opus. Use Fable (claude-fable-5-2) only when the owner asks.` Run again: it passes.
- [x] Commit: `fix: current Opus and Sonnet in models.yml (#207)`

### Task 1.2: Usage reader

Files: create `scripts/lib/usage.py`, `tests/test_usage.py`, `tests/fixtures/rate_limit_event.jsonl`.

Produces:

- `Window(used: float, resets_at: int)` and `Usage(five_hour: Window, seven_day: Window, overage: bool)`, both `NamedTuple`
- `class UsageError(Exception)`
- `parse(lines: Iterable[str]) -> Usage`: uses the last `rate_limit_event`, skips lines that are not JSON, raises `UsageError` if the event, a window or a number is missing

Steps:

- [x] Fixture: three lines, `{"type": "system", "subtype": "init"}`, a line `not json`, and this event:

```json
{"type": "rate_limit_event", "rate_limit_info": {"isUsingOverage": false, "unifiedWindows": {"five_hour": {"utilization": 0.1, "resetsAt": 1798585800}, "seven_day": {"utilization": 0.03, "resetsAt": 1798617600}}}}
```

- [x] Tests: the fixture gives `five_hour.used` 10.0, `five_hour.resets_at` 1798585800, `seven_day.used` 3.0, `seven_day.resets_at` 1798617600 and `overage` False (`assertAlmostEqual` for the percent values). `UsageError` for: no lines, no `seven_day`, `utilization` null, `utilization` "0.1" as text. `isUsingOverage` true gives `overage` True. Run `python3 -m pytest tests/test_usage.py -q`: it fails.
- [x] Write the module. Run again: it passes.
- [x] Commit: `feat: read the Claude limits from the rate limit event (#207)`

### Task 1.3: Pacing rules

Files: create `scripts/lib/pacing.py`, `tests/test_pacing.py`.

Uses `Usage` and `Window` from task 1.2. Produces:

- `WEEK = 604800`, `LINE = ((0.0, 0.0), (0.5, 25.0), (0.9, 70.0), (1.0, 90.0))`
- `week_line(passed: float) -> float`: straight line between the points, `passed` limited to 0 to 1
- `task_cost(records: list) -> float`: median `weekly_cost` of the last 10 records with `kind` `"task"`, at least 1.0. With fewer than 10, 3.0
- `decide(usage: Usage, now: int, records: list) -> Tuple[bool, str]`: may a task start, and the reason

A record is a dict with `at`, `kind` (`"check"` or `"task"`), `five_hour`, `five_hour_resets_at`, `seven_day` and `seven_day_resets_at`. A task record holds the reading after the task, and also `weekly_cost`.

`decide` says no at the first rule that matches, in this order:

| Rule | Reason starts with |
|---|---|
| `overage` is true | `overage` |
| a `resets_at` is not after `now` | `stale` |
| `seven_day.used + task_cost` is above `week_line` | `weekly` |
| `five_hour.used` is 70 or more, or 85 or more when the window ends in 1800 seconds or less | `5-hour` |
| the owner is active | `owner` |

The owner is active when `five_hour.used` is more than 1.0 above the last record. If the last record has another `five_hour_resets_at`, compare with 0. With no records, the owner is not active.

- [x] Tests for `week_line`: 0 gives 0, 0.5 gives 25, 0.7 gives 47.5, 0.9 gives 70, 0.95 gives 80, 1 gives 90, -1 gives 0, 2 gives 90.
- [x] Tests for `task_cost`: 9 task records give 3.0. 10 with cost 0 give 1.0. 10 with cost 4 give 4.0. `check` records do not count.
- [x] Tests for `decide` at half of the week, with no records and `five_hour.used` 10: weekly 22 starts, weekly 23 gives `weekly`. With weekly 0: 5-hour 69 starts, 70 gives `5-hour`, 84 with 1800 seconds left starts, 85 gives `5-hour`. One test for each other row. Owner: a last record at 10 and now 11 starts, now 12 gives `owner`. A new window with 2 used gives `owner`.
- [x] Run `python3 -m pytest tests/test_pacing.py -q`: it fails. Write the module. Run again: it passes.
- [x] Commit: `feat: pacing rules for the loop (#207)`

### Task 1.4: Command and log

Files: create `scripts/loop-usage.py`, `tests/test_loop_usage.py`.

Uses `parse`, `decide` and `workflows.model_for_tier("small", "claude")`. The command:

```sh
claude -p ok --model <small tier> --output-format stream-json --verbose \
  --setting-sources "" --strict-mcp-config --tools "" --disable-slash-commands \
  --system-prompt "Reply with ok." --no-session-persistence
```

Tested on 2026-12-30: about 660 tokens, and no change to `~/.claude/settings.json`. Run it in an empty temp directory, with stdin closed (`subprocess.DEVNULL`) and a time limit of 60 seconds.

- Log: `~/.local/state/aic-loop/usage.jsonl`, or the path in `AIC_LOOP_LOG`. One `check` record for each run, written after the decision. A line that is not JSON is skipped when the log is read.
- Output: one line, for example `start: no (weekly 26% + 3% is above the line 25%) | 5-hour 10%, resets 04:40 | week 26%, resets Wed 13:30`.
- Exit codes: 0 a task may start, 1 it may not, 2 the usage could not be read. On 2, nothing goes in the log.

- [x] Tests run the script with a fake `claude` first in `PATH` (a small shell script that prints the fixture with reset times in the future) and a temp `AIC_LOOP_LOG`: exit 0 and one record with `kind` `check`. A damaged line in the log does not stop it. A fake that prints nothing gives exit 2 and no record. No `claude` in `PATH` gives exit 2. `ANTHROPIC_API_KEY` set gives exit 2, `ANTHROPIC_API_KEY` in stderr, and the fake is not called. For the hang, import the module and patch `subprocess.run` to raise `TimeoutExpired`: exit 2.
- [x] Run `python3 -m pytest tests/test_loop_usage.py -q`: it fails. Write the script. Run again: it passes. Then run `python3 -m pytest tests -q -n auto`: all pass.
- [x] Run `python3 scripts/loop-usage.py` once for real and compare it with `claude.ai/settings/usage`.
- [x] Commit: `feat: loop-usage.py reads, logs and checks the Claude limits (#207)`

### Task 1.5: Baseline

- [ ] The owner runs `loop-usage.py` every 30 minutes for one week with a user cron entry. The agent gives the line. A check costs about 660 tokens.
- [ ] After the week, write in `docs/developer/token-budget.md`: weekly use at reset, the highest weekly use that one 5-hour window gives, and if `seven_day_resets_at` stayed the same during the week.
- [ ] If the reset time moved, stop and ask the owner about the pacing.
- [ ] Commit: `docs: one-week baseline of the Claude limits (#207)`

## Open Questions

None. The items marked **(call)** wait for the owner's review.
