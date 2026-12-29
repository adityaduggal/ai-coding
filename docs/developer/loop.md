# The self-improving loop

Design and rules: [`docs/specs/self-improving-loop.md`](../specs/self-improving-loop.md). Epic: #207.

Phase 1 only measures. Nothing starts work yet.

## Check the limits

```sh
python3 scripts/loop-usage.py
```

It prints one line: may a task start, why, and the 5-hour and weekly use. Exit
codes: 0 yes, 1 no, 2 error. Each run adds a line to
`~/.local/state/aic-loop/usage.jsonl`. A damaged line in that file is skipped.
The file keeps the last 1000 lines ([`rules/logs.md`](../../rules/logs.md)).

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
