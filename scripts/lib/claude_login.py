"""Run the claude CLI, and check its login before it ends."""

import json
import platform
import shutil
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import notify

TIMEOUT = 60
WARN_DAYS = 3


class LoginError(Exception):
    """claude is logged out, or its login cannot be checked."""


def warning(status, now):
    """A text for the owner when the login ends soon, or None. The text has no countdown: one alert a day."""
    renew = "On %s run: claude auth login" % platform.node()
    if status.get("loggedIn") is not True:
        raise LoginError("Claude is logged out. %s" % renew)
    expires = status.get("loginExpiresAt")
    if expires is None:  # a login that does not end
        return None
    try:
        end = datetime.strptime(expires[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        raise LoginError("cannot read the end of the Claude login: %r" % (expires,))
    if end.timestamp() - now > WARN_DAYS * 86400:
        return None
    return "The Claude login ends on %s. %s" % (notify.local_time(end.timestamp()), renew)


def read_status():
    """The login status. Uses no tokens."""
    output = run(["auth", "status", "--json"])
    try:
        status = json.loads(output)
    except ValueError:
        status = None
    if not isinstance(status, dict):
        raise LoginError("cannot read the login status of claude")
    return status


def run(args):
    """The output of claude. Runs in an empty directory: no CLAUDE.md or project settings add tokens."""
    # cron has a short PATH without ~/.local/bin, where the installer puts claude.
    claude = shutil.which("claude") or str(Path.home() / ".local" / "bin" / "claude")
    with tempfile.TemporaryDirectory() as empty:
        try:
            result = subprocess.run(
                [claude, *args],
                cwd=empty,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                universal_newlines=True,
                timeout=TIMEOUT,
            )
        except subprocess.TimeoutExpired:
            raise LoginError("claude did not answer in %d seconds" % TIMEOUT)
        except OSError as error:
            raise LoginError("cannot run claude: %s" % error)
    return result.stdout
