"""Find logs that grow without a limit. Limits: rules/logs.md. Reads only, changes nothing."""

import os
import re
import subprocess
from collections import defaultdict
from pathlib import Path

MB = 1024 * 1024
# journalctl --vacuum-size=100M leaves a little more than 100 MB.
JOURNAL_LIMIT = 200 * MB
FILE_LIMIT = 50 * MB
GROUP_LIMIT = 100 * MB
GROUP_FILES = 20

# Restart loops whose cause is known: the name of the logs, and the fix.
KNOWN_LOOPS = {
    "Xorg.pid-*.log": "The Linux desktop login (gdm) runs but its display cannot start, as on WSL. "
    "If you use no Linux desktop here: `sudo systemctl disable --now gdm`, "
    "then `sudo rm /var/log/Xorg.pid-*`",
}


def findings(folders):
    """One line for each log problem, with the fix."""
    files = {path: size for folder in folders for path, size in log_files(folder)}
    journal = {path: size for path, size in files.items() if "journal" in path.parts}
    lines = journal_problem(sum(journal.values()))
    groups = defaultdict(dict)
    for path in set(files) - set(journal):
        groups[path.parent, re.sub(r"\d+", "*", path.name)][path] = files[path]
    for (folder, name), group in sorted(groups.items()):
        if len(group) >= GROUP_FILES and sum(group.values()) >= GROUP_LIMIT:
            lines.append(loop_problem(folder, name, group))
            continue
        for path, size in sorted(group.items()):
            if size >= FILE_LIMIT:
                lines.append("%s: %s. %s" % (path, show(size), limit_fix(path)))
    return lines


def journal_problem(size):
    if size < JOURNAL_LIMIT:
        return []
    return [
        "System journal: %s. `sudo journalctl --vacuum-size=100M`, and to keep it small set "
        "`SystemMaxUse=100M` in /etc/systemd/journald.conf" % show(size)
    ]


def loop_problem(folder, name, group):
    fix = KNOWN_LOOPS.get(
        name, "Find what starts it again and again and fix that first, then remove the logs"
    )
    text = "%s/%s: %d files, %s. One program writes a new log at each start, so it is in a loop. %s"
    return text % (folder, name, len(group), show(sum(group.values())), fix)


def limit_fix(path):
    if (path.parent.parent / "sites").is_dir():
        script = Path(__file__).resolve().parent.parent / "log-check.py"
        return "`python3 %s --logrotate | sudo tee /etc/logrotate.d/frappe-bench`" % script
    return "Give it a limit with logrotate (rules/logs.md)"


def logrotate_problem():
    try:
        state = subprocess.run(
            ["systemctl", "is-failed", "logrotate.service"], capture_output=True, text=True, timeout=10
        )
    except (OSError, subprocess.TimeoutExpired):
        return []
    if state.stdout.strip() != "failed":
        return []
    return ["logrotate failed on its last run. Find the cause: `journalctl -u logrotate.service -n 20`"]


def log_files(folder):
    for root, _, names in os.walk(str(folder)):
        for name in names:
            path = Path(root) / name
            try:
                yield path, path.lstat().st_size
            except OSError:  # it was rotated away in the meantime
                continue


def total(folder):
    return sum(size for _, size in log_files(folder))


def benches(home):
    """The log folders of the Frappe benches in the home folder."""
    return sorted(path.parent / "logs" for path in home.glob("*/sites") if (path.parent / "logs").is_dir())


def show(size):
    return "%.0f MB" % (size / MB)
