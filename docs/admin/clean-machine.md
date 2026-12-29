# Clean a machine: logs, temp files and WSL disks

**For:** the power user or administrator of the computers. The steps for a normal user are in [clean-windows.md](../user/clean-windows.md). The rules and limits are in [`rules/logs.md`](../../rules/logs.md).

## Find what is big

```sh
python3 ~/ai-coding/scripts/log-check.py
```

It works in Linux, in WSL and on Windows (there: `python scripts\log-check.py`). It shows each size now and at the last check, and each problem with its fix. It changes nothing.

## Windows: Storage Sense

**One computer:** follow the user steps, or turn it on for the signed-in user in PowerShell:

```powershell
$key = "HKCU:\Software\Microsoft\Windows\CurrentVersion\StorageSense\Parameters\StoragePolicy"
if (-not (Test-Path $key)) { New-Item -Path $key -Force | Out-Null }
Set-ItemProperty -Path $key -Name "01" -Value 1 -Type DWord
```

Then open Settings > System > Storage and check that it says **On**.

**Many computers:** use the group policy *Computer Configuration > Administrative Templates > System > Storage Sense > Allow Storage Sense*. In the same place, leave the policy for the Downloads folder off, so that no user loses a download.

## Windows: shrink a WSL disk

The disk file of WSL grows, but does not shrink when you delete files in Linux.

Step 2 stops everything in WSL, also Claude and bench. First commit and push your work, and make a backup of the data you need.

1. In WSL: `sudo fstrim -av`
2. In PowerShell as administrator: `wsl --shutdown`
3. Then `diskpart`, with the path that `log-check.py` prints:

   ```
   select vdisk file="D:\wsl\coding\ext4.vhdx"
   attach vdisk readonly
   compact vdisk
   detach vdisk
   exit
   ```

4. Start WSL and run `log-check.py` again. It shows the size before and after.

## Linux and WSL: logs

| Problem | Fix |
|---|---|
| Big system journal | `sudo journalctl --vacuum-size=100M`, then set `SystemMaxUse=100M` in `/etc/systemd/journald.conf` |
| Big bench log | `python3 ~/ai-coding/scripts/log-check.py --logrotate \| sudo tee /etc/logrotate.d/frappe-bench` |
| Many Xorg logs, or `logrotate` fails | See "Known causes" in [`rules/logs.md`](../../rules/logs.md) |

These commands delete old logs for good. Only the user runs them, never an agent.
