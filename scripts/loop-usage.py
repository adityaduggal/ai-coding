#!/usr/bin/env python3
"""Read the Claude Pro limits, log them, and say if the loop may start a task.

Usage:
    loop-usage.py

Makes one very small Claude call (about 660 tokens) on the subscription.
Rules: docs/specs/self-improving-loop.md, "Pacing".

Exit codes: 0 a task may start, 1 it may not, 2 the usage could not be read.

Set AIC_LOOP_LOG to use another log (default ~/.local/state/aic-loop/usage.jsonl).
Needs PyYAML, Python 3.8.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "lib"))
import pacing  # noqa: E402
import usage  # noqa: E402
import workflows  # noqa: E402

TIMEOUT = 60
READING = ("five_hour", "five_hour_resets_at", "seven_day", "seven_day_resets_at")


def main():
    try:
        now_usage = read_usage()
    except usage.UsageError as error:
        print("loop-usage: %s" % error, file=sys.stderr)
        return 2
    now = int(time.time())
    log = log_path()
    start, reason = pacing.decide(now_usage, now, read_log(log))
    append(log, check_record(now_usage, now))
    print(summary(now_usage, start, reason))
    return 0 if start else 1


def read_usage():
    # With a key, claude bills the API and not the subscription.
    if os.environ.get("ANTHROPIC_API_KEY"):
        raise usage.UsageError("ANTHROPIC_API_KEY is set: unset it, the loop never uses the paid API")
    # An empty directory: no CLAUDE.md or project settings add tokens.
    with tempfile.TemporaryDirectory() as empty:
        try:
            result = subprocess.run(
                command(),
                cwd=empty,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                universal_newlines=True,
                timeout=TIMEOUT,
            )
        except subprocess.TimeoutExpired:
            raise usage.UsageError("claude did not answer in %d seconds" % TIMEOUT)
        except OSError as error:
            raise usage.UsageError("cannot run claude: %s" % error)
    return usage.parse(result.stdout.splitlines())


def command():
    # cron has a short PATH without ~/.local/bin, where the installer puts claude.
    claude = shutil.which("claude") or str(Path.home() / ".local" / "bin" / "claude")
    model = workflows.model_for_tier("small", "claude")
    return (
        [claude, "-p", "ok", "--model", model, "--output-format", "stream-json", "--verbose"]
        + ["--setting-sources", "", "--strict-mcp-config", "--tools", "", "--disable-slash-commands"]
        + ["--system-prompt", "Reply with ok.", "--no-session-persistence"]
    )


def log_path():
    default = Path.home() / ".local" / "state" / "aic-loop" / "usage.jsonl"
    return Path(os.environ.get("AIC_LOOP_LOG") or default)


def read_log(path):
    """The complete records. A crash can leave half a line."""
    if not path.exists():
        return []
    records = []
    for line in path.read_text().splitlines():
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
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as log:
        log.write(json.dumps(record) + "\n")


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
    sys.exit(main())
