# Set up Telegram

**For:** the administrator. Do this one time on each machine.

## Make a bot

1. In Telegram, open `@BotFather`.
2. Send `/newbot`.
3. Follow the steps. BotFather gives you a token.

Keep the token secret. Never paste it in a chat with an agent.

## Connect the machine

1. Run this in your own terminal. An agent cannot run it:

   ```sh
   python3 ~/ai-coding/scripts/setup-telegram.py
   ```

2. Paste the token. The screen does not show it.
3. In Telegram, open your bot and send it any message.
4. Press **Enter** in the terminal.
5. Make sure that the name it shows is yours. Then type `y`.

A test message comes to Telegram. The settings are in `~/.config/aic-loop/telegram.env`.

The alert hook comes with the global settings. See [set up a new machine](new-machine.md).

## Check

Send one test message:

```sh
python3 ~/ai-coding/scripts/loop-usage.py --test-alert
```

To see one sample of each kind of message:

```sh
python3 ~/ai-coding/scripts/wait-alert.py --samples
```

## No message comes

| Check | Fix |
|---|---|
| The script says `Telegram refused` | Check the token, then run the setup again |
| The script says `the bot has no message from you` | Send your bot a message, then run the setup again |
| The test works, but sessions send nothing | Run `python3 ~/ai-coding/scripts/sync-settings.py --global`, then start a new session |
| One message did not come | Read `~/.local/state/aic-loop/wait.log` |

A machine that is off or has no internet sends nothing. The message rules are in [loop.md](../developer/loop.md#telegram-alerts).
