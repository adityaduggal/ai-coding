# Logs

Every log has a size limit from the first day. This holds for every machine: WSL, home server and production.

## Rules

1. **No log without a limit.** Before you add a log, write down who reads it, how far back they need it, and the size of one line. The limit is lines for that time, not a guess.
2. **The program that writes the log keeps the limit**, if it is ours. For a log of another program use `logrotate`, or `journald` limits for system services. Do not write a new rotation tool.
3. **Log a decision or a failure, not each step.** A success that nobody reads is not logged.
4. **The same error again and again is a bug.** Fix the cause. Do not raise the limit or hide the error. An alert for the same error goes out at most once a day.
5. **No secrets and no personal data in a log.**
6. **Keep records that the law or the accounts need.** This rule is for technical logs, not for ERPNext records such as invoices or version history.

## Limits

| Log | Limit | Kept by |
|---|---|---|
| Loop usage (`~/.local/state/aic-loop/usage.jsonl`) | 1000 lines, about 3 weeks, under 200 KB | `scripts/loop-usage.py` |
| Output of a cron job of ours | None: send it to `/dev/null`. The job keeps its own log and alerts on errors | the cron line |
| Bench logs (`<bench>/logs/`) | 10 MB for each file, 5 old files, compressed | `logrotate` |
| System journal | 100 MB | `SystemMaxUse` in `journald.conf` |

A new log gets a row here in the same pull request.
