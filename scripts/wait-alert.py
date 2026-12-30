#!/usr/bin/env python3
"""Hook: tell the owner on Telegram when a Claude session waits for more than 2 minutes.

Runs on PermissionRequest (a permission, a question or a plan) and on Stop (the end of an
answer). Design: docs/specs/approved-issues.md, "Alert when a session waits".

The hook saves the kind and the start of the wait and returns at once. A second process
sleeps 2 minutes and sends one message if the session still waits for the same thing.
The message has no question, answer, code or command: Telegram is another company.
Without ~/.config/aic-loop/telegram.env it does nothing.

Usage:
    wait-alert.py                  hook, JSON on stdin
    wait-alert.py --watch FILE     the second process. FILE holds the wait

It never blocks a session: every error ends with exit 0. Python 3.8.
"""

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "lib"))
import notify  # noqa: E402

WAIT = 120
ENDED = "your next message, the work ended"
KINDS = {"AskUserQuestion": "a question", "ExitPlanMode": "a plan to approve"}
BRANCH = re.compile(r"[a-z]+/(\d+)-[\w.-]+$")
TRANSCRIPT_TAIL = 2000000  # bytes. The last branch is near the end
TITLE_LIMIT = 200
FAILED = ("FAILURE", "ERROR", "CANCELLED", "TIMED_OUT", "ACTION_REQUIRED", "STARTUP_FAILURE")


def main(argv):
    try:
        if argv[:1] == ["--watch"]:
            watch(Path(argv[1]))
        elif notify.credentials():
            hook(json.load(sys.stdin))
    except Exception:  # an alert must never disturb the session
        pass
    return 0


def hook(data):
    path = wait_file(data["session_id"])
    kind = kind_of(data)
    if kind is None:
        # A subagent in the background may still wait for a permission: that wait stays.
        if (read_wait(path) or {}).get("kind") == ENDED:
            path.unlink(missing_ok=True)
        return
    wait = {
        "session": data["session_id"],
        "kind": kind,
        "since": time.time(),
        "cwd": data.get("cwd") or ".",
        "transcript": data.get("transcript_path") or "",
        "job": Path(os.environ.get("CLAUDE_JOB_DIR") or "").name,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(wait))
    start_watcher(path)


def wait_file(session):
    name = re.sub(r"[^\w-]", "", session)
    return Path.home() / ".local" / "state" / "aic-loop" / "waits" / (name + ".json")


def kind_of(data):
    """The kind of the wait, or None when nobody has to answer."""
    if data["hook_event_name"] == "PermissionRequest":
        return KINDS.get(data.get("tool_name"), "a permission")
    if data.get("background_tasks") or data.get("session_crons"):
        return None  # the session goes on by itself
    return ENDED


def start_watcher(path):
    subprocess.Popen(
        [sys.executable, str(Path(__file__).resolve()), "--watch", str(path)],
        cwd=str(Path.home()),  # the worktree may be removed in the meantime
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )


def watch(path):
    """Sleep, then send the message if this wait is still the last one of the session."""
    wait = read_wait(path)
    if wait is None:
        return
    time.sleep(WAIT)
    if read_wait(path) != wait:
        return  # a newer wait has its own process
    path.unlink(missing_ok=True)
    if still_waits(wait, sessions()):
        notify.send(message(wait))


def read_wait(path):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return None


def sessions():
    return json.loads(run(["claude", "agents", "--json", "--all"]) or "[]")


def still_waits(wait, rows):
    """True when Claude Code shows that the session waits. A closed session is not in the list."""
    ended = wait["kind"] == ENDED  # an idle session has no open dialog: the owner answered it
    for row in rows:
        if row.get("status"):  # its process runs. After /clear the row has a new session id
            if row.get("sessionId") == wait["session"]:
                return row["status"] in (("waiting", "idle") if ended else ("waiting",))
        elif wait["job"] and row.get("id") == wait["job"]:  # a background session at rest
            return row.get("state") in (("done", "blocked") if ended else ("blocked",))
    return False


def message(wait):
    branch, issue = work_branch(wait)
    lines = [
        "%s: waiting for your input since %s" % (repo_name(wait["cwd"]), notify.local_time(wait["since"]))
    ]
    lines.append("Waits for: %s" % wait["kind"])
    if issue:
        lines.append("Issue: #%s" % issue)
        lines += pull_request(wait["cwd"], branch)
    lines.append("Session: %s" % (wait["job"] or wait["session"][:8]))
    return "\n".join(lines)


def work_branch(wait):
    """The branch <type>/<issue>-<slug> and its issue. After ExitWorktree only the transcript has it."""
    names = [run(["git", "branch", "--show-current"], wait["cwd"])]
    names += reversed(re.findall(r'"gitBranch":"([^"]+)"', tail(wait["transcript"])))
    for name in names:
        match = BRANCH.match(name)
        if match:
            return name, match.group(1)
    return "", ""


def tail(path):
    try:
        with open(path, "rb") as file:
            file.seek(max(0, os.path.getsize(path) - TRANSCRIPT_TAIL))
            return file.read().decode(errors="replace")
    except OSError:
        return ""


def repo_name(cwd):
    remote = run(["git", "remote"], cwd).split("\n")[0]
    url = run(["git", "remote", "get-url", remote], cwd) if remote else ""
    return re.sub(r"\.git$", "", url.rstrip("/")).split("/")[-1] or Path(cwd).name


def pull_request(cwd, branch):
    fields = "number,title,state,isDraft,statusCheckRollup"
    found = run(
        ["gh", "pr", "list", "--head", branch, "--state", "all", "--limit", "1", "--json", fields], cwd
    )
    prs = json.loads(found or "null")
    if prs is None:
        return []  # GitHub did not answer
    if not prs:
        return ["Result: no pull request yet"]
    return ["PR: #%d %s" % (prs[0]["number"], prs[0]["title"][:TITLE_LIMIT]), "Result: %s" % result(prs[0])]


def result(pr):
    if pr["state"] == "MERGED":
        return "merged"
    if pr["state"] == "CLOSED":
        return "closed without a merge"
    return "%s, %s" % ("draft" if pr["isDraft"] else "ready", checks(pr["statusCheckRollup"]))


def checks(rollup):
    states = [check.get("conclusion") or check.get("state") or "" for check in rollup]
    if any(state in FAILED for state in states):
        return "checks failed"
    if not states or any(state in ("", "PENDING", "EXPECTED") for state in states):
        return "checks not finished"
    return "checks passed"


def run(command, cwd=None):
    """The output, or an empty text when the command fails."""
    try:
        done = subprocess.run(
            command, cwd=cwd, capture_output=True, text=True, timeout=30, stdin=subprocess.DEVNULL
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return done.stdout.strip() if done.returncode == 0 else ""


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
