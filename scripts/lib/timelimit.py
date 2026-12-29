"""Find shell commands that can run for a long time without a limit. Rules: rules/time-limits.md."""

import re
import shutil

TEST_LIMIT = 180
LIMIT = 600
UNITS = {"": 1, "s": 1, "m": 60, "h": 3600, "d": 86400}

TESTS = re.compile(r"\S*python[\d.]*\s(.*\s)?-m\s+(pytest|unittest)\b|\S*pytest\b|uv\s+run\s(.*\s)?pytest\b")
LONG = re.compile(
    r"bench\s(.*\s)?(run-tests|migrate|build|update|backup|restore|reinstall|install-app|get-app)\b"
    r"|pre-commit\s+run\b.*\s(--all-files|-a)\b"
    r"|(npm|yarn|pnpm)\s+(run\s+)?(ci|install|build|test)\b"
    r"|claude\s(.*\s)?(-p|--print)\b"
    r"|(tail|journalctl)\s(.*\s)?(-f|-F|--follow)\b"
    r"|watch\s"
)


def check(segments, background):
    """(problem, None) when a command needs a limit, else (None, its highest limit in seconds or None)."""
    if shutil.which("timeout") is None:  # macOS has no timeout command
        return None, None
    limits = []
    for segment in segments:
        seconds, command = split_limit(segment)
        top = TEST_LIMIT if TESTS.match(command) else LIMIT
        if seconds is None and (TESTS.match(command) or LONG.match(command)):
            return "This command can run for a long time. Start it with `timeout %d`." % top, None
        if seconds is not None and not 0 < seconds <= top:
            return "The time limit is too high. Use at most `timeout %d` here." % top, None
        limits += [seconds] if seconds else []
    if background and not limits:
        return (
            "A background command has no limit of its own. Start it with `timeout %d` or less." % LIMIT,
            None,
        )
    return None, max(limits, default=None)


def split_limit(segment):
    """(seconds, the rest as text) of `timeout [options] 3m command`. Seconds is None without a timeout."""
    if not segment or segment[0] != "timeout":
        return None, " ".join(segment)
    rest = segment[1:]
    while rest and rest[0].startswith("-"):
        rest = rest[2:] if rest[0] in ("-k", "-s", "--kill-after", "--signal") else rest[1:]
    duration = re.match(r"(\d+(?:\.\d+)?)([smhd]?)$", rest[0]) if rest else None
    seconds = float(duration.group(1)) * UNITS[duration.group(2)] if duration else None
    return seconds, " ".join(rest[1:])


def notice(seconds, description):
    """The line for the user before a command of a minute or more, or an empty text."""
    if not seconds or seconds < 60:
        return ""
    return "Running, at most %.0f min: %s" % (seconds / 60, description or "a long command")
