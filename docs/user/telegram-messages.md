# Read the Telegram messages

**For:** the owner of ai-coding.

The first line of a message shows what happened. The other lines show the repo, the session, links and the time.

You cannot answer on Telegram, because no program reads your reply. Answer in the session:

```sh
claude agents
claude attach <id>
```

A session you started in a terminal waits in that terminal.

## What to do for each message

| Message | Meaning | What to do |
|---|---|---|
| ✅ Work done | A session finished its work | Read the result when you have time |
| ⏳ Waiting for your input | A question, a plan or a failure needs you | Open the session and answer |
| 🔐 Waits for a permission | A session asks to run something | Open the session. Read the request. Allow or deny it |
| 👍 Approval accepted | The check accepted your label | If you did not add the label, remove it at once |
| 🔀 Merged | A pull request is merged | Nothing |
| 👀 Waits for your merge | Only you can merge this pull request | Open the link. Read the changes. Merge on GitHub |
| ⚠️ Stopped or refused | A script stopped, or it refused to do something | Read the reason. See [fix a stopped session](../admin/fix-a-stopped-session.md) |

A message with the headline **Test** shows that alerts work.

## Reminders

- A session that waits sends reminders at 2, 12, 22, 32, 42, 52 and 62 minutes.
- The headline is **Still waiting, reminder N**. The last one says that no more messages come.
- One reminder can list all sessions that wait.
- Finished work gets no reminder.
- No reminder comes from 22:00 to 08:00.
- Your next message in the session stops its reminders.
