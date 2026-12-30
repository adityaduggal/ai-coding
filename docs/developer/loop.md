# The self-improving loop

Design and rules: [`docs/specs/self-improving-loop.md`](../specs/self-improving-loop.md) (epic #207)
and [`docs/specs/approved-issues.md`](../specs/approved-issues.md) (#215).

You start the first session for an approved issue. From there the work can run to the closed
issue without you, see "Merge without the owner" and "The next session".

## Check the limits

```sh
python3 scripts/loop-usage.py
```

It prints one line: may a task start, why, and the 5-hour and weekly use. Exit
codes: 0 yes, 1 no, 2 error. Each run adds a line to
`~/.local/state/aic-loop/usage.jsonl`. A damaged line in that file is skipped.
The file keeps the last 1000 lines ([`rules/logs.md`](../../rules/logs.md)).

## Approve an issue

Only you approve, on the GitHub website. Agents are blocked from it.

1. Open the issue and read the text. The approval accepts each recommendation in it, and the work goes on without more questions. An epic also covers the issues of its checklist, `- [ ] #12 ...`.
2. On the right side, open **Labels** and choose `approved`.
3. Check it:

   ```sh
   python3 scripts/loop-approval.py
   ```

It prints the issue that goes first, the lowest number, or why an issue is refused.
Exit codes: 0 approved, 1 none, 2 error.

- **The line `Owner files:`** lets the work change files that normally wait for you, for this issue only: `Owner files: rules/logs.md, AGENTS.md`. Read it with care. Only exact paths count, on one line that starts with these words. The files of `always_wait` in [`standards/autonomous.json`](../../standards/autonomous.json) wait for you in every case: they decide what an agent may do, or such a script imports them. The Telegram message about the approval names the files.
- **A change of the text or the title cancels the approval**, also your own. Remove the label and add it again.
- **To stop the work**, remove the label.
- You get a Telegram message for each accepted issue. If you did not approve it, remove the label.

GitHub cannot tell you from an agent that uses your login. The guard denies:

- the label in `gh`, `curl`, `wget`, `http` and inline `python` or `node` code
- a rename of another label to `approved`, a `gh alias` for issues or the API
- reading the GitHub token: `gh auth token`, `gh/hosts.yml`, `git credential fill`
- the label in a GitHub MCP tool, and a GitHub page in a browser tool

It cannot see inside a script file or a heredoc that an agent runs, or a click through
desktop control. The message is the second check. On the VM the loop
has its own GitHub identity, and its Claude has no shell, so it cannot approve.

## Merge without the owner

A test, only in ai-coding. `scripts/approved-pr.py` pushes, opens and merges the pull
request of an approved issue. Use the copy in the main checkout, so that the merged
rules decide and not those of the branch:

```sh
python3 ~/ai-coding/scripts/approved-pr.py open --body-file body.md
python3 ~/ai-coding/scripts/approved-pr.py merge 212 --check   # only says if it may
python3 ~/ai-coding/scripts/approved-pr.py merge 212
```

It merges only when all of these are true:

- `ai-coding.json` on `master` has `"autonomous": true`
- an approved issue covers each issue of the pull request: itself, or for an epic the issues of its checklist. Issues that you approved one by one can share a pull request, and their `Owner files:` lines count together. `python3 scripts/approved-join.py` lists what can still join
- CI is green on the exact commit that it merges
- no changed file is in `standards/autonomous.json` or at the root of the repo. Those files hold the rules or run in every repo at session start, so you merge them, unless the approved issue names them in `Owner files:`

The Claude limits do not stop a merge, because a merge uses almost none. They stop only
the start of the next session.

Exit codes: 0 done, 1 refused with the reason, 2 error. After a merge it comments on
the issues, and you get a Telegram message. It ticks no box, because an edit cancels your
approval. Then it cleans up on this machine:

- the worktree of that pull request, only when `worktree-check.py` says "safe to remove" and it holds no ignored file such as `.env`. A `.claude/settings.local.json` with only the keys `enabledPlugins` and `skillOverrides` does not count. So the agent leaves the worktree first
- the local branch, only when it is at the commit that was merged
- `master` in the main checkout, only with a fast-forward

It touches no other branch. What is not safe stays, and you get a message.

## When you merge

A pull request that waits for you sends one Telegram message with its link. Merge it on
GitHub, also from a phone. The cleanup above then runs on this machine when an agent runs
`after-merge.py <pr>`, or else at the next session start. A step that is not safe is skipped
and named. The session start does not report a branch that has commits after the merge.

## The next session

While the approved issue is open, the merge starts the next session with an empty context:
`claude --bg` in the main checkout, in auto mode, on the model of the agent `builder` (Sonnet). An agent with a full context does the same:

```sh
python3 ~/ai-coding/scripts/loop-next.py 215
```

It refuses, and you get a message with the reason, when:

- the issue is not approved, or the Claude limits have no room
- another session that it started still runs or waits for you
- 5 sessions ran for this approval, or the last 2 ended without a merge. Approve the issue again to start the count again
- something of the last merge is not cleaned up

Watch the sessions with `claude agents`, or one with `claude attach <id>`.

## Stop it

- One issue: remove the label `approved`.
- No new sessions on this machine: `touch ~/.config/aic-loop/stop`. Remove the file to go on.
- Everything: remove `"autonomous": true` on `master`.
- A session that runs now: `claude stop <id>`.

**Known gap in the test:** agents use your GitHub login, so a script that an agent runs
could add the label. A GitHub identity of its own for the agents closes this.

## Telegram alerts

You get a message:

- when an answer has a `result:` line ("Work done", at once, with times, agents and the use of the Claude limits), and when you merged a pull request and the agent ran `after-merge.py`
- while a session waits for you: after 2 minutes, then every 10 minutes, the last after 62 minutes. No reminder from 22:00 to 08:00. One reminder lists all sessions that wait
- when you approve an issue, when a pull request was merged without you, or the next session does not start
- when a check fails for any reason, and each day in the last 3 days before the Claude login ends. The same text comes at most once in 24 hours

Any message that you send in the session stops its reminders. A reply on Telegram does
nothing, because no program reads it.

A message has an emoji headline, the repo, links to the issue and the pull request, and
the local time. It never has the question, code or a command, because Telegram is another
company. Answer in the session: `claude attach <id>`.

One sample of each kind: `python3 scripts/wait-alert.py --samples`. When a message did
not come, read `~/.local/state/aic-loop/wait.log`.

Set it up once on each machine. Until then `scripts/after-merge.py` reminds you after every merge.

1. In Telegram, open `@BotFather`, send `/newbot`, and follow the steps. It gives you a token.
2. In your own terminal, run this. Never paste the token in a chat with an agent:

   ```sh
   python3 ~/ai-coding/scripts/setup-telegram.py
   ```

It asks for the token without showing it, finds your chat id, sends a test message and
writes `~/.config/aic-loop/telegram.env`. Test it again at any time:
`python3 scripts/loop-usage.py --test-alert`

The script cannot send a message when the machine is off or has no internet.

## Renew the Claude login

```sh
claude auth status --json   # loginExpiresAt
claude auth login
```

The login needs your approval in a browser, so it cannot renew itself.
