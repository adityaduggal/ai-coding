#!/usr/bin/env python3
"""Write the Claude Code subagents: one for each model tier, and those of standards/agents.yml.

A workflow step has a tier (large, mid, small). Claude Code runs a step in the
subagent of its tier, so the model comes from standards/models.yml and not from
the session model. The files are ~/.claude/agents/ai-large.md, ai-mid.md and
ai-small.md; the model is the tier value of the `claude` provider. Each agent in
standards/agents.yml, such as web-lookup, gets a file too. A file that this script
wrote before and that is no longer in the data goes. Other files in that
directory stay. Open-model providers have no subagents (see
how_to_read in standards/models.yml).

Usage:
    sync-agents.py [--check]
    sync-agents.py --hook

--check  change nothing, exit 1 when a file is missing, differs or must go
--hook   for SessionStart: write the files, then print one line that names the
         tier subagents (stdout goes into the session context). Exit 0.

Set SYNC_AGENTS_DIR to use another directory (for tests). Needs PyYAML, Python 3.8.
"""

import os
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent / "lib"))
import workflows  # noqa: E402

PROVIDER = "claude"
TIERS = ("large", "mid", "small")
TEMPLATE = """---
name: ai-{tier}
description: Run a workflow step of tier {tier} ({model}). Use it for each step whose tier is {tier} in standards/WORKFLOWS.md.
model: {model}
---
<!-- Written by scripts/sync-agents.py from standards/models.yml. Do not edit. -->
Do one task of one issue. If the prompt holds more, do the first one and list the others as not started.
Start from the files and the spec section in the prompt. Read more only when the task needs it.
Do not commit unless the prompt says that the user approved this commit.
Return 10 lines or less: the changed paths, the test result and the blockers.
"""
AGENT_TEMPLATE = """---
{header}---
<!-- Written by scripts/sync-agents.py from standards/agents.yml. Do not edit. -->
{prompt}"""
MARK = "<!-- Written by scripts/sync-agents.py "
HINT = (
    "Model tiers (standards/WORKFLOWS.md): run each workflow step in the subagent of its tier: ai-large, ai-mid or ai-small."
    " Web search and page reading: only in the web-lookup subagent."
)


def target_dir():
    return Path(os.environ.get("SYNC_AGENTS_DIR") or Path.home() / ".claude" / "agents")


def agent_text(name, agent):
    """The file of one agent of standards/agents.yml."""
    header = {
        "name": name,
        "description": agent["description"],
        "model": workflows.model_for_tier(agent["tier"], PROVIDER),
        "effort": agent["effort"],
        "tools": ", ".join(agent["tools"]),
        "maxTurns": agent["max_turns"],
        "omitClaudeMd": agent["omit_claude_md"],
    }
    # A long width keeps each value on one line: scripts/lib/frontmatter.py reads line by line.
    text = yaml.safe_dump(header, sort_keys=False, width=10000)
    return AGENT_TEMPLATE.format(header=text, prompt=agent["prompt"])


def wanted():
    """File name to content, for the three tiers and the agents of standards/agents.yml."""
    files = {
        "ai-%s.md" % tier: TEMPLATE.format(tier=tier, model=workflows.model_for_tier(tier, PROVIDER))
        for tier in TIERS
    }
    agents = yaml.safe_load((workflows.STANDARDS / "agents.yml").read_text())["agents"]
    files.update({name + ".md": agent_text(name, agent) for name, agent in agents.items()})
    return files


def stale(directory, files):
    """Names of the files that are missing or differ."""
    return [
        name
        for name, text in files.items()
        if not (directory / name).is_file() or (directory / name).read_text() != text
    ]


def leftover(directory, files):
    """Names of the files that this script wrote before and that are no longer in the data."""
    return [
        path.name
        for path in sorted(directory.glob("*.md"))
        if path.name not in files and MARK in path.read_text(errors="replace")
    ]


def sync(directory, files):
    """Write the files, remove the old ones, and return one line for each kind of change."""
    directory.mkdir(parents=True, exist_ok=True)
    names, old = stale(directory, files), leftover(directory, files)
    for name in names:
        (directory / name).write_text(files[name])
    for name in old:
        (directory / name).unlink()
    return [
        "%s %s" % (verb, ", ".join(changed))
        for verb, changed in (("wrote", names), ("removed", old))
        if changed
    ]


def check(directory, files):
    """Print what sync() would change. Exit code 1 when there is something."""
    names, old = stale(directory, files), leftover(directory, files)
    for name in names:
        print("sync-agents: %s is missing or differs in %s" % (name, directory))
    for name in old:
        print("sync-agents: %s is no longer in the data, in %s" % (name, directory))
    return 1 if names or old else 0


def main(argv):
    directory, files = target_dir(), wanted()
    if "--check" in argv:
        return check(directory, files)
    hook = "--hook" in argv
    changes = []
    try:
        changes = sync(directory, files)
    except OSError as error:
        if not hook:
            print("sync-agents: %s" % error)
            return 2
    print(HINT if hook else "sync-agents: %s" % ("; ".join(changes) or "up to date"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
