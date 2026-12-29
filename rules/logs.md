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
| Bench logs (`<bench>/logs/`) | 10 MB for each file, 5 old files, compressed | `logrotate`, with the config from `log-check.py --logrotate` |
| System journal | 100 MB | `SystemMaxUse` in `journald.conf` |

A new log gets a row here in the same pull request.

## Check

`python3 scripts/log-check.py` shows the size of the logs now and at the last check, each problem and its fix. The session start runs it once a day on every Linux machine that uses ai-coding (`scripts/session-check.py`). It changes nothing: the user runs the fixes.

It reports a journal over 200 MB, a file over 50 MB, 20 or more files of one program over 100 MB together, and a failed `logrotate`.

## Windows

The same check runs on Windows, and from WSL for the Windows it runs on. It reports under 20 GB free on `C:`, a temp folder over 2 GB, Storage Sense that is off, and a WSL disk file 20 GB bigger than its files. Storage Sense (Settings > System > Storage) deletes old temp files by itself, so we add no clean-up tool.

**Shrink a WSL disk.** The disk file grows, but does not shrink when you delete files in Linux. Back up first: commit and push your work. Step 2 stops everything in WSL, also Claude and bench.

1. In WSL: `sudo fstrim -av`
2. In PowerShell as administrator: `wsl --shutdown`, then `diskpart`
3. In diskpart, with the path from the check:

   ```
   select vdisk file="D:\wsl\coding\ext4.vhdx"
   attach vdisk readonly
   compact vdisk
   detach vdisk
   exit
   ```

## Known causes

| Problem | Cause | Fix |
|---|---|---|
| Many `/var/log/Xorg.pid-*` | `gdm`, the desktop login, runs on a machine without a display such as WSL | `sudo systemctl disable --now gdm`, only if you use no Linux desktop there. Then remove the logs |
| `logrotate` fails with `Access denied for user 'root'@'localhost'` | The MariaDB root user has a password, and the rotation job does not have it | Put the password in the `[client]` part of `/etc/mysql/debian.cnf` (`sudo nano`). Only root can read the file |

Example, WSL on 2026-12-30: `/var/log` went from 2.3 GB to 145 MB. 1.3 GB was 111 Xorg logs, and 992 MB was the journal.
