# The self-improving loop

Design and rules: [`docs/specs/self-improving-loop.md`](../specs/self-improving-loop.md). Epic: #207.

Nothing starts work by itself yet. A session can work on an approved epic without you, see "Merge without the owner".

## Check the limits

```sh
python3 scripts/loop-usage.py
```

It prints one line: may a task start, why, and the 5-hour and weekly use. Exit
codes: 0 yes, 1 no, 2 error. Each run adds a line to
`~/.local/state/aic-loop/usage.jsonl`. A damaged line in that file is skipped.
The file keeps the last 1000 lines ([`rules/logs.md`](../../rules/logs.md)).

## Approve an epic

Only you approve, on the GitHub website. Agents are blocked from it.

1. Open the epic and read the text. The loop works on its checklist without more questions.
2. On the right side, open **Labels** and choose `approved`.
3. Check it:

   ```sh
   python3 scripts/loop-approval.py
   ```

It prints the epic that goes first, the lowest number, or why an epic is refused.
Exit codes: 0 approved, 1 none, 2 error.

- **A change of the text or the title cancels the approval**, also your own. Remove the label and add it again.
- **To stop the work**, remove the label.
- You get a Telegram message for each accepted epic. If you did not approve it, remove the label.

GitHub cannot tell you from an agent that uses your login. The guard denies the
label in `gh` and `curl` commands, but it cannot see inside a script that an agent
runs, or a click in a browser. The message is the second check. On the VM the loop
has its own GitHub identity, and its Claude has no shell, so it cannot approve.

## Merge without the owner

A test, only in ai-coding. `scripts/approved-pr.py` pushes, opens and merges the pull
request of an approved epic. Use the copy in the main checkout, so that the merged
rules decide and not those of the branch:

```sh
python3 ~/ai-coding/scripts/approved-pr.py open --body-file body.md
python3 ~/ai-coding/scripts/approved-pr.py merge 212 --check   # only says if it may
python3 ~/ai-coding/scripts/approved-pr.py merge 212
```

It merges only when all of these are true:

- `ai-coding.json` on `master` has `"autonomous": true`
- an approved epic lists each issue of the pull request as a task, `- [ ] #12 ...`
- CI is green on the exact commit that it merges
- no changed file is in `standards/autonomous.json` or at the root of the repo. Those files hold the rules or run in every repo at session start, so you merge them
- `scripts/loop-usage.py` says that the Claude limits have room

Exit codes: 0 done, 1 refused with the reason, 2 error. After a merge it comments on
the issues and the epic, and you get a Telegram message. It ticks no box, because an
edit cancels your approval.

Keep one branch and one pull request for each epic. After a merge, a new branch waits
until you ran `gh poi`.

**To stop it:** remove the label `approved` from the epic, or remove `"autonomous": true` on `master`.

**Known gap in the test:** agents use your GitHub login, so a script that an agent runs
could add the label. A GitHub identity of its own for the agents closes this.

## Telegram alerts

You get a message when a check fails for any reason, and each day in the last 3
days before the Claude login ends. The same text comes at most once in 24 hours.

Until `telegram.env` exists, `scripts/after-merge.py` reminds you after every merge.

Set it up once on each machine:

1. In Telegram, open `@BotFather`, send `/newbot`, and follow the steps. It gives you a token.
2. Open your new bot and send it any message. A bot cannot write to you first.
3. Create the file. Never commit it, and never paste the token in a chat with an agent:

   ```sh
   mkdir -p ~/.config/aic-loop
   (umask 077; nano ~/.config/aic-loop/telegram.env)
   ```

   ```
   TELEGRAM_BOT_TOKEN=<token from BotFather>
   TELEGRAM_CHAT_ID=<your chat id>
   ```

4. To find the chat id, save the token first, then run this. The number after `"chat":{"id":` is the chat id:

   ```sh
   (. ~/.config/aic-loop/telegram.env; curl -s "https://api.telegram.org/bot$TELEGRAM_BOT_TOKEN/getUpdates")
   ```

5. Test it: `python3 scripts/loop-usage.py --test-alert`

The script cannot send a message when the machine is off or has no internet.

## Renew the Claude login

```sh
claude auth status --json   # loginExpiresAt
claude auth login
```

The login needs your approval in a browser, so it cannot renew itself.
