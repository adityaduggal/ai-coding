---
title: Readable Telegram messages and reminders
status: done
created: 2026-12-30
updated: 2026-12-30
---

## Why

The owner got no message when work ended, and plain text lines were hard to read (#224).

## Design

### Cause of the missing message

Not reproduced: the hook input of those stops was not saved. Measured:

- A background session saves a wait normally.
- While a background shell runs, `claude agents` reports `status: busy` and `state: done`.
  The old hook returned early on `background_tasks`, and the old watcher sent nothing
  for `busy`. Both were silent, and neither wrote why.

So an answer with a line that starts with `result:` or `needs input:` is a wait, also
while background work runs. Each silent stop writes one line in
`~/.local/state/aic-loop/wait.log`.

### Messages

`scripts/lib/notify.py` builds each message: emoji and bold headline, one fact on each
line, links to the issue and the pull request, local time. Telegram gets it as HTML.

| Emoji | Kind |
|---|---|
| ✅ | work done |
| ⏳ | waits for your input |
| 🔐 | waits for a permission |
| 👍 | approval accepted |
| 🔀 | merged |
| ⚠️ | stopped or refused |

The `💬 Session:` line has the session name, from the field `name` of
`claude agents --json --all`. It is read when the message is sent, so that a rename shows.
The row is found by job ID first, because `/clear` changes the session ID, then by session ID.
Without a name, or when the command fails, the line has the short ID (#233). A name can
describe the work, and it goes to Telegram.

"Merged" has the same line (#238). `approved-pr.py` names the session that runs it.
`after-merge.py` can run in a new session, so each stop saves the session of the branch in
`~/.local/state/aic-loop/workers/`, for 7 days. Without that file the message has no line.

No message holds code, a command, a question text or an answer text (#215).

### Reminders

- "Work done" at once, when the answer has a `result:` line. A merge by the owner sends
  "Merged" from `after-merge.py`.
- "Work done" also has: total time, time that the AI worked, time since the last message
  of the owner, each agent with its time, and the use of the 5-hour and weekly limits.
  An open question or plan is not work time. A wait for a permission is. `(+N)` is the growth since the first message of the session, of all sessions together.
  Each session makes 2 small Claude calls for this.
- A session that waits gets reminders at 2, 12, 22, 32, 42, 52 and 62 minutes. The last one
  says so. It waits for: a question, a permission, a plan, or an answer with `needs input:`,
  `failed:` or no `result:` line.
- Finished work gets no reminder (#245): an answer with a `result:` line and no `needs input:`
  or `failed:` line, also when it ends with an optional question.
- None from 22:00 to 08:00 local time.
- The watcher keeps the code that it loaded. When `wait-alert.py` or a file of `lib/`
  changes, it starts a new watcher before the next message (#238).
- One watcher process for all sessions. A reminder lists all sessions that wait. A newer
  session takes the times of an older one, so that they share one message.
- A message of the owner (`UserPromptSubmit`) ends the wait. A task notification does not.

## Tasks

- [x] Cause, fix and log
- [x] Message format in all scripts
- [x] "Work done", reminders, samples, tests

## Open Questions

- The cause is a likely one, not a proven one. `wait.log` shows the next case.
