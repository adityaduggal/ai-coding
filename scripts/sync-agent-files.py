#!/usr/bin/env python3
"""Generate per-tool agent files from AGENTS.md.

AGENTS.md is the one source of agent rules. Codex, Cursor, OpenCode, Aider
and Zed read it directly. The other tools get an adapter file:

- import: a one-line file that imports AGENTS.md (Claude Code, Gemini CLI).
- copy: a full copy with a "generated" header (Continue reads only its rules dir).

To support a new tool, add one line to TARGETS.

Usage:
    sync-agent-files.py [repo root]           write the adapters
    sync-agent-files.py [repo root] --check   fail if an adapter is missing or stale
"""

import sys
from pathlib import Path

SOURCE = "AGENTS.md"
HEADER = "<!-- Generated from AGENTS.md by scripts/sync-agent-files.py. Do not edit. -->\n\n"

TARGETS = {
    "CLAUDE.md": "import",
    "GEMINI.md": "import",
    ".continue/rules/agents.md": "copy",
}


def render(kind, source_text):
    if kind == "import":
        return f"@{SOURCE}\n"
    return HEADER + source_text


def main(argv):
    check = "--check" in argv
    args = [a for a in argv if a != "--check"]
    root = Path(args[0]) if args else Path.cwd()

    source = root / SOURCE
    if not source.is_file():
        print(f"sync-agent-files: {source} not found", file=sys.stderr)
        return 2
    source_text = source.read_text()

    stale = []
    for rel, kind in TARGETS.items():
        path = root / rel
        wanted = render(kind, source_text)
        if path.is_file() and path.read_text() == wanted:
            continue
        stale.append(rel)
        if not check:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(wanted)

    for rel in stale:
        print(f"{'stale' if check else 'wrote'}: {rel}")
    if check and stale:
        print("Run: python3 scripts/sync-agent-files.py")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
