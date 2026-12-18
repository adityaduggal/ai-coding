#!/usr/bin/env python3
"""At session start and after /clear, tell the user which important settings are missing.

Claude Code SessionStart hook (JSON on stdin). It checks, with the --check mode of
the sync scripts, that nothing changes:

- the global settings (~/.claude/settings.json): hooks, deny and ask rules, status line
- the project settings of the repo, when it has a type layer

When something is missing it adds a notice to the session context. The notice
tells the agent to give the user the fix commands in its first reply, before any
other command. It prints nothing when all is fine, and always exits 0, so a bug
here never blocks a session. Repos in standards/repos.json are skipped for the
project check: sync-repos.py already reports them.

Usage:
    session-check.py --hook     SessionStart hook
    session-check.py [repo]     print the missing settings and the fix commands

Python 3.8, no third-party dependencies.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def drift(args):
    """True when a sync script run with --check reports a difference."""
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "sync-settings.py"), *args, "--check"],
        capture_output=True,
        text=True,
        timeout=15,
    )
    return result.returncode == 1


def dependent_paths():
    config = ROOT / "standards" / "repos.json"
    repos = json.loads(config.read_text())["repos"] if config.is_file() else []
    return {Path(os.path.expanduser(r["path"])).resolve() for r in repos if r.get("dependent")}


def missing(project):
    lines = []
    if drift(["--global"]):
        lines.append(
            "Global Claude settings are missing managed entries: `python3 %s/scripts/sync-settings.py --global`"
            % ROOT
        )
    if project and project.resolve() not in dependent_paths() and drift([str(project)]):
        lines.append(
            "Project Claude settings are missing managed entries: `python3 %s/scripts/sync-settings.py %s`"
            % (ROOT, project)
        )
    return lines


def main(argv):
    hook = "--hook" in argv
    args = [a for a in argv if a != "--hook"]
    try:
        if hook:
            json.load(sys.stdin)
        project = Path(args[0] if args else os.environ.get("CLAUDE_PROJECT_DIR") or ".").resolve()
        lines = missing(project)
    except Exception as error:  # fail open
        print("session-check: error, skipped: %s" % error, file=sys.stderr)
        return 0
    if not lines:
        return 0
    if not hook:
        print("\n".join(lines))
        return 1
    text = (
        "Settings check (scripts/session-check.py). In your first reply, before any other command, tell the user to run these, then to restart the session:\n"
        + "\n".join("- " + line for line in lines)
    )
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": text}}))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
