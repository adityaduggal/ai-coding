"""Model, effort and tokens of agents. Used by the guard, agent-line.py, statusline.py and loop-next.py.

The models and efforts come from ~/.claude/agents/<type>.md, which scripts/sync-agents.py
writes from standards/agents.yml.
"""

import json
import re
from pathlib import Path

RANKS = ("haiku", "sonnet", "opus", "fable")  # cheapest first
EXPENSIVE = RANKS.index("opus")


def rank(model):
    """Place of a model in RANKS, or -1 for an unknown one."""
    return next((i for i, family in enumerate(RANKS) if family in str(model or "")), -1)


def short(model):
    return str(model or "?").replace("claude-", "")


def defined(agent_type):
    """(model, effort) of the agent file, None for what it does not name."""
    plugin, _, name = str(agent_type or "").rpartition(":")
    if not all(re.fullmatch(r"[\w-]*", part) for part in (plugin, name)) or not name:
        return None, None
    claude = Path.home() / ".claude"
    if plugin:
        found = sorted(claude.glob("plugins/cache/*/%s/*/agents/%s.md" % (plugin, name)))
    else:
        found = [claude / "agents" / (name + ".md")]
    try:
        text = found[-1].read_text()
    except (IndexError, OSError):
        return None, None
    head = text.split("\n---", 1)[0]
    found = [re.search(r"^%s:\s*(\S+)" % key, head, re.M) for key in ("model", "effort")]
    return tuple(match.group(1) if match else None for match in found)


def tokens(transcript):
    """(input, output) tokens of a transcript. Input holds the cache reads and writes."""
    usage = {}
    try:
        with open(str(transcript), errors="replace") as lines:
            for line in lines:
                if '"usage"' not in line:
                    continue
                try:
                    message = json.loads(line)["message"]
                    usage[message["id"]] = message["usage"]  # one answer spans several lines
                except (ValueError, KeyError, TypeError):
                    continue
    except OSError:
        pass
    keys = ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
    return (
        sum(row.get(key) or 0 for row in usage.values() for key in keys),
        sum(row.get("output_tokens") or 0 for row in usage.values()),
    )


def amount(number):
    if number >= 1000000:
        return "%.1fM" % (number / 1000000)
    return "%.1fk" % (number / 1000) if number >= 1000 else str(number)
