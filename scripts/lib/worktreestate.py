"""Is a Claude Code session in a worktree? The transcript (JSONL) tells.

EnterWorktree and ExitWorktree write a "worktree-state" row, with and without a
worktreeSession. Claude Code does not document this row
(docs/specs/exit-worktree-error.md). Python 3.8.
"""

import json


def rows(path, marker=""):
    """Yield the rows that hold marker, line by line. A missing file or a bad line yields nothing."""
    try:
        with open(path, encoding="utf-8", errors="replace") as lines:
            for line in lines:
                if marker not in line:
                    continue
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                if isinstance(row, dict):
                    yield row
    except (OSError, TypeError):
        return


def in_worktree(path):
    """True when the last worktree-state row has a session."""
    state = False
    for row in rows(path, '"worktree-state"'):
        if row.get("type") == "worktree-state":
            state = bool(row.get("worktreeSession"))
    return state
