---
title: Approved issues run to closed without the owner
status: in-progress
created: 2026-12-30
updated: 2026-12-30
---

Issue: #215. It extends [`self-improving-loop.md`](self-improving-loop.md) and epic #207.

## Why

In 14 days work waited 45 hours for the owner, 82% of the total time (table in
[`token-budget.md`](../developer/token-budget.md)). About 20 of those hours needed no
decision: run a command, commit or push, merge. #109 was approved and still stopped,
because only an epic could be approved and nearly all files waited for the owner.

## Design

### Alert when a session waits

`scripts/wait-alert.py` is a hook for `PermissionRequest` and `Stop`. Measured on
2026-12-30 with Claude Code 2.1.358, in background sessions:

| Wait | Event | Tool name |
|---|---|---|
| Permission | `PermissionRequest` | the tool |
| Question | `PermissionRequest`, also in auto mode | `AskUserQuestion` |
| Plan | `PermissionRequest` | `ExitPlanMode` |
| End of an answer | `Stop` | - |

`Notification` fires too, but it does not say which kind of wait it is.

Since #224 the reminders, the messages and the rule for background tasks are in
[`telegram-messages.md`](telegram-messages.md).

### Telegram setup

`scripts/setup-telegram.py` asks for the token without showing it, waits for a message
to the bot, takes the chat id from it, sends a test message and then writes the file with
mode 600. It needs a terminal, so an agent cannot run it.

### Approval

- `approved` works on every issue that the owner wrote. An issue covers itself. Only an
  issue with `type:epic` also covers the issues of its checklist.
- The line `Owner files: <paths>` in the approved text lets the pull request change those
  files. Only exact paths count. An entry with a wildcard or a folder counts for nothing. A line in an HTML comment or a code block does not count, because the owner does not see it as a rule. The Telegram message about the approval names the files.
- `always_wait` in `standards/autonomous.json` always waits for the owner, also when the
  line names the file. It holds the files that decide what an agent may do, and everything that
  those scripts import.

### After a merge

`scripts/approved-pr.py merge` then:

1. Removes the worktree of that branch, only when `worktree-check.py` finds no problem
   and it holds no ignored file except caches and `.claude/`.
   A `.claude/settings.local.json` with another key than `enabledPlugins` and `skillOverrides` keeps the worktree.
2. Deletes that local branch, only when it is at the merged commit.
3. Updates `master` in the main checkout with a fast-forward, only when that checkout is on
   `master`.
4. Starts the next session with `scripts/loop-next.py` when the issue is still open.

A step that is not safe is skipped and named. It does not change the result of the merge.

### Next session

`scripts/loop-next.py <issue>` starts `claude --bg` in the main checkout. It refuses, and
tells the owner why, when:

- the issue is not approved, or `loop-usage.py` says no
- the file `~/.config/aic-loop/stop` exists
- another session that it started still runs or waits
- something of the last merge is not cleaned up, because an old branch blocks a new one
- it started 5 sessions for this approval
- the last 2 sessions ended without a merge

A new approval of the issue starts the count again. The session runs in auto mode: the
default mode of the owner is plan mode, which would stop at the first plan.

### Wait report

`scripts/wait-report.py` reads the transcripts and adds up wait and work by step, repo
or week. The step comes from a text search in the last answer, so it is an estimate.

## Tasks

- [x] 1. `wait-report.py` and the baseline
- [x] 2. `approval.py` accepts an issue without `type:epic`
- [x] 3. `Owner files:` and the list that always waits
- [x] 4. Cleanup after the merge of `approved-pr.py`
- [x] 5. `loop-next.py`
- [x] 6. `wait-alert.py`, and local time in alerts
- [x] 7. `setup-telegram.py`
- [x] 8. Rules and docs
- [ ] 9. Trial on a small approved issue, after the owner merged this work

## Open Questions

None.

## Approval by Telegram (#220, design only)

Not built. It waits for a machine where no agent session runs, such as the Home Assistant
server or a small VM. Until then there is no Telegram approval.

1. The listener runs on that machine as its own service, with its own bot and its own GitHub
   token that can only write issue labels. No agent session can start, stop or change it.
2. It reads messages only from the chat id of the owner. It ignores every other chat and
   every forwarded message.
3. The owner sends `approve <issue>`. The bot answers with the issue number, the title and a
   one-time code. The code ends after 5 minutes and after one use.
4. The owner sends the code back. Only then the listener adds the label, and writes a comment
   on the issue: `Approved by Telegram`.
5. The approval message says `Added on: Telegram` when that comment is there.

Open before the build: `loop-approval.py` accepts the label only from the owner's login, so
the listener's token must belong to the owner.
