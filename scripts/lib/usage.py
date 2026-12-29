"""Read the Claude limits from the output of `claude -p --output-format stream-json`."""

import json
import math
from typing import Iterable, NamedTuple


class UsageError(Exception):
    """The output does not hold both limits."""


class Window(NamedTuple):
    used: float  # percent, 0 to 100
    resets_at: int  # Unix seconds


class Usage(NamedTuple):
    five_hour: Window
    seven_day: Window
    overage: bool


def parse(lines: Iterable[str]) -> Usage:
    """The limits in the last rate limit event."""
    info = last_event(lines).get("rate_limit_info")
    windows = info.get("unifiedWindows") if isinstance(info, dict) else None
    if not isinstance(windows, dict):
        raise UsageError("the rate limit event has no windows")
    return Usage(
        window(windows, "five_hour"), window(windows, "seven_day"), info.get("isUsingOverage") is True
    )


def last_event(lines):
    found = None
    for line in lines:
        try:
            data = json.loads(line)
        except ValueError:
            continue
        if isinstance(data, dict) and data.get("type") == "rate_limit_event":
            found = data
    if found is None:
        raise UsageError("no rate limit event in the output of claude")
    return found


def window(windows, name):
    data = windows.get(name)
    if not isinstance(data, dict):
        raise UsageError("no %s window in the rate limit event" % name)
    used = round(number(data, name, "utilization") * 100, 2)
    return Window(used, int(number(data, name, "resetsAt")))


def number(data, name, key):
    value = data.get(key)
    # bool is an int in Python. NaN is under every limit, so it would let a task start.
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise UsageError("%s.%s is not a number: %r" % (name, key, value))
    return value
