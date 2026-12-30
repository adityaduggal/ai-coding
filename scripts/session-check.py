#!/usr/bin/env python3
"""At session start and after /clear, tell the user which important settings are missing.

Claude Code SessionStart hook (JSON on stdin). It checks, with the --check mode of
the sync scripts, that nothing changes:

- the global settings (~/.claude/settings.json): hooks, deny and ask rules, status line
- the project settings of the repo, when it has a type layer
- plugins that the global settings enable but that are not installed
- hook commands with a Windows path in backslashes (`C:\\npm\\caveman`): bash drops the
  backslashes, so the hook fails with `C:npmcaveman: command not found` (exit 127)
- once a day: logs without a size limit, and what fills Windows (log-check.py, rules/logs.md)

When something is missing it adds a notice to the session context. The notice
tells the agent to give the user the fix commands in its first reply, before any
other command. It prints nothing when all is fine, and always exits 0, so a bug
here never blocks a session. Repos in standards/repos.json are skipped for the
project check: sync-repos.py already reports them.

With --prompt it is a UserPromptSubmit hook. At the first prompt after /clear, in
a session that is still in a worktree, it tells the agent to call ExitWorktree
first (docs/specs/exit-worktree-error.md). It always exits 0.

Usage:
    session-check.py --hook     SessionStart hook
    session-check.py --prompt   UserPromptSubmit hook
    session-check.py [repo]     print the missing settings and the fix commands

Python 3.8, no third-party dependencies.
"""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts" / "lib"))
import cleargate  # noqa: E402
import repos  # noqa: E402
import worktreestate  # noqa: E402


def drift(args):
    """True when a sync script run with --check reports a difference."""
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "sync-settings.py"), *args, "--check"],
        capture_output=True,
        text=True,
        timeout=12,
    )
    return result.returncode == 1


def dependent_paths():
    if not repos.config_file().is_file():
        return set()
    return {r["path"].resolve() for r in repos.load() if r.get("dependent")}


def uninstalled_plugins():
    """Plugins that ~/.claude/settings.json enables but ~/.claude/plugins/installed_plugins.json lacks."""
    home = Path.home() / ".claude"
    try:
        enabled = json.loads((home / "settings.json").read_text()).get("enabledPlugins", {})
        installed = json.loads((home / "plugins" / "installed_plugins.json").read_text()).get("plugins", {})
    except (OSError, ValueError):
        return []
    return sorted(name for name, on in enabled.items() if on and name not in installed)


WINDOWS_PATH = re.compile(r"(?<![\w/])[A-Za-z]:\\[^\s\"']+")


def backslash_hooks():
    """Hook commands in ~/.claude/settings.json with an unquoted C:\\path, which bash mangles. Return (command, fixed)."""
    try:
        hooks = json.loads((Path.home() / ".claude" / "settings.json").read_text()).get("hooks", {})
    except (OSError, ValueError):
        return []
    found = []
    for groups in hooks.values():
        for group in groups:
            for hook in group.get("hooks", []):
                command = hook.get("command", "")
                if hook.get("type", "command") == "command" and WINDOWS_PATH.search(command):
                    found.append(
                        (command, WINDOWS_PATH.sub(lambda m: m.group(0).replace("\\", "/"), command))
                    )
    return found


def missing(project):
    lines = []
    for command, fixed in backslash_hooks():
        lines.append(
            "Hook command has a backslash path that bash breaks (exit 127): `%s`. In ~/.claude/settings.json use `%s`"
            % (command, fixed)
        )
    for name in uninstalled_plugins():
        lines.append("Plugin %s is enabled but not installed: `claude plugin install %s`" % (name, name))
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


def big_logs():
    """The log problems of this machine, at most once a day."""
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "log-check.py"), "--daily"],
        capture_output=True,
        text=True,
        timeout=12,
    )
    return result.stdout.splitlines()


def notice(intro, lines):
    return intro + "\n" + "\n".join("- " + line for line in lines) if lines else ""


def cleared(path):
    """True when the transcript has a /clear command and no answer yet."""
    clear = False
    for row in worktreestate.rows(path):
        if row.get("type") == "assistant":
            return False
        if row.get("type") == "user":
            content = str(row.get("message", {}).get("content"))
            clear = clear or "<command-name>/clear</command-name>" in content
    return clear


def prompt():
    try:
        path = json.load(sys.stdin).get("transcript_path")
        if not (cleared(path) and worktreestate.in_worktree(path)):
            return 0
    except Exception as error:  # fail open
        print("session-check: error, skipped: %s" % error, file=sys.stderr)
        return 0
    text = (
        "This session is still in a worktree after /clear. Call `ExitWorktree` (action `keep`) first, "
        "before any other tool call (rules/git-branches.md)."
    )
    print(
        json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": text}})
    )
    return 0


def main(argv):
    if "--prompt" in argv:
        return prompt()
    hook = "--hook" in argv
    args = [a for a in argv if a != "--hook"]
    try:
        if hook:
            data = json.load(sys.stdin)
            if data.get("source") == "clear":
                cleargate.lift(data.get("session_id", ""))
        project = Path(args[0] if args else os.environ.get("CLAUDE_PROJECT_DIR") or ".").resolve()
        lines = missing(project)
        logs = big_logs() if hook else []
    except Exception as error:  # fail open
        print("session-check: error, skipped: %s" % error, file=sys.stderr)
        return 0
    if not hook:
        print("".join("%s\n" % line for line in lines), end="")
        return 1 if lines else 0
    notices = [
        notice(
            "Settings check (scripts/session-check.py). In your first reply, before any other command, tell the user to run these, then to restart the session:",
            lines,
        ),
        notice(
            "Log check (scripts/log-check.py). In your first reply, tell the user about these and the fixes. "
            "Do not run a fix that needs sudo or deletes a log. The user can compare before and after with "
            "`python3 %s/scripts/log-check.py`:" % ROOT,
            logs,
        ),
    ]
    text = "\n\n".join(filter(None, notices))
    if not text:
        return 0
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": text}}))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
