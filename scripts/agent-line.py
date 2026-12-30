#!/usr/bin/env python3
"""Claude Code hook: show the model, effort and tokens of each agent (docs/specs/agent-cost.md).

PreToolUse of Agent prints the start line. SubagentStop stores the end line, because
Claude Code does not show a message of that event. The next PostToolUse of Agent, Stop or
UserPromptSubmit prints it. If the hook fails, it prints nothing and exits 0.
"""

import json
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "lib"))
import agentinfo  # noqa: E402

KEEP = 20  # lines that wait for one session


def pending(session):
    name = re.sub(r"[^A-Za-z0-9_-]", "_", str(session))
    return Path(tempfile.gettempdir()) / "ai-coding-agent-line" / name


def line(kind, model, effort):
    return "%s: %s, effort %s" % (kind, agentinfo.short(model), effort or "?")


def start_line(data):
    tool_input = data.get("tool_input", {})
    kind = tool_input.get("subagent_type") or "general-purpose"
    model, effort = agentinfo.defined(kind)
    model = tool_input.get("model") or model or data.get("model")
    return line(kind, model, tool_input.get("effort") or effort or (data.get("effort") or {}).get("level"))


def store(data):
    kind = data.get("agent_type")
    if not kind:  # work of Claude Code itself
        return
    used = agentinfo.tokens(data.get("agent_transcript_path"))
    text = line(kind, data.get("model"), (data.get("effort") or {}).get("level"))
    text += ", %s in, %s out" % tuple(map(agentinfo.amount, used))
    path = pending(data.get("session_id"))
    path.parent.mkdir(exist_ok=True)
    old = path.read_text().splitlines() if path.exists() else []
    path.write_text("\n".join((old + [text])[-KEEP:]) + "\n")


def flush(session):
    path = pending(session)
    if not path.exists():
        return ""
    text = path.read_text().strip()
    path.unlink()
    return text


def main():
    data = json.load(sys.stdin)
    event = data.get("hook_event_name")
    text = ""
    if event == "PreToolUse":
        text = start_line(data)
    elif event == "SubagentStop":
        store(data)
    else:
        text = flush(data.get("session_id"))
    if text:
        print(json.dumps({"systemMessage": text}))


if __name__ == "__main__":
    try:
        main()
    except Exception as error:  # a display hook must never block work
        print("agent-line: error, skipped: %s" % error, file=sys.stderr)
    sys.exit(0)
