# Approve an issue and stop the loop

**For:** the owner of ai-coding. Only the owner approves. No agent does.

The loop does the work of an approved issue with fewer questions. The rules are in [loop.md](../developer/loop.md).

## Approve an issue

1. Open the issue on the GitHub website.
2. Read the whole text. Your approval accepts each recommendation in it.
3. Find the line `Owner files:`. It names files that the work can change without your merge.
4. On the right side, open **Labels**.
5. Choose `approved`.
6. Run this check:

   ```sh
   python3 ~/ai-coding/scripts/loop-approval.py
   ```

It prints the approved issue with the lowest number, or why it refuses an issue. You also get a Telegram message.

If you change the title or the text, remove the label and add it again. A change cancels the approval.

## Start the work

```sh
python3 ~/ai-coding/scripts/loop-next.py 243
```

Replace `243` with your issue number. A new session starts in the background.

To see the sessions, run `claude agents`. To open one, run `claude attach <id>`.

## Stop the loop

Choose what you want to stop.

| Stop | Do this |
|---|---|
| One issue | Remove the label `approved` on GitHub |
| A session that runs now | `claude stop <id>` |
| All new sessions on this machine | `mkdir -p ~/.config/aic-loop && touch ~/.config/aic-loop/stop` |
| All merges and new sessions | Remove `"autonomous": true` from `ai-coding.json` on `master`, with a pull request |

The stop file does not stop a session that runs now. To start new sessions again:

```sh
rm ~/.config/aic-loop/stop
```
