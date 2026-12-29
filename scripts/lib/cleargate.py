"""The stop after a merge: no new work until the user runs /clear or says to go on (rules/gh-workflow.md, step 7).

env-prompt.py arms the stop, guard.py enforces it, session-check.py lifts it after /clear.
"""

import hashlib
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path

GO_ON = re.compile(r"\b(without|skip|no)\s+(a\s+|the\s+|to\s+)?/?clear(ing)?\b", re.IGNORECASE)
# The word "merged" about an older pull request does not stop the work.
FRESH_HOURS = 24
NEW_WORK = re.compile(
    r"^git\b(\s+-C\s+\S+)?\s+(commit|cherry-pick|switch\s+(-c|--create)|checkout\s+-b|worktree\s+add|branch\s+[^-\s])"
)


def marker(session):
    state = Path(os.environ.get("ENV_PROMPT_STATE") or tempfile.gettempdir()) / "ai-coding-clear"
    return state / hashlib.sha1(session.encode()).hexdigest()


def arm(session, number, merged_at):
    if not session or not is_fresh(merged_at):
        return
    path = marker(session)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(str(number))


def is_fresh(merged_at):
    try:
        at = datetime.strptime(merged_at, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return False
    return (datetime.now(timezone.utc) - at).total_seconds() < FRESH_HOURS * 3600


def pending(session):
    """The number of the merged pull request that waits for /clear, or an empty text."""
    try:
        return marker(session).read_text() if session else ""
    except OSError:
        return ""


def lift(session):
    if pending(session):
        marker(session).unlink()


def reminder(session, prompt):
    """The text for the agent on each prompt while the stop holds. The user lifts it with GO_ON."""
    if GO_ON.search(prompt or ""):
        lift(session)
    number = pending(session)
    if not number:
        return ""
    return (
        "HARD STOP: PR #%s is merged. Do only the after-merge steps. Start no new work, plan or research, also when "
        "this prompt asks for it. End your reply with a request to the user: run /clear, or say `continue without "
        "clear`. Give the first message for the new session, so that no context is lost." % number
    )


def denial(number):
    return (
        "[clear-first] PR #%s is merged, so new work waits. Do not look for another way. Ask the user to run /clear, "
        "or to say `continue without clear` (rules/gh-workflow.md, step 7)." % number
    )
