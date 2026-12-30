#!/usr/bin/env python3
"""Claude Code status line: repo, branch, model, effort, context use, plan limits and agents.

Claude Code sends the session state as JSON on stdin and shows the first line
printed. Python only, so it does not need jq. Example:

    ai-coding (master) | Opus 5.5 | effort:medium | ctx 42% 85k/200k

The context part is green below the warn level, yellow from 15 points
before the auto-compact threshold (CLAUDE_AUTOCOMPACT_PCT_OVERRIDE, else
80%), and red from the threshold. From the warn level it also says what to
do, from the git state of the working directory:

    /clear    all work is committed and pushed: the task is at a boundary
    /compact  work is uncommitted or not pushed: the task is still open

`5h 23% week 86%` is the use of the plan limits (rules/token-savings.md).
It shows after the first answer of a session, for Claude.ai subscribers only.

The last part names the agents that worked in the last 10 minutes, at most 3:

    agents: digest haiku-5-5/low, builder sonnet-5-6/medium (done)

Claude Code shows the model of the main session when you open an agent, and
sends only that model on stdin. So the script reads the transcripts of the
agents next to the transcript of the session.

Set NO_COLOR to print it without colors.
"""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "lib"))
import agentinfo  # noqa: E402

AGENT_SECONDS = 600
MAX_AGENTS = 3

try:
    CRITICAL = float(os.environ.get("CLAUDE_AUTOCOMPACT_PCT_OVERRIDE", "80"))
except ValueError:
    CRITICAL = 80.0
WARN = CRITICAL - 15


def color(text, code):
    return text if os.environ.get("NO_COLOR") else f"\033[{code}m{text}\033[0m"


def kilo(tokens):
    return f"{round(tokens / 1000)}k" if tokens >= 1000 else str(tokens)


def branch(cwd):
    out = subprocess.run(
        ["git", "-C", cwd, "symbolic-ref", "--short", "HEAD"], capture_output=True, text=True
    )
    return out.stdout.strip()


def git_out(cwd, *args):
    out = subprocess.run(["git", "-C", cwd, *args], capture_output=True, text=True)
    return out.stdout.strip() if out.returncode == 0 else None


def work_saved(cwd):
    """True when nothing is uncommitted and every commit is on a remote. None outside git."""
    status = git_out(cwd, "status", "--porcelain")
    if status is None:
        return None
    if status:
        return False
    return git_out(cwd, "rev-list", "--count", "HEAD", "--not", "--remotes") in ("0", None)


def advice(used, cwd):
    if used < WARN:
        return ""
    if work_saved(cwd):
        return " -> /clear (work saved)"
    return " -> /compact (work open)"


def context_part(window, cwd="."):
    used = window.get("used_percentage")
    if used is None:
        return color("ctx n/a", "2")
    text = f"ctx {used:.0f}%"
    if window.get("total_input_tokens") is not None and window.get("context_window_size"):
        text += f" {kilo(window['total_input_tokens'])}/{kilo(window['context_window_size'])}"
    text += advice(used, cwd)
    if used >= CRITICAL:
        return color(text, "31")
    return color(text, "33" if used >= WARN else "32")


def limits_part(limits):
    """Use of the 5-hour and weekly plan limits. Only Claude.ai subscribers get them."""
    found = []
    for label, window in (("5h", "five_hour"), ("week", "seven_day")):
        used = (limits.get(window) or {}).get("used_percentage")
        if used is not None:
            found.append(f"{label} {used:.0f}%")
    return " ".join(found)


def agents_part(transcript_path):
    """Name, model and effort of the latest agents of the session, or an empty string."""
    if not transcript_path:
        return ""
    folder = Path(transcript_path).with_suffix("") / "subagents"
    runs = [(path.stat().st_mtime, path) for path in folder.glob("agent-*.jsonl")]
    latest = sorted((run for run in runs if time.time() - run[0] <= AGENT_SECONDS), reverse=True)
    names = [name for name in (agent_text(path) for _, path in latest[:MAX_AGENTS]) if name]
    return "agents: " + ", ".join(names) if names else ""


def agent_text(path):
    try:
        meta = json.loads(path.with_suffix(".meta.json").read_text())
    except (OSError, ValueError):
        return ""
    model, effort = first_answer(path)
    text = "%s %s" % (
        meta.get("agentType", "agent"),
        (model or meta.get("model") or "?").replace("claude-", ""),
    )
    used = sum(agentinfo.tokens(path))
    text += ("/" + effort if effort else "") + (" %s tok" % agentinfo.amount(used) if used else "")
    return text + (" (done)" if meta.get("finished") else "")


def first_answer(path):
    """Model and effort of the first answer in an agent transcript."""
    with path.open(errors="replace") as lines:
        for line in lines:
            if '"effort"' not in line:
                continue
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if row.get("type") == "assistant":
                return row["message"].get("model"), row.get("effort")
    return None, None


def render(data):
    cwd = (data.get("workspace") or {}).get("current_dir") or os.getcwd()
    where = os.path.basename(cwd.rstrip("/")) or cwd
    name = branch(cwd)
    if name:
        where += f" ({name})"
    parts = [color(where, "34"), (data.get("model") or {}).get("display_name") or "model ?"]
    effort = (data.get("effort") or {}).get("level")
    if effort:
        parts.append(f"effort:{effort}")
    parts.append(context_part(data.get("context_window") or {}, cwd))
    limits = limits_part(data.get("rate_limits") or {})
    if limits:
        parts.append(limits)
    agents = agents_part(data.get("transcript_path"))
    if agents:
        parts.append(agents)
    return " | ".join(parts)


def main():
    try:
        data = json.load(sys.stdin)
    except ValueError:
        data = {}
    print(render(data))
    return 0


if __name__ == "__main__":
    sys.exit(main())
