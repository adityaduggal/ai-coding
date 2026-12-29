"""Find shell commands that can run for a long time without a limit. Rules: rules/time-limits.md."""

import math
import re
import shutil

import wrappers

TEST_LIMIT = 180
LIMIT = 600

TESTS = re.compile(
    r"(\S*/)?(python[\d.]*(\s+-\S+)*\s+-m\s+(pytest|unittest)\b|pytest\b)|uv\s+run\s(.*\s)?pytest\b"
)
# Without bench migrate, backup, restore, reinstall and update: only the user runs those (guard rule bench-destructive).
LONG = re.compile(
    r"(\S*/)?bench(\s+--site\s+\S+|\s+-\S+)*"
    r"\s+(run-tests|build|install-app|get-app)(\s|$)"
    r"|pre-commit\s+run\b.*\s(--all-files|-a)\b"
    r"|(npm|yarn|pnpm)\s+(run\s+)?(ci|install|build|test)(\s|$)"
    r"|claude\s(.*\s)?(-p|--print)\b"
    r"|(tail|journalctl)\s(.*\s)?(-f|-F|--follow)\b"
    r"|watch\s"
)
QUICK = {"--version", "--help", "-h"}


def check(command, background, split):
    """(problem, None) when a command needs a limit, else (None, its highest limit in seconds or None).

    split(command) gives the simple commands as token lists, with their wrappers.
    """
    if shutil.which("timeout") is None:  # macOS has no timeout command
        return None, None
    limits = []
    for seconds, segment in commands(command, split, None):
        text = " ".join(segment)
        tests = bool(TESTS.match(text))
        top = TEST_LIMIT if tests else LIMIT
        if seconds is None:
            if (tests or LONG.match(text)) and not QUICK & set(segment):
                return "This command can run for a long time. Start it with `timeout %d`." % top, None
            continue
        if seconds == 0:
            return "In `timeout`, 0 means no limit. Use at most `timeout %d` here." % top, None
        if seconds > top:
            return "The time limit is too high. Use at most `timeout %d` here." % top, None
        limits.append(seconds)
    if background and not limits:
        return (
            "A background command has no limit of its own. Start it with `timeout %d` or less." % LIMIT,
            None,
        )
    return None, max(limits, default=None)


def commands(command, split, outer):
    """(seconds, tokens) of each simple command. `timeout 60 bash -c "a; b"` limits a and b."""
    for segment in split(command):
        tokens, own = wrappers.strip(segment)
        seconds = outer if own is None else own
        inner = wrappers.shell_command(tokens)
        if inner is not None:
            yield from commands(inner, split, seconds)
        elif tokens:
            yield seconds, tokens


def notice(seconds, description):
    """The line for the user before a command of a minute or more, or an empty text."""
    if not seconds or seconds < 60:
        return ""
    return "Running, at most %d min: %s" % (math.ceil(seconds / 60), description or "a long command")
