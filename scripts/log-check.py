#!/usr/bin/env python3
"""Find logs that grow without a limit, and show the size before and after a clean-up.

Usage:
    log-check.py              sizes now and at the last check, the problems and their fixes
    log-check.py --daily      only the problems, at most once a day (for session-check.py)
    log-check.py --logrotate  print a logrotate config for the Frappe benches in ~

Linux: /var/log and the logs folder of each bench in the home folder. Windows, also
from WSL: free space, temp folders, Storage Sense and the WSL disk files. It never
deletes anything and never uses sudo: the user runs the fixes. Limits: rules/logs.md.

Exit codes: 0 no problem (always with --daily), 1 a problem. Does nothing on
macOS. Set AIC_LOG_DIRS (separated by :) to check only these folders.
Python 3.8, no third-party dependencies.
"""

import getpass
import json
import os
import shutil
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "lib"))
import logsize  # noqa: E402
import winsize  # noqa: E402

DAY = 86400
STATE = Path.home() / ".local" / "state" / "ai-coding" / "log-check.json"

CONFIG = """%(folder)s/*.log {
	su %(user)s %(user)s
	size 10M
	rotate 5
	compress
	missingok
	notifempty
	copytruncate
}
"""


def main(argv):
    if sys.platform == "darwin":
        return 0
    if "--logrotate" in argv:
        for folder in logsize.benches(Path.home().resolve()):
            print(CONFIG % {"folder": folder, "user": getpass.getuser()}, end="")
        return 0
    daily = "--daily" in argv
    last = read_state()
    now = int(time.time())
    if daily and now - last["at"] < DAY:
        return 0
    chosen = os.environ.get("AIC_LOG_DIRS")
    folders = [Path(name) for name in chosen.split(":")] if chosen else standard_folders()
    sizes = {str(folder): logsize.total(folder) for folder in folders}
    problems = logsize.findings(folders)
    if not chosen:
        windows = winsize.read() or {}
        sizes.update(winsize.sizes(windows) if windows else {})
        problems += logsize.logrotate_problem() + windows_problems(windows)
    save_state({"at": now, "sizes": sizes})
    if not daily:
        for folder, size in sizes.items():
            print("%s: %s%s" % (folder, logsize.show(size), before(last, folder)))
    print("".join("%s\n" % line for line in problems), end="")
    return 1 if problems and not daily else 0


def windows_problems(windows):
    distro = os.environ.get("WSL_DISTRO_NAME")
    return winsize.findings(windows, distro, shutil.disk_usage("/").used if distro else None)


def standard_folders():
    if sys.platform == "win32":
        return []
    return [Path("/var/log")] + logsize.benches(Path.home())


def before(last, folder):
    size = last["sizes"].get(folder)
    if not isinstance(size, int):
        return ""
    when = time.strftime("%d %b %H:%M", time.localtime(last["at"]))
    return " (was %s on %s)" % (logsize.show(size), when)


def read_state():
    try:
        state = json.loads(STATE.read_text())
        if isinstance(state["at"], int) and isinstance(state["sizes"], dict):
            return state
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return {"at": 0, "sizes": {}}


def save_state(state):
    try:
        STATE.parent.mkdir(parents=True, exist_ok=True)
        STATE.write_text(json.dumps(state))
    except OSError as error:
        print("log-check: cannot save the sizes: %s" % error, file=sys.stderr)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
