"""What a session did, for the "work done" message (#224): times, agents and Claude limits.

"The run" is the session since its start or /clear. A message of the owner is one that the
transcript marks as typed by a human.
"""

import importlib.util
import json
from datetime import datetime, timezone
from pathlib import Path

import claude_login
import usage

SCRIPTS = Path(__file__).resolve().parent.parent
ASKS = ("AskUserQuestion", "ExitPlanMode")


def facts(transcript, start_limits, now_limits):
    """The lines of the message. A part that cannot be read is left out."""
    lines = []
    times = run_times(records(Path(transcript))) if transcript else None
    if times:
        total, worked, last = times
        lines.append("⏱ Total %s, AI worked %s" % (duration(total), duration(worked)))
        lines.append("🚶 Without you, since your last message: %s" % duration(last))
    agents = agent_runs(Path(transcript)) if transcript else []
    if times:
        each = ", ".join("%s %s" % (name, duration(seconds)) for name, seconds in agents)
        lines.append("🤖 Agents: %d (%s)" % (len(agents), each) if agents else "🤖 Agents: none")
    if now_limits:
        lines.append(limit_line(start_limits, now_limits))
    return lines


def run_times(rows):
    """(total, AI at work, AI since the last message of the owner) in seconds, or None."""
    first = start = answer = None
    worked = 0
    asked = {}  # tool call id: when the AI asked the owner
    for row in rows:
        at = stamp(row)
        if at is None:
            continue
        replied = [asked.pop(part) for part in results(row) if part in asked]
        if replied and start is not None:  # the owner answered: the wait was not work
            worked += replied[0] - start
            start = answer = at
        elif from_owner(row):
            if answer is not None:
                worked += answer - start
            first = at if first is None else first
            start, answer = at, None
        elif row.get("type") == "assistant" and start is not None:
            answer = at
            asked.update({call: at for call in questions(row)})
    if answer is None:
        return None
    return answer - first, worked + answer - start, answer - start


def parts(row, kind):
    content = (row.get("message") or {}).get("content")
    found = content if isinstance(content, list) else []
    return [part for part in found if isinstance(part, dict) and part.get("type") == kind]


def questions(row):
    """The ids of the calls that wait for the owner."""
    return [part["id"] for part in parts(row, "tool_use") if part.get("name") in ASKS]


def results(row):
    return [part.get("tool_use_id") for part in parts(row, "tool_result")]


def from_owner(row):
    if row.get("type") == "user":
        origin = row.get("origin")
    else:
        attachment = row.get("attachment") or {}
        origin = attachment.get("origin") if attachment.get("type") == "queued_command" else None
    return (origin or {}).get("kind") == "human"


def agent_runs(transcript):
    """(type, seconds) of each subagent of the session, in the order of their start."""
    runs = []
    for path in (transcript.with_suffix("") / "subagents").glob("agent-*.jsonl"):
        times = [at for at in map(stamp, records(path)) if at is not None]
        if not times:
            continue
        try:
            name = json.loads(path.with_suffix(".meta.json").read_text())["agentType"]
        except (OSError, ValueError, KeyError):
            name = "agent"
        runs.append((times[0], name, times[-1] - times[0]))
    return [(name, seconds) for _, name, seconds in sorted(runs)]


def records(path):
    try:
        with open(str(path), errors="replace") as file:
            for line in file:
                try:
                    yield json.loads(line)
                except ValueError:
                    continue
    except OSError:
        return


def stamp(row):
    try:
        text = row["timestamp"][:19]
        return datetime.strptime(text, "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc).timestamp()
    except (KeyError, TypeError, ValueError):
        return None


def duration(seconds):
    minutes = int(round(seconds / 60))
    if minutes < 1:
        return "under 1 min"
    return "%d h %d min" % divmod(minutes, 60) if minutes >= 60 else "%d min" % minutes


def read_limits():
    """The 5-hour and the weekly use, from a small Claude call. None when it cannot be read."""
    spec = importlib.util.spec_from_file_location("loop_usage", str(SCRIPTS / "loop-usage.py"))
    module = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(module)
        module.refuse_api_key()  # a key would bill the API
        reading = usage.parse(claude_login.run(module.arguments()).splitlines())
    except Exception:
        return None
    return {name: list(getattr(reading, name)) for name in ("five_hour", "seven_day")}


def limit_line(start, now):
    parts = []
    for name, words in (("five_hour", "5-hour limit"), ("seven_day", "week")):
        used, resets_at = now[name]
        text = "%s %.0f%%" % (words, used)
        # After a reset the difference says nothing.
        if start and start[name][1] == resets_at:
            text += " (+%.0f)" % max(0, used - start[name][0])
        parts.append(text)
    return "📊 %s, all sessions together" % ", ".join(parts)
