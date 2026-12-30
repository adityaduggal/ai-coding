#!/usr/bin/env python3
"""Read the Claude Pro limits, log them, and say if the loop may start a task.

Usage:
    loop-usage.py [--test-alert]

Makes one very small Claude call (about 660 tokens) on the subscription.
Rules: docs/specs/self-improving-loop.md, "Pacing" and "Alerts".

--test-alert  only send a test message to the owner on Telegram

Exit codes: 0 a task may start, 1 it may not, 2 an error. On an error, and when
the Claude login ends soon, the owner gets a Telegram message (scripts/lib/notify.py).

Set AIC_LOOP_LOG to use another log (default ~/.local/state/aic-loop/usage.jsonl).
Needs PyYAML, Python 3.8.
"""

import json
import os
import platform
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "lib"))
import claude_login  # noqa: E402
import notify  # noqa: E402
import pacing  # noqa: E402
import usage  # noqa: E402

# About 3 weeks at one check each 30 minutes, and under 200 KB (rules/logs.md).
MAX_LINES = 1000
READING = ("five_hour", "five_hour_resets_at", "seven_day", "seven_day_resets_at")


def main(argv):
    now = int(time.time())
    if argv == ["--test-alert"]:
        message = notify.compose("done", ["📦 ai-coding loop", "Test from %s" % platform.node()], "Test")
        return 0 if notify.send(message) else 2
    if argv:
        print("usage: loop-usage.py [--test-alert]", file=sys.stderr)
        return 2
    try:
        return check(now)
    except Exception as error:  # any failure stops the run and goes to the owner
        tell_owner("stopped: %s: %s" % (type(error).__name__, error), now)
        return 2


def check(now):
    refuse_api_key()
    ends_soon = claude_login.warning(claude_login.read_status(), now)
    if ends_soon:
        tell_owner(ends_soon, now)
    reading = usage.parse(claude_login.run(arguments()).splitlines())
    log = log_path()
    start, reason = pacing.decide(reading, now, read_log(log))
    append(log, check_record(reading, now))
    print(summary(reading, start, reason))
    return 0 if start else 1


def tell_owner(text, now):
    print("ai-coding loop: %s" % text, file=sys.stderr)
    message = notify.compose("stopped", ["📦 ai-coding loop", text])
    notify.alert(message, now, log_path().with_name("alerts.json"))


def refuse_api_key():
    # With a key, claude bills the API and not the subscription.
    if os.environ.get("ANTHROPIC_API_KEY"):
        raise usage.UsageError("ANTHROPIC_API_KEY is set: unset it, the loop never uses the paid API")


def arguments():
    # Imported here, so that a missing PyYAML also reaches the owner.
    import workflows

    model = workflows.model_for_tier("small", "claude")
    return (
        ["-p", "ok", "--model", model, "--output-format", "stream-json", "--verbose"]
        + ["--setting-sources", "", "--strict-mcp-config", "--tools", "", "--disable-slash-commands"]
        + ["--system-prompt", "Reply with ok.", "--no-session-persistence"]
    )


def log_path():
    default = Path.home() / ".local" / "state" / "aic-loop" / "usage.jsonl"
    return Path(os.environ.get("AIC_LOOP_LOG") or default)


def read_log(path):
    """The complete records. A damaged line is skipped: a power cut can leave half a line or odd bytes."""
    if not path.exists():
        return []
    records = []
    for line in path.read_text(errors="replace").splitlines():
        try:
            record = json.loads(line)
        except ValueError:
            continue
        if is_complete(record):
            records.append(record)
    return records


def is_complete(record):
    if not isinstance(record, dict) or record.get("kind") not in ("check", "task"):
        return False
    keys = READING + (("weekly_cost",) if record["kind"] == "task" else ())
    return all(isinstance(record.get(key), (int, float)) for key in keys)


def append(path, record):
    """Add the record and keep the last MAX_LINES lines."""
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = path.read_text(errors="replace").splitlines() if path.exists() else []
    lines.append(json.dumps(record))
    # Replace the file in one step: a power cut leaves the old log or the new one.
    temporary = path.with_suffix(".tmp")
    temporary.write_text("\n".join(lines[-MAX_LINES:]) + "\n")
    temporary.replace(path)


def check_record(reading, now):
    five, week = reading.five_hour, reading.seven_day
    return dict(zip(READING, (*five, *week)), at=now, kind="check")


def summary(reading, start, reason):
    five, week = reading.five_hour, reading.seven_day
    return "start: %s (%s) | 5-hour %.0f%%, resets %s | week %.0f%%, resets %s" % (
        "yes" if start else "no",
        reason,
        five.used,
        time.strftime("%H:%M", time.localtime(five.resets_at)),
        week.used,
        time.strftime("%a %H:%M", time.localtime(week.resets_at)),
    )


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
