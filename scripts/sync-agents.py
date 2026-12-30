#!/usr/bin/env python3
"""Write the Claude Code subagents of standards/agents.yml to ~/.claude/agents/.

Each agent has a tier (large, mid, small). Its model is the tier value of the
`claude` provider in standards/models.yml, so it does not follow the session
model. A file that this script wrote before and that is no longer in the data
goes. Other files in that directory stay. Open-model providers have no
subagents (see how_to_read in standards/models.yml).

Usage:
    sync-agents.py [--check]
    sync-agents.py --hook

--check  change nothing, exit 1 when a file is missing, differs or must go
--hook   for SessionStart: write the files, then print which agent runs which
         tier (stdout goes into the session context). Exit 0.

Each mode also warns when CLAUDE_CODE_EFFORT_LEVEL is set, because it overrides
the effort of every agent. The warning does not change the exit code.

Set SYNC_AGENTS_DIR to use another directory (for tests). Needs PyYAML, Python 3.8.
"""

import os
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent / "lib"))
import workflows  # noqa: E402

PROVIDER = "claude"
AGENT_TEMPLATE = """---
{header}---
<!-- Written by scripts/sync-agents.py from standards/agents.yml. Do not edit. -->
{prompt}"""
MARK = "<!-- Written by scripts/sync-agents.py "
HINT = (
    "Model tiers (standards/WORKFLOWS.md): run each workflow step in an agent of its tier."
    " Small: chores, digest, Explore, patcher, writer. Mid: builder. Large: thinker, reviewer."
    " Web search and page reading: only in web-lookup."
)
EFFORT_VARIABLE = "CLAUDE_CODE_EFFORT_LEVEL"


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
    """File name to content, for each agent of standards/agents.yml."""
    agents = yaml.safe_load((workflows.STANDARDS / "agents.yml").read_text())["agents"]
    return {name + ".md": agent_text(name, agent) for name, agent in agents.items()}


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
    if os.environ.get(EFFORT_VARIABLE):
        print("sync-agents: %s is set and overrides the effort of every agent. Unset it." % EFFORT_VARIABLE)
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
